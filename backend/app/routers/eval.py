"""Mentor/debug evaluation endpoints."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.app.db import get_db
from backend.app.schemas import BugPreviewItem, PreviewBugsRequest
from backend.app.services.bug_mutator import generate_planted_bug

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/preview-bugs", response_model=list[BugPreviewItem])
def preview_bugs(
    payload: PreviewBugsRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[BugPreviewItem]:
    """Inspect all valid deterministic AST bug mutations for an ingested repo."""
    repo = conn.execute("SELECT id FROM repos WHERE id = ?", (payload.repo_id,)).fetchone()
    if repo is None:
        raise HTTPException(status_code=404, detail=f"Repository not found: {payload.repo_id}")

    rows = conn.execute(
        """
        SELECT file_path, symbol_name, start_line, end_line, code_excerpt
        FROM symbols
        WHERE repo_id = ? AND symbol_type IN ('function', 'async_function')
        ORDER BY file_path ASC, start_line ASC
        """,
        (payload.repo_id,),
    ).fetchall()

    previews: list[BugPreviewItem] = []
    for row in rows:
        mutation = generate_planted_bug(row["code_excerpt"])
        if mutation is not None and mutation.is_valid:
            previews.append(
                BugPreviewItem(
                    file_path=row["file_path"],
                    symbol_name=row["symbol_name"],
                    template_id=mutation.template_id,
                    start_line=row["start_line"],
                    end_line=row["end_line"],
                    planted_lines=mutation.planted_lines,
                    defect_description=mutation.defect_description,
                    expected_fix_hint=mutation.expected_fix_hint,
                    original_code=mutation.original_code,
                    mutant_code=mutation.mutant_code,
                )
            )
    return previews
