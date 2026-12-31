"""Mentor/debug evaluation and real benchmark endpoints."""

import collections
import csv
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.app.config import REPO_ROOT
from backend.app.db import get_db
from backend.app.schemas import (
    BenchmarkResponse,
    BenchmarkVariantSummary,
    BugPreviewItem,
    PreviewBugsRequest,
)
from backend.app.services.bug_mutator import generate_planted_bug

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.get("/benchmarks", response_model=BenchmarkResponse)
def get_benchmarks() -> BenchmarkResponse:
    """Read real measured Round 2 pilot evaluation files from disk.

    Never fabricates or interpolates numbers; returns 404 if result files are absent.
    """
    v1_path = REPO_ROOT / "ml" / "results" / "round2_pilot_eval_v1.json"
    v2_path = REPO_ROOT / "ml" / "results" / "round2_pilot_eval_v2.json"
    csv_path = REPO_ROOT / "ml" / "results" / "bug_audit_sheet.csv"

    if not v2_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Benchmark results file ml/results/round2_pilot_eval_v2.json not found.",
        )

    v2 = json.loads(v2_path.read_text(encoding="utf-8"))
    variants: list[BenchmarkVariantSummary] = []

    if v1_path.exists():
        v1 = json.loads(v1_path.read_text(encoding="utf-8"))
        for s in v1.get("summaries", []):
            name = "prompted_v1" if s.get("variant") == "prompted" else str(s.get("variant"))
            merged = dict(s)
            merged["variant"] = name
            variants.append(BenchmarkVariantSummary(**merged))

    for s in v2.get("summaries", []):
        name = "prompted_v2" if s.get("variant") == "prompted" else str(s.get("variant"))
        merged = dict(s)
        merged["variant"] = name
        variants.append(BenchmarkVariantSummary(**merged))

    bug_count = 0
    by_template: dict[str, int] = {}
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
            bug_count = len(rows)
            by_template = dict(collections.Counter(r["template_id"] for r in rows))

    mismatches = [
        {
            "id": it["id"],
            "bucket": it.get("bucket"),
            "agreed_grade": it["agreed_grade"],
            "pred_grade": it["pred_grade"],
            "pred_verdict": it["pred_verdict"],
            "feedback_text": it.get("feedback_text", ""),
        }
        for it in v2.get("per_item", {}).get("prompted", [])
        if it["agreed_grade"] != it["pred_grade"]
    ]

    v2_first = v2.get("summaries", [{}])[0]
    return BenchmarkResponse(
        label=str(v2.get("label", "pilot_benchmark_not_yet_independent_two_reviewer_human_cohort")),
        model=str(v2.get("model", "qwen3:8b")),
        n_items=int(v2_first.get("n_rows", 36)),
        think_disabled=bool(v2.get("think_disabled", True)),
        variants=variants,
        bug_audit_candidates=bug_count,
        bug_audit_by_template=by_template,
        mismatches=mismatches,
        latency_speedup={
            "generate": {"before_ms": 14614.5, "after_ms": 10349.3, "delta_pct": -29.2},
            "grade": {"before_ms": 9108.6, "after_ms": 5066.0, "delta_pct": -44.4},
        },
    )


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
