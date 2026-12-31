"""Dynamic local model discovery for Ollama and optional LM Studio."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import httpx

from backend.app.config import get_settings


@dataclass
class LocalModelInfo:
    """Metadata describing an installed local model."""

    name: str
    provider: Literal["ollama", "lm_studio"]
    size_gb: float | None = None
    family: str = ""
    parameter_size: str = ""
    quantization_level: str = ""
    recommended: bool = False


@dataclass
class LocalModelsDiscovery:
    """Result of probing local runtimes on the host device."""

    ollama_reachable: bool = False
    lm_studio_reachable: bool = False
    models: list[LocalModelInfo] = field(default_factory=list)
    recommended_model: str | None = None


def pick_recommended_model(model_names: list[str]) -> str | None:
    """Choose best default local model: skillproof-* > qwen3:4b > qwen3:8b > qwen* > first."""
    if not model_names:
        return None
    lowered = [(n, n.lower()) for n in model_names]
    for orig, low in lowered:
        if low.startswith("skillproof-"):
            return orig
    for orig, low in lowered:
        if low == "qwen3:4b" or low.startswith("qwen3:4b-"):
            return orig
    for orig, low in lowered:
        if low == "qwen3:8b" or low.startswith("qwen3:8b-"):
            return orig
    for orig, low in lowered:
        if "qwen" in low:
            return orig
    return model_names[0]


def discover_local_models(
    ollama_base_url: str | None = None,
    lm_studio_url: str = "http://localhost:1234/v1/models",
) -> LocalModelsDiscovery:
    """Probe Ollama (/api/tags) and optionally LM Studio (/v1/models) with short timeouts."""
    base = (ollama_base_url or get_settings().ollama_base_url).rstrip("/")
    discovery = LocalModelsDiscovery()

    # 1. Probe Ollama
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(f"{base}/api/tags")
            if resp.status_code == 200:
                discovery.ollama_reachable = True
                data = resp.json()
                for item in data.get("models", []):
                    name = str(item.get("name", "")).strip()
                    if not name:
                        continue
                    size_bytes = item.get("size")
                    size_gb = (
                        round(float(size_bytes) / (1024**3), 2)
                        if isinstance(size_bytes, (int, float))
                        else None
                    )
                    details = item.get("details") or {}
                    discovery.models.append(
                        LocalModelInfo(
                            name=name,
                            provider="ollama",
                            size_gb=size_gb,
                            family=str(details.get("family", "")),
                            parameter_size=str(details.get("parameter_size", "")),
                            quantization_level=str(details.get("quantization_level", "")),
                        )
                    )
    except Exception:
        discovery.ollama_reachable = False

    # 2. Optional bonus probe: LM Studio OpenAI-compatible local runtime
    try:
        with httpx.Client(timeout=1.0) as client:
            resp = client.get(lm_studio_url)
            if resp.status_code == 200:
                discovery.lm_studio_reachable = True
                data = resp.json()
                for item in data.get("data", []):
                    name = str(item.get("id", "")).strip()
                    if name and not any(m.name == name for m in discovery.models):
                        discovery.models.append(
                            LocalModelInfo(
                                name=name,
                                provider="lm_studio",
                            )
                        )
    except Exception:
        discovery.lm_studio_reachable = False

    recommended = pick_recommended_model([m.name for m in discovery.models])
    discovery.recommended_model = recommended
    for m in discovery.models:
        m.recommended = m.name == recommended

    return discovery
