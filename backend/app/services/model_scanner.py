"""Universal local model discovery across live servers and on-disk caches.

Scans in parallel with short timeouts (0.8-1.2s) so discovery finishes quickly.
Strictly read-only metadata scanning for on-disk directories (depth <= 4).
"""

from __future__ import annotations

import ipaddress
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx

from backend.app.config import get_settings

ModelSource = Literal[
    "ollama",
    "lm_studio",
    "jan",
    "llama_cpp",
    "local_openai",
    "hf_cache",
    "disk_gguf",
]

ModelStatus = Literal["ready", "on_disk"]


@dataclass
class DiscoveredModel:
    """Unified schema for both live local server models and on-disk downloads."""

    id: str
    name: str
    source: ModelSource
    base_url: str | None
    size_gb: float | None
    status: ModelStatus
    path_hint: str
    recommended: bool = False
    recommend_reason: str = ""
    how_to_enable: str = ""


@dataclass
class ModelScanResult:
    """Aggregate result returned by GET /api/models/local."""

    models: list[DiscoveredModel] = field(default_factory=list)
    recommended_id: str | None = None
    scanned_sources: list[str] = field(default_factory=list)
    scan_ms: float = 0.0
    ollama_reachable: bool = False
    local_ready_count: int = 0


def _is_allowed_custom_url(url: str) -> bool:
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme == "https" and parsed.netloc:
        return True
    if parsed.scheme == "http" and parsed.hostname:
        host = parsed.hostname.lower()
        if host in ("localhost", "127.0.0.1"):
            return True
        try:
            ip = ipaddress.ip_address(host)
            return ip.is_private or ip.is_loopback
        except ValueError:
            return False
    return False


def _dir_size_gb(path: Path, max_files: int = 200) -> float | None:
    total = 0
    seen = 0
    try:
        for p in path.rglob("*"):
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    continue
                seen += 1
                if seen >= max_files:
                    break
    except OSError:
        return None
    if total == 0:
        return None
    return round(total / (1024**3), 2)


def _rank_key(m: DiscoveredModel) -> tuple[int, int, int, float, str]:
    """Lower tuple sorts first (best recommendation)."""
    # 1. Prefer live ready servers over on_disk downloads
    status_rank = 0 if m.status == "ready" else 1

    # 2. Prefer SkillProof fine-tuned & Qwen3 family
    low = m.name.lower()
    if low.startswith("skillproof-"):
        family_rank = 0
    elif low == "qwen3:4b" or low.startswith("qwen3:4b-") or "qwen3-4b" in low:
        family_rank = 1
    elif low == "qwen3:8b" or low.startswith("qwen3:8b-") or "qwen3-8b" in low:
        family_rank = 2
    elif "qwen3" in low:
        family_rank = 3
    elif "qwen2.5" in low or "qwen2" in low or "qwen" in low:
        family_rank = 4
    elif any(k in low for k in ("llama-3", "llama3", "gemma-3", "gemma3", "mistral", "deepseek", "phi")):
        family_rank = 5
    else:
        family_rank = 6

    # 3. Favor practical local size (2 GB - 12 GB)
    if m.size_gb is None:
        size_rank = 1
        size_dist = 0.0
    elif 2.0 <= m.size_gb <= 12.0:
        size_rank = 0
        size_dist = abs(m.size_gb - 5.0)
    else:
        size_rank = 2
        size_dist = abs(m.size_gb - 6.0)

    return (status_rank, family_rank, size_rank, size_dist, m.name.lower())


def _recommend_reason(m: DiscoveredModel) -> str:
    parts: list[str] = []
    if m.status == "ready":
        parts.append(f"running on {m.source}")
    else:
        parts.append("found on disk")
    low = m.name.lower()
    if low.startswith("skillproof-"):
        parts.append("SkillProof fine-tuned")
    elif "qwen3" in low:
        parts.append("Qwen3 family (fast think:false JSON)")
    elif "qwen" in low:
        parts.append("Qwen family")
    elif any(k in low for k in ("llama-3", "llama3", "gemma", "mistral", "deepseek", "phi")):
        parts.append("strong local instruct model")
    if m.size_gb is not None and 2.0 <= m.size_gb <= 12.0:
        parts.append(f"{m.size_gb:.1f} GB laptop-friendly size")
    elif m.size_gb is not None:
        parts.append(f"{m.size_gb:.1f} GB")
    return " · ".join(parts)


def _probe_ollama(base_url: str) -> tuple[bool, list[DiscoveredModel]]:
    clean = base_url.rstrip("/")
    models: list[DiscoveredModel] = []
    try:
        with httpx.Client(timeout=1.2) as client:
            resp = client.get(f"{clean}/api/tags")
            if resp.status_code != 200:
                return False, []
            data = resp.json()
            for item in data.get("models", []):
                name = str(item.get("name", "")).strip()
                if not name:
                    continue
                size_b = item.get("size")
                size_gb = round(float(size_b) / (1024**3), 2) if isinstance(size_b, (int, float)) else None
                models.append(
                    DiscoveredModel(
                        id=f"ollama::{name}",
                        name=name,
                        source="ollama",
                        base_url=clean,
                        size_gb=size_gb,
                        status="ready",
                        path_hint="localhost:11434",
                        how_to_enable="Ready via Ollama",
                    )
                )
            return True, models
    except Exception:
        return False, []


def _probe_openai_local(
    source: ModelSource,
    base_url: str,
    label: str,
    timeout: float = 0.9,
) -> list[DiscoveredModel]:
    clean = base_url.rstrip("/")
    # Accept either http://host:port or http://host:port/v1
    models_url = f"{clean}/models" if clean.endswith("/v1") else f"{clean}/v1/models"
    chat_base = clean if clean.endswith("/v1") else f"{clean}/v1"
    host_hint = urlparse(clean).netloc or label
    models: list[DiscoveredModel] = []
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(models_url)
            if resp.status_code != 200:
                return []
            data = resp.json()
            for item in data.get("data", []):
                name = str(item.get("id", "")).strip()
                if not name:
                    continue
                models.append(
                    DiscoveredModel(
                        id=f"{source}::{host_hint}::{name}",
                        name=name,
                        source=source,
                        base_url=chat_base,
                        size_gb=None,
                        status="ready",
                        path_hint=host_hint,
                        how_to_enable=f"Ready via {label}",
                    )
                )
            return models
    except Exception:
        return []


def _scan_hf_cache() -> list[DiscoveredModel]:
    hf_home = os.environ.get("HF_HOME")
    hub_dir = Path(hf_home) / "hub" if hf_home else Path.home() / ".cache" / "huggingface" / "hub"
    if not hub_dir.is_dir():
        return []
    found: list[DiscoveredModel] = []
    try:
        for entry in sorted(hub_dir.iterdir()):
            if not entry.is_dir() or not entry.name.startswith("models--"):
                continue
            snapshots = entry / "snapshots"
            if not snapshots.is_dir():
                continue
            size_gb = _dir_size_gb(snapshots, max_files=120)
            if size_gb is None or size_gb < 0.05:
                continue
            parts = entry.name.removeprefix("models--").split("--")
            display = "/".join(parts) if len(parts) >= 2 else entry.name
            found.append(
                DiscoveredModel(
                    id=f"hf_cache::{display}",
                    name=display,
                    source="hf_cache",
                    base_url=None,
                    size_gb=size_gb,
                    status="on_disk",
                    path_hint="~/.cache/huggingface/hub",
                    how_to_enable="Serve with vLLM, llama.cpp, or import into Ollama",
                )
            )
    except OSError:
        return []
    return found


def _scan_gguf_dir(root: Path, hint: str, enable_msg: str, max_depth: int = 4) -> list[DiscoveredModel]:
    if not root.is_dir():
        return []
    found: list[DiscoveredModel] = []
    root_depth = len(root.parts)
    try:
        for dirpath, dirnames, filenames in os.walk(root):
            cur = Path(dirpath)
            dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__")]
            if len(cur.parts) - root_depth >= max_depth:
                dirnames[:] = []
            for fname in filenames:
                low_name = fname.lower()
                if low_name.endswith(".gguf") and not low_name.startswith("mmproj"):
                    fpath = cur / fname
                    try:
                        size_gb = round(fpath.stat().st_size / (1024**3), 2)
                    except OSError:
                        size_gb = None
                    if size_gb is not None and size_gb < 0.05:
                        continue
                    found.append(
                        DiscoveredModel(
                            id=f"disk_gguf::{fname}",
                            name=fname.removesuffix(".gguf"),
                            source="disk_gguf",
                            base_url=None,
                            size_gb=size_gb,
                            status="on_disk",
                            path_hint=hint,
                            how_to_enable=enable_msg,
                        )
                    )
    except OSError:
        return []
    return found


def scan_all_local_models(
    ollama_base_url: str | None = None,
    custom_base_url: str | None = None,
    custom_dir: str | None = None,
) -> ModelScanResult:
    """Scan live local servers and on-disk caches in parallel."""
    t0 = time.perf_counter()
    settings = get_settings()
    ollama_url = (ollama_base_url or settings.ollama_base_url).rstrip("/")

    scanned_sources = [
        "ollama",
        "lm_studio",
        "jan",
        "llama_cpp",
        "local_openai:5000",
        "local_openai:8001",
        "hf_cache",
        "lm_studio_disk",
        "gpt4all_disk",
    ]

    result = ModelScanResult(scanned_sources=scanned_sources)
    all_models: list[DiscoveredModel] = []

    with ThreadPoolExecutor(max_workers=8) as pool:
        f_ollama = pool.submit(_probe_ollama, ollama_url)
        futures = [
            pool.submit(_probe_openai_local, "lm_studio", "http://localhost:1234", "LM Studio", 0.9),
            pool.submit(_probe_openai_local, "jan", "http://localhost:1337", "Jan", 0.8),
            pool.submit(_probe_openai_local, "llama_cpp", "http://localhost:8080", "llama.cpp", 0.8),
            pool.submit(_probe_openai_local, "local_openai", "http://localhost:5000", "Text-Gen/LocalAI", 0.8),
            pool.submit(_probe_openai_local, "local_openai", "http://localhost:8001", "vLLM/LocalAI", 0.8),
        ]
        if custom_base_url and custom_base_url.strip():
            c_url = custom_base_url.strip()
            if _is_allowed_custom_url(c_url):
                scanned_sources.append("custom_server")
                futures.append(
                    pool.submit(_probe_openai_local, "local_openai", c_url, "Custom Local Server", 1.2)
                )

        ollama_ok, ollama_models = f_ollama.result()
        result.ollama_reachable = ollama_ok
        all_models.extend(ollama_models)

        for fut in as_completed(futures):
            try:
                all_models.extend(fut.result())
            except Exception:
                continue

    # Read-only on-disk scans
    all_models.extend(_scan_hf_cache())
    home = Path.home()
    all_models.extend(
        _scan_gguf_dir(
            home / ".lmstudio" / "models",
            "~/.lmstudio/models",
            "Load in LM Studio → Local Server",
        )
    )
    all_models.extend(
        _scan_gguf_dir(
            home / ".cache" / "lm-studio" / "models",
            "~/.cache/lm-studio/models",
            "Load in LM Studio → Local Server",
        )
    )
    local_app_data = os.environ.get("LOCALAPPDATA")
    gpt4all_dirs = [home / ".local" / "share" / "nomic.ai" / "GPT4All"]
    if local_app_data:
        gpt4all_dirs.append(Path(local_app_data) / "nomic.ai" / "GPT4All")
    for gdir in gpt4all_dirs:
        all_models.extend(
            _scan_gguf_dir(gdir, "GPT4All models", "Start GPT4All Local API Server")
        )

    extra_dir = (custom_dir or settings.local_models_dir or "").strip()
    if extra_dir:
        scanned_sources.append("custom_dir")
        all_models.extend(
            _scan_gguf_dir(
                Path(extra_dir),
                "LOCAL_MODELS_DIR",
                "Serve via llama.cpp, LM Studio, or Ollama",
            )
        )

    # Deduplicate by (source, name)
    deduped: list[DiscoveredModel] = []
    seen: set[tuple[str, str]] = set()
    for m in all_models:
        key = (m.source, m.name.lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(m)

    deduped.sort(key=_rank_key)
    if deduped:
        deduped[0].recommended = True
        deduped[0].recommend_reason = _recommend_reason(deduped[0])
        result.recommended_id = deduped[0].id
        for m in deduped[1:]:
            m.recommend_reason = _recommend_reason(m)

    result.models = deduped
    result.local_ready_count = sum(1 for m in deduped if m.status == "ready")
    result.scan_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return result


def to_dict_list(models: list[DiscoveredModel]) -> list[dict]:
    return [asdict(m) for m in models]
