"""Unit tests for dynamic local model discovery and non-Qwen think flag handling."""

import httpx

from backend.app.services.llm_client import LLMClient
from backend.app.services.local_models import discover_local_models, pick_recommended_model


def test_recommendation_order() -> None:
    assert pick_recommended_model(["llama3.2:3b", "qwen3:8b", "qwen3:4b", "skillproof-qwen3-4b"]) == "skillproof-qwen3-4b"
    assert pick_recommended_model(["llama3.2:3b", "qwen3:8b", "qwen3:4b"]) == "qwen3:4b"
    assert pick_recommended_model(["llama3.2:3b", "qwen3:8b"]) == "qwen3:8b"
    assert pick_recommended_model(["llama3.2:3b", "qwen2.5-coder:7b"]) == "qwen2.5-coder:7b"
    assert pick_recommended_model(["llama3.2:3b", "mistral:7b"]) == "llama3.2:3b"
    assert pick_recommended_model([]) is None


def test_discover_multiple_models(monkeypatch) -> None:
    class FakeResp:
        status_code = 200

        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    def fake_get(self, url):
        if "/api/tags" in url:
            return FakeResp(
                {
                    "models": [
                        {
                            "name": "llama3.2:3b",
                            "size": 2 * (1024**3),
                            "details": {"family": "llama", "parameter_size": "3B", "quantization_level": "Q4_K_M"},
                        },
                        {
                            "name": "qwen3:8b",
                            "size": int(5.2 * (1024**3)),
                            "details": {"family": "qwen3", "parameter_size": "8B", "quantization_level": "Q4_K_M"},
                        },
                    ]
                }
            )
        raise httpx.ConnectError("LM Studio not running")

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    res = discover_local_models("http://localhost:11434")
    assert res.ollama_reachable is True
    assert res.lm_studio_reachable is False
    assert res.recommended_model == "qwen3:8b"
    assert len(res.models) == 2
    assert any(m.name == "qwen3:8b" and m.recommended for m in res.models)


def test_discover_empty_model_list(monkeypatch) -> None:
    class FakeResp:
        status_code = 200

        def json(self):
            return {"models": []}

    def fake_get(self, url):
        if "/api/tags" in url:
            return FakeResp()
        raise httpx.ConnectError("LM Studio not running")

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    res = discover_local_models("http://localhost:11434")
    assert res.ollama_reachable is True
    assert res.models == []
    assert res.recommended_model is None


def test_discover_unreachable_ollama(monkeypatch) -> None:
    def fake_get(self, url):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    res = discover_local_models("http://localhost:11434")
    assert res.ollama_reachable is False
    assert res.models == []
    assert res.recommended_model is None


def test_think_flag_only_sent_for_qwen3(monkeypatch) -> None:
    captured_payloads = []

    class FakePostResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"message": {"content": '{"ok": true}'}}

    def fake_post(self, url, json=None):
        captured_payloads.append(json)
        return FakePostResp()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    from backend.app import config

    config.get_settings.cache_clear()
    c_llama = LLMClient(mode_override="local_ollama", local_model="llama3.2:3b")
    c_llama._call_ollama([{"role": "user", "content": "hi"}])
    c_qwen = LLMClient(mode_override="local_ollama", local_model="qwen3:8b")
    c_qwen._call_ollama([{"role": "user", "content": "hi"}])

    assert "think" not in captured_payloads[0]
    assert captured_payloads[1].get("think") is False
    config.get_settings.cache_clear()
