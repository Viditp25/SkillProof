"""Security and functional tests for BYOK API Mode (Disclosed)."""

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import config, db, main
from backend.app.services.llm_client import LLMClient, validate_base_url


def test_api_mode_without_key_returns_400_no_ollama_fallback(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "byok_test.db"
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("SKILLPROOF_DB_PATH", str(db_file))
    config.get_settings.cache_clear()
    db.init_db(str(db_file))

    with TestClient(main.app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["api_key_configured"] is False

        ing = client.post("/api/repos/ingest", json={"sample_id": "fastapi_users_app"})
        assert ing.status_code == 200
        repo_id = ing.json()["repo_id"]

        sess = client.post(
            "/api/sessions",
            json={
                "repo_id": repo_id,
                "claimed_skills": ["SQLAlchemy sessions"],
                "mode": "api",
            },
        )
        assert sess.status_code == 400
        assert "API Mode requires an OpenAI-compatible API key" in sess.json()["detail"]

    config.get_settings.cache_clear()


def test_byok_header_key_not_persisted_in_sqlite(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "byok_secret_test.db"
    fake_secret = "sk-test-never-store-this-secret-123456"
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("SKILLPROOF_DB_PATH", str(db_file))
    config.get_settings.cache_clear()
    db.init_db(str(db_file))

    # Stub outbound HTTP so no real external API call is made during CI
    monkeypatch.setattr(
        LLMClient,
        "_call_openai_compat",
        lambda self, messages: '{"question": "Stubbed API question?"}',
    )

    with TestClient(main.app) as client:
        ing = client.post("/api/repos/ingest", json={"sample_id": "fastapi_users_app"})
        repo_id = ing.json()["repo_id"]

        sess = client.post(
            "/api/sessions",
            headers={
                "X-LLM-API-Key": fake_secret,
                "X-LLM-Base-URL": "https://api.openai.com/v1",
                "X-LLM-Model": "gpt-4o-mini",
            },
            json={
                "repo_id": repo_id,
                "claimed_skills": ["SQLAlchemy sessions"],
                "mode": "api",
            },
        )
        assert sess.status_code == 200
        assert sess.json()["mode"] == "api"
        assert sess.json()["model_name"] == "gpt-4o-mini"

    # Confirm secret never appears anywhere in SQLite database bytes or rows
    conn = sqlite3.connect(str(db_file))
    row_dump = str(conn.execute("SELECT * FROM sessions").fetchall())
    conn.close()
    assert fake_secret not in row_dump
    assert fake_secret.encode("utf-8") not in db_file.read_bytes()

    config.get_settings.cache_clear()


def test_validate_base_url_allows_https_and_localhost_only() -> None:
    assert validate_base_url("https://api.openai.com/v1/") == "https://api.openai.com/v1"
    assert validate_base_url("http://localhost:8080/v1") == "http://localhost:8080/v1"
    assert validate_base_url("http://127.0.0.1:11434/v1") == "http://127.0.0.1:11434/v1"

    try:
        validate_base_url("http://evil.example.com/v1")
        raise AssertionError("Should reject non-localhost http URL")
    except ValueError:
        pass
