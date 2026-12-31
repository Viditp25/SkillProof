"""End-to-end API flow test using the deterministic mock provider."""

import os
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import config, db, main


def test_end_to_end_session_and_report(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test_skillproof.db"
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("SKILLPROOF_DB_PATH", str(db_file))
    config.get_settings.cache_clear()
    db.init_db(str(db_file))

    with TestClient(main.app) as client:
        # 1. Health check
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["provider"] == "mock"

        # 2. List samples
        samples = client.get("/api/repos/samples")
        assert samples.status_code == 200
        ids = [s["sample_id"] for s in samples.json()]
        assert "fastapi_users_app" in ids
        assert "async_worker_app" in ids

        # 3. Ingest fastapi_users_app
        ingest = client.post("/api/repos/ingest", json={"sample_id": "fastapi_users_app"})
        assert ingest.status_code == 200
        repo_id = ingest.json()["repo_id"]
        assert ingest.json()["file_count"] >= 2

        # 4. Preview deterministic bugs (must include db.py get_session unwrap_try_finally)
        bugs = client.post("/api/eval/preview-bugs", json={"repo_id": repo_id})
        assert bugs.status_code == 200
        assert any(
            b["file_path"] == "db.py"
            and b["symbol_name"] == "get_session"
            and b["template_id"] == "unwrap_try_finally"
            for b in bugs.json()
        )

        # 5. Create session with 1 FOUND skill + 1 NOT FOUND skill
        sess = client.post(
            "/api/sessions",
            json={
                "repo_id": repo_id,
                "claimed_skills": ["SQLAlchemy sessions", "Redis caching"],
                "mode": "local_ollama",
            },
        )
        assert sess.status_code == 200
        session_id = sess.json()["id"]
        skill_map = {s["skill_name"]: s["repo_evidence"] for s in sess.json()["skills"]}
        assert skill_map["SQLAlchemy sessions"] == "FOUND"
        assert skill_map["Redis caching"] == "NOT FOUND"

        # 6. Answer all pending questions
        answered = 0
        while True:
            nxt = client.get(f"/api/sessions/{session_id}/next")
            assert nxt.status_code == 200
            q = nxt.json()
            if q is None:
                break
            assert "planted_bug_meta" not in q
            if q["is_bug_task"]:
                payload = {
                    "question_id": q["id"],
                    "answer_text": "The try/finally wrapper is missing so if an exception occurs, db.close() is skipped and the session leaks.",
                    "selected_lines": [3, 4],
                    "elapsed_sec": 28.0,
                }
            else:
                payload = {
                    "question_id": q["id"],
                    "answer_text": "get_session creates a scoped SQLAlchemy session, yields it via FastAPI Depends, and closes it in finally to prevent connection leaks.",
                    "selected_lines": [],
                    "elapsed_sec": 19.0,
                }
            ans = client.post(f"/api/sessions/{session_id}/answer", json=payload)
            assert ans.status_code == 200
            answered += 1
        assert answered >= 3

        # 7. Two-axis report & JSON export
        rep = client.get(f"/api/sessions/{session_id}/report")
        assert rep.status_code == 200
        data = rep.json()
        assert data["status"] == "completed"
        by_skill = {s["skill_name"]: s for s in data["skills"]}
        assert by_skill["Redis caching"]["repo_evidence"] == "NOT FOUND"
        assert by_skill["Redis caching"]["understanding"] == "NOT ASSESSED"
        assert by_skill["SQLAlchemy sessions"]["repo_evidence"] == "FOUND"
        assert by_skill["SQLAlchemy sessions"]["understanding"] in (
            "DEMONSTRATED",
            "PARTIAL",
            "NEEDS VERIFICATION",
        )

        exp = client.get(f"/api/sessions/{session_id}/export")
        assert exp.status_code == 200
        assert "skillproof-report-" in exp.headers.get("content-disposition", "")

        # 8. List recent sessions & benchmarks endpoint
        sess_list = client.get("/api/sessions")
        assert sess_list.status_code == 200
        assert any(item["id"] == session_id for item in sess_list.json())

        bench = client.get("/api/eval/benchmarks")
        assert bench.status_code == 200
        bdata = bench.json()
        assert bdata["bug_audit_candidates"] >= 1
        assert any(v["variant"] == "prompted_v2" for v in bdata["variants"])

        # 9. Delete session cascades cleanly
        deleted = client.delete(f"/api/sessions/{session_id}")
        assert deleted.status_code == 200
        assert deleted.json()["status"] == "deleted"
        assert client.get(f"/api/sessions/{session_id}").status_code == 404

    # Reset cache after test
    os.environ.pop("SKILLPROOF_DB_PATH", None)
    config.get_settings.cache_clear()
