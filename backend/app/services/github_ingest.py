"""Static repository ingestion from public GitHub URLs or built-in samples.

Hard Rule: Never execute, import, or evaluate any repository file.
"""

import hashlib
import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import httpx

from backend.app.config import get_settings

GITHUB_URL_RE = re.compile(
    r"^https://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)

SKIP_DIR_PARTS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "migrations",
    "alembic",
    "dist",
    "build",
    ".next",
}

SKIP_FILE_PATTERNS = ("test_", "_test.py")

SAMPLE_METADATA: dict[str, dict[str, object]] = {
    "fastapi_users_app": {
        "name": "FastAPI Users App",
        "description": "Mini FastAPI + SQLAlchemy + Pydantic CRUD service with db.py get_session() try/finally cleanup.",
        "suggested_skills": [
            "SQLAlchemy sessions",
            "FastAPI routing",
            "Pydantic validation",
        ],
    },
    "async_worker_app": {
        "name": "Async Worker App",
        "description": "Async FastAPI + httpx webhook worker demonstrating await, retries, and context-managed file logs.",
        "suggested_skills": [
            "Async concurrency",
            "Error handling",
            "File/DB I/O",
        ],
    },
}


@dataclass
class IngestedFile:
    """In-memory representation of a single accepted Python file."""

    path: str
    content: str
    line_count: int
    sha256: str


@dataclass
class IngestedRepo:
    """Result of ingesting a GitHub or sample repository."""

    source_type: Literal["github", "sample"]
    url: str | None
    name: str
    files: list[IngestedFile] = field(default_factory=list)
    skipped_files: list[dict[str, str]] = field(default_factory=list)
    total_bytes: int = 0


def parse_github_url(url: str) -> tuple[str, str]:
    """Validate and extract (owner, repo) from a public HTTPS GitHub URL."""
    cleaned = url.strip()
    match = GITHUB_URL_RE.match(cleaned)
    if not match:
        raise ValueError(
            "Invalid GitHub URL. Expected https://github.com/<owner>/<repo>"
        )
    return match.group("owner"), match.group("repo")


def list_sample_repos() -> list[dict[str, object]]:
    """List built-in offline sample repositories available under samples/."""
    samples_dir = Path(get_settings().skillproof_samples_dir)
    items: list[dict[str, object]] = []
    if not samples_dir.exists():
        return items

    for sample_id, meta in SAMPLE_METADATA.items():
        target = samples_dir / sample_id
        if not target.is_dir():
            continue
        py_files = [
            p for p in sorted(target.rglob("*.py")) if "__pycache__" not in p.parts
        ]
        items.append(
            {
                "sample_id": sample_id,
                "name": meta["name"],
                "description": meta["description"],
                "suggested_skills": meta["suggested_skills"],
                "file_count": len(py_files),
            }
        )
    return items


def _should_skip_path(rel_path: str) -> str | None:
    """Return a skip reason if a file path should be excluded, else None."""
    normalized = rel_path.replace("\\", "/").lstrip("./")
    parts = Path(normalized).parts
    if any(part.lower() in SKIP_DIR_PARTS for part in parts[:-1]):
        return "excluded_directory"
    filename = Path(normalized).name
    if not filename.endswith(".py"):
        return "non_python_file"
    if filename.startswith(SKIP_FILE_PATTERNS[0]) or filename.endswith(
        SKIP_FILE_PATTERNS[1]
    ):
        return "test_file"
    return None


def _decode_python_bytes(raw: bytes) -> str | None:
    """Safely decode UTF-8 text and reject binary payloads containing NUL bytes."""
    if b"\x00" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def load_sample_repo(sample_id: str) -> IngestedRepo:
    """Load a built-in sample repository completely offline."""
    if sample_id not in SAMPLE_METADATA:
        raise ValueError(f"Unknown sample repository: {sample_id}")

    settings = get_settings()
    target = Path(settings.skillproof_samples_dir) / sample_id
    if not target.is_dir():
        raise FileNotFoundError(f"Sample directory not found: {target}")

    repo = IngestedRepo(
        source_type="sample",
        url=None,
        name=str(SAMPLE_METADATA[sample_id]["name"]),
    )

    for path in sorted(target.rglob("*")):
        if not path.is_file():
            continue
        rel_path = path.relative_to(target).as_posix()
        skip_reason = _should_skip_path(rel_path)
        if skip_reason:
            repo.skipped_files.append({"path": rel_path, "reason": skip_reason})
            continue
        raw = path.read_bytes()
        if len(raw) > settings.max_file_bytes:
            repo.skipped_files.append({"path": rel_path, "reason": "exceeds_max_file_bytes"})
            continue
        if len(repo.files) >= settings.max_files:
            repo.skipped_files.append({"path": rel_path, "reason": "exceeds_max_files"})
            continue
        if repo.total_bytes + len(raw) > settings.max_total_bytes:
            repo.skipped_files.append({"path": rel_path, "reason": "exceeds_max_total_bytes"})
            continue
        content = _decode_python_bytes(raw)
        if content is None:
            repo.skipped_files.append({"path": rel_path, "reason": "binary_or_non_utf8"})
            continue
        sha = hashlib.sha256(raw).hexdigest()
        line_count = len(content.splitlines()) or 1
        repo.files.append(
            IngestedFile(
                path=rel_path,
                content=content,
                line_count=line_count,
                sha256=sha,
            )
        )
        repo.total_bytes += len(raw)

    return repo


def fetch_github_repo(url: str) -> IngestedRepo:
    """Fetch a public GitHub repository zipball with strict size and file caps."""
    owner, repo_name = parse_github_url(url)
    settings = get_settings()

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SkillProof-Static-Indexer/1.0",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    zip_url = f"https://api.github.com/repos/{owner}/{repo_name}/zipball"
    with httpx.Client(timeout=25.0, follow_redirects=True) as client:
        response = client.get(zip_url, headers=headers)
        if response.status_code == 404:
            raise ValueError(
                f"GitHub repository '{owner}/{repo_name}' was not found or is private."
            )
        if response.status_code == 403:
            raise ValueError(
                "GitHub API rate limit reached. Try again later, set GITHUB_TOKEN, or use a built-in sample repo."
            )
        response.raise_for_status()
        zip_bytes = response.content

    repo = IngestedRepo(
        source_type="github",
        url=f"https://github.com/{owner}/{repo_name}",
        name=f"{owner}/{repo_name}",
    )

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        for info in sorted(archive.infolist(), key=lambda i: i.filename):
            if info.is_dir():
                continue
            parts = info.filename.split("/", 1)
            rel_path = parts[1] if len(parts) == 2 else parts[0]
            if not rel_path:
                continue
            skip_reason = _should_skip_path(rel_path)
            if skip_reason:
                repo.skipped_files.append({"path": rel_path, "reason": skip_reason})
                continue
            if info.file_size > settings.max_file_bytes:
                repo.skipped_files.append(
                    {"path": rel_path, "reason": "exceeds_max_file_bytes"}
                )
                continue
            if len(repo.files) >= settings.max_files:
                repo.skipped_files.append(
                    {"path": rel_path, "reason": "exceeds_max_files"}
                )
                continue
            if repo.total_bytes + info.file_size > settings.max_total_bytes:
                repo.skipped_files.append(
                    {"path": rel_path, "reason": "exceeds_max_total_bytes"}
                )
                continue
            raw = archive.read(info.filename)
            content = _decode_python_bytes(raw)
            if content is None:
                repo.skipped_files.append(
                    {"path": rel_path, "reason": "binary_or_non_utf8"}
                )
                continue
            sha = hashlib.sha256(raw).hexdigest()
            line_count = len(content.splitlines()) or 1
            repo.files.append(
                IngestedFile(
                    path=rel_path,
                    content=content,
                    line_count=line_count,
                    sha256=sha,
                )
            )
            repo.total_bytes += len(raw)

    return repo
