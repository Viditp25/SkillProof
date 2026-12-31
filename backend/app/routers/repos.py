"""Repository ingestion and sample listing endpoints."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from backend.app.db import get_db
from backend.app.schemas import (
    RepoIngestRequest,
    RepoIngestResponse,
    SampleRepoInfo,
    SkippedFile,
    SymbolSummary,
)
from backend.app.services.ast_indexer import index_repository_files
from backend.app.services.github_ingest import (
    fetch_github_repo,
    list_sample_repos,
    load_sample_repo,
)

router = APIRouter(prefix="/api/repos", tags=["repos"])


@router.get("/samples", response_model=list[SampleRepoInfo])
def get_samples() -> list[SampleRepoInfo]:
    """List built-in offline sample repositories."""
    return [SampleRepoInfo(**item) for item in list_sample_repos()]


@router.post("/ingest", response_model=RepoIngestResponse)
def ingest_repo(
    payload: RepoIngestRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> RepoIngestResponse:
    """Ingest a public GitHub URL or built-in sample repo and index its Python AST."""
    if not payload.github_url and not payload.sample_id:
        raise HTTPException(
            status_code=400,
            detail="Provide either 'github_url' or 'sample_id'.",
        )

    try:
        if payload.sample_id:
            repo = load_sample_repo(payload.sample_id)
        else:
            repo = fetch_github_repo(str(payload.github_url))
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to fetch repository: {exc}",
        ) from exc

    if not repo.files:
        raise HTTPException(
            status_code=400,
            detail="No eligible Python files were found in this repository.",
        )

    symbols, parse_errors = index_repository_files(
        [(f.path, f.content) for f in repo.files]
    )

    repo_id = uuid.uuid4().hex[:12]
    created_at = datetime.now(timezone.utc).isoformat()

    conn.execute(
        """
        INSERT INTO repos (id, source_type, url, name, file_count, total_bytes, skipped_files_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            repo_id,
            repo.source_type,
            repo.url,
            repo.name,
            len(repo.files),
            repo.total_bytes,
            json.dumps(repo.skipped_files),
            created_at,
        ),
    )

    for f in repo.files:
        conn.execute(
            """
            INSERT INTO files (repo_id, path, content, line_count, sha256)
            VALUES (?, ?, ?, ?, ?)
            """,
            (repo_id, f.path, f.content, f.line_count, f.sha256),
        )

    for sym in symbols:
        conn.execute(
            """
            INSERT INTO symbols
            (repo_id, file_path, symbol_name, symbol_type, start_line, end_line,
             decorators_json, imports_json, code_excerpt, has_try_finally, has_await)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                repo_id,
                sym.file_path,
                sym.symbol_name,
                sym.symbol_type,
                sym.start_line,
                sym.end_line,
                json.dumps(sym.decorators),
                json.dumps(sym.imports),
                sym.code_excerpt,
                int(sym.has_try_finally),
                int(sym.has_await),
            ),
        )

    conn.commit()

    sym_summaries = [
        SymbolSummary(
            file_path=s.file_path,
            symbol_name=s.symbol_name,
            symbol_type=s.symbol_type,
            start_line=s.start_line,
            end_line=s.end_line,
            decorators=s.decorators,
            has_try_finally=s.has_try_finally,
            has_await=s.has_await,
        )
        for s in symbols
        if s.symbol_type in ("function", "async_function", "class")
    ]

    return RepoIngestResponse(
        repo_id=repo_id,
        source_type=repo.source_type,
        url=repo.url,
        name=repo.name,
        file_count=len(repo.files),
        total_bytes=repo.total_bytes,
        skipped_files=[SkippedFile(**item) for item in repo.skipped_files],
        parse_errors=parse_errors,
        symbols=sym_summaries,
    )
