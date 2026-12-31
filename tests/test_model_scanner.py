"""Unit tests for universal local model discovery (model_scanner.py)."""

from pathlib import Path

import httpx

from backend.app.services.model_scanner import (
    DiscoveredModel,
    _rank_key,
    scan_all_local_models,
)


def test_recommendation_ranking_ready_beats_disk_and_prefers_qwen3() -> None:
    models = [
        DiscoveredModel(
            id="hf::Qwen/Qwen3-4B",
            name="Qwen/Qwen3-4B",
            source="hf_cache",
            base_url=None,
            size_gb=8.0,
            status="on_disk",
            path_hint="~/.cache/huggingface/hub",
        ),
        DiscoveredModel(
            id="ollama::llama3.2:3b",
            name="llama3.2:3b",
            source="ollama",
            base_url="http://localhost:11434",
            size_gb=2.0,
            status="ready",
            path_hint="localhost:11434",
        ),
        DiscoveredModel(
            id="ollama::qwen3:8b",
            name="qwen3:8b",
            source="ollama",
            base_url="http://localhost:11434",
            size_gb=4.9,
            status="ready",
            path_hint="localhost:11434",
        ),
        DiscoveredModel(
            id="lm_studio::qwen3:4b",
            name="qwen3:4b",
            source="lm_studio",
            base_url="http://localhost:1234/v1",
            size_gb=2.5,
            status="ready",
            path_hint="localhost:1234",
        ),
        DiscoveredModel(
            id="ollama::skillproof-qwen3-4b",
            name="skillproof-qwen3-4b",
            source="ollama",
            base_url="http://localhost:11434",
            size_gb=2.5,
            status="ready",
            path_hint="localhost:11434",
        ),
    ]
    models.sort(key=_rank_key)
    assert [m.name for m in models] == [
        "skillproof-qwen3-4b",
        "qwen3:4b",
        "qwen3:8b",
        "llama3.2:3b",
        "Qwen/Qwen3-4B",
    ]


def test_multi_runtime_aggregation_with_disk_scans(tmp_path: Path, monkeypatch) -> None:
    # Create fake HF cache and custom GGUF folder
    hf_snap = tmp_path / "hf" / "hub" / "models--Qwen--Qwen3-4B" / "snapshots" / "abc"
    hf_snap.mkdir(parents=True)
    (hf_snap / "model.bin").write_bytes(b"x" * (60 * 1024 * 1024))  # 60 MB

    gguf_dir = tmp_path / "ggufs"
    gguf_dir.mkdir()
    (gguf_dir / "mistral-7b-q4.gguf").write_bytes(b"y" * (60 * 1024 * 1024))  # 60 MB

    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))

    class FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    def fake_get(self, url):
        if "11434/api/tags" in url:
            return FakeResp(
                200,
                {
                    "models": [
                        {"name": "qwen3:8b", "size": int(4.9 * (1024**3))},
                    ]
                },
            )
        if "1234/v1/models" in url:
            return FakeResp(
                200,
                {"data": [{"id": "qwen2.5-coder-7b-instruct"}]},
            )
        raise httpx.ConnectError("Not running")

    monkeypatch.setattr(httpx.Client, "get", fake_get)

    res = scan_all_local_models(
        ollama_base_url="http://localhost:11434",
        custom_dir=str(gguf_dir),
    )
    sources = {m.source for m in res.models}
    assert "ollama" in sources
    assert "lm_studio" in sources
    assert "hf_cache" in sources
    assert "disk_gguf" in sources
    assert res.ollama_reachable is True
    assert res.local_ready_count == 2
    assert res.recommended_id == "ollama::qwen3:8b"
    assert res.models[0].recommended is True


def test_empty_offline_graceful(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HF_HOME", str(tmp_path / "empty_hf"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_local"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    def fake_get(self, url):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    res = scan_all_local_models(
        ollama_base_url="http://localhost:11434",
        custom_dir=str(tmp_path / "missing_dir"),
    )
    assert res.ollama_reachable is False
    assert res.local_ready_count == 0
    assert res.recommended_id is None
    assert res.scan_ms >= 0.0
