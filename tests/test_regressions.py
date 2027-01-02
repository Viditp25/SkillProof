"""Regression tests covering real failure modes encountered during SkillProof development."""

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import config, db, main
from backend.app.services.ast_indexer import index_repository_files
from backend.app.services.citation_check import validate_citations
from backend.app.services.llm_client import _extract_json_object, strip_think_tags
from backend.app.services.report_builder import build_report, compute_understanding


def test_multiple_think_tags_and_fenced_json_with_prose() -> None:
    raw = (
        "<think>first thought</think>\n"
        "Sure! Here is the structured evaluation:\n"
        "<think>second thought about line 4</think>\n"
        "```json\n"
        '{"explanation_score": 1, "verdict_label": "SUPPORTED", "feedback_text": "Good catch."}\n'
        "```\n"
        "Hope that helps!"
    )
    assert "<think>" not in strip_think_tags(raw)
    parsed = _extract_json_object(raw)
    assert parsed is not None
    assert parsed["explanation_score"] == 1
    assert parsed["verdict_label"] == "SUPPORTED"


def test_unclosed_think_tag_returns_none_or_empty() -> None:
    truncated = "<think>analyzing db.py lines 1-6 without ever closing"
    assert strip_think_tags(truncated) == ""
    assert _extract_json_object(truncated) is None


def test_score_verdict_fail_closed_clamp_and_out_of_range_scores(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "clamp_reg.db"
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("SKILLPROOF_DB_PATH", str(db_file))
    config.get_settings.cache_clear()
    db.init_db(str(db_file))

    with TestClient(main.app) as client:
        repo_id = client.post("/api/repos/ingest", json={"sample_id": "fastapi_users_app"}).json()["repo_id"]
        sess = client.post(
            "/api/sessions",
            json={
                "repo_id": repo_id,
                "claimed_skills": ["SQLAlchemy sessions"],
                "mode": "local_ollama",
                "client_llm_relay": True,
                "model_name_override": "qwen3:8b",
            },
        ).json()
        sid = sess["id"]

        # Q1: score=0 with hallucinated SUPPORTED -> must clamp fail-closed
        q1 = client.get(f"/api/sessions/{sid}/next").json()
        r1 = client.post(
            f"/api/sessions/{sid}/answer",
            json={
                "question_id": q1["id"],
                "answer_text": "Wrong answer.",
                "selected_lines": [],
                "elapsed_sec": 5.0,
                "raw_model_response": '{"explanation_score": 0, "verdict_label": "SUPPORTED", "feedback_text": "Bad clamp test"}',
            },
        ).json()
        assert r1["explanation_score"] == 0
        assert r1["verdict_label"] == "UNSUPPORTED_BY_CODE"

        # Q2: score=0 with PARTIALLY_SUPPORTED -> must clamp to CONTRADICTED
        q2 = client.get(f"/api/sessions/{sid}/next").json()
        r2 = client.post(
            f"/api/sessions/{sid}/answer",
            json={
                "question_id": q2["id"],
                "answer_text": "Still wrong.",
                "selected_lines": [],
                "elapsed_sec": 4.0,
                "raw_model_response": '{"explanation_score": 0, "verdict_label": "PARTIALLY_SUPPORTED", "feedback_text": "Clamp test 2"}',
            },
        ).json()
        assert r2["explanation_score"] == 0
        assert r2["verdict_label"] == "CONTRADICTED"

        # Q3: out-of-range score=5 clamped to max (2 for non-bug, 1 for planted_bug)
        q3 = client.get(f"/api/sessions/{sid}/next").json()
        r3 = client.post(
            f"/api/sessions/{sid}/answer",
            json={
                "question_id": q3["id"],
                "answer_text": "Some answer.",
                "selected_lines": [],
                "elapsed_sec": 3.0,
                "raw_model_response": '{"explanation_score": 5, "verdict_label": "SUPPORTED", "feedback_text": "Clamped high"}',
            },
        ).json()
        expected_max = 1 if q3["category"] == "planted_bug" else 2
        assert r3["explanation_score"] == expected_max

    config.get_settings.cache_clear()


def test_negative_and_string_score_normalized(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "score_norm.db"
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("SKILLPROOF_DB_PATH", str(db_file))
    config.get_settings.cache_clear()
    db.init_db(str(db_file))

    with TestClient(main.app) as client:
        repo_id = client.post("/api/repos/ingest", json={"sample_id": "fastapi_users_app"}).json()["repo_id"]
        sid = client.post(
            "/api/sessions",
            json={
                "repo_id": repo_id,
                "claimed_skills": ["SQLAlchemy sessions"],
                "mode": "local_ollama",
                "client_llm_relay": True,
                "model_name_override": "test-model",
            },
        ).json()["id"]

        q1 = client.get(f"/api/sessions/{sid}/next").json()
        r1 = client.post(
            f"/api/sessions/{sid}/answer",
            json={
                "question_id": q1["id"],
                "answer_text": "answer",
                "selected_lines": [],
                "elapsed_sec": 2.0,
                "raw_model_response": '{"explanation_score": -1, "verdict_label": "CONTRADICTED", "feedback_text": "neg"}',
            },
        ).json()
        assert r1["explanation_score"] == 0

        q2 = client.get(f"/api/sessions/{sid}/next").json()
        r2 = client.post(
            f"/api/sessions/{sid}/answer",
            json={
                "question_id": q2["id"],
                "answer_text": "answer",
                "selected_lines": [],
                "elapsed_sec": 2.0,
                "raw_model_response": '{"explanation_score": "2", "verdict_label": "SUPPORTED", "feedback_text": "str"}',
            },
        ).json()
        assert r2["explanation_score"] == (1 if q2["category"] == "planted_bug" else 2)

    config.get_settings.cache_clear()


def test_syntax_error_multiple_exceptions_does_not_crash_repo() -> None:
    # Mirrors real Python 3.14-vs-3.13 SyntaxError caught in fastapi/full-stack-fastapi-template
    files = [
        ("deps.py", "def bad():\n    try:\n        pass\n    except ValueError, TypeError:\n        pass\n"),
        ("good.py", "def ok(x: int) -> int:\n    return x + 1\n"),
    ]
    symbols, errors = index_repository_files(files)
    assert len(errors) == 1
    assert "SyntaxError" in errors[0]
    assert any(s.symbol_name == "ok" and s.file_path == "good.py" for s in symbols)


def test_invalid_citations_all_caught() -> None:
    raw = [
        {"file_path": "db.py", "start_line": 20, "end_line": 10, "reason": "reversed"},
        {"file_path": "db.py", "start_line": 0, "end_line": 5, "reason": "zero"},
        {"file_path": "db.py", "start_line": -3, "end_line": 2, "reason": "negative"},
        {"file_path": "db.py", "start_line": 1, "end_line": 999, "reason": "past eof"},
        {"file_path": "missing.py", "start_line": 1, "end_line": 2, "reason": "missing file"},
        {"file_path": "db.py", "start_line": 21, "end_line": 27, "reason": "valid"},
    ]
    valid, invalid = validate_citations(raw, {"db.py": 30}, [("db.py", 21, 27)])
    assert len(valid) == 1
    assert len(invalid) == 5


def test_unanswered_found_skill_narrative_regression(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "narrative_reg.db"
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("SKILLPROOF_DB_PATH", str(db_file))
    config.get_settings.cache_clear()
    db.init_db(str(db_file))

    with TestClient(main.app) as client:
        repo_id = client.post("/api/repos/ingest", json={"sample_id": "fastapi_users_app"}).json()["repo_id"]
        sid = client.post(
            "/api/sessions",
            json={
                "repo_id": repo_id,
                "claimed_skills": ["SQLAlchemy sessions", "FastAPI routing", "Redis caching"],
                "mode": "local_ollama",
            },
        ).json()["id"]

        rep = client.get(f"/api/sessions/{sid}/report").json()
        by_skill = {s["skill_name"]: s for s in rep["skills"]}
        assert by_skill["FastAPI routing"]["repo_evidence"] == "FOUND"
        assert by_skill["FastAPI routing"]["understanding"] == "NOT ASSESSED"
        assert "no answers recorded yet" in by_skill["FastAPI routing"]["summary"].lower()
        assert "partial understanding" not in by_skill["FastAPI routing"]["summary"].lower()
        assert by_skill["Redis caching"]["repo_evidence"] == "NOT FOUND"
        assert by_skill["Redis caching"]["understanding"] == "NOT ASSESSED"

    config.get_settings.cache_clear()


def test_delete_session_cascades_all_tables(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "cascade_del.db"
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("SKILLPROOF_DB_PATH", str(db_file))
    config.get_settings.cache_clear()
    db.init_db(str(db_file))

    with TestClient(main.app) as client:
        repo_id = client.post("/api/repos/ingest", json={"sample_id": "fastapi_users_app"}).json()["repo_id"]
        sid = client.post(
            "/api/sessions",
            json={
                "repo_id": repo_id,
                "claimed_skills": ["SQLAlchemy sessions"],
                "mode": "local_ollama",
            },
        ).json()["id"]
        q = client.get(f"/api/sessions/{sid}/next").json()
        client.post(
            f"/api/sessions/{sid}/answer",
            json={
                "question_id": q["id"],
                "answer_text": "get_session yields db and closes it in finally.",
                "selected_lines": [],
                "elapsed_sec": 10.0,
            },
        )
        assert client.delete(f"/api/sessions/{sid}").status_code == 200
        assert client.delete(f"/api/sessions/{sid}").status_code == 404

        conn = sqlite3.connect(str(db_file))
        assert conn.execute("SELECT COUNT(*) FROM sessions WHERE id = ?", (sid,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM session_skills WHERE session_id = ?", (sid,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM questions WHERE session_id = ?", (sid,)).fetchone()[0] == 0
        conn.close()

    config.get_settings.cache_clear()


def test_verdict_matrix_exact_rules() -> None:
    assert compute_understanding("FOUND", [2, 2, 2]) == "DEMONSTRATED"
    assert compute_understanding("PARTIAL", [2, 2, 2]) == "DEMONSTRATED"
    assert compute_understanding("FOUND", [2, 1, 2]) == "PARTIAL"
    assert compute_understanding("FOUND", [2, 0, 2]) == "NEEDS VERIFICATION"
    assert compute_understanding("NOT FOUND", [2, 2, 2]) == "NOT ASSESSED"
    assert compute_understanding("NOT FOUND", [0]) == "NOT ASSESSED"
