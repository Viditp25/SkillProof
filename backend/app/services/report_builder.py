"""Two-axis report aggregation and exact verdict summary builder.

Hard Rule: Never collapse `REPO EVIDENCE` and `UNDERSTANDING` into a single score.
"""

import json
import sqlite3

from backend.app.config import get_settings
from backend.app.schemas import (
    Citation,
    ReportResponse,
    SkillEvidenceSymbol,
    SkillMappingResult,
    TranscriptItem,
    UnderstandingLevel,
)

PRIVACY_NOTICES = {
    "local_ollama": (
        "Local Mode (Ollama): Repository code and answers remained on your device."
    ),
    "api": (
        "API Mode (Disclosed): Selected code snippets and answers were sent to the configured OpenAI-compatible endpoint."
    ),
}

DISCLAIMER_TEXT = (
    "A conversation aid for human reviewers. SkillProof is practice and mentor-assisted "
    "review — it does not serve as proctoring, proof of authorship, or a replacement for a "
    "live technical interview."
)


def compute_understanding(
    repo_evidence: str,
    core_scores: list[int],
) -> UnderstandingLevel:
    """Apply the exact two-axis understanding rule."""
    if repo_evidence == "NOT FOUND":
        return "NOT ASSESSED"
    if not core_scores:
        return "NOT ASSESSED"
    if all(score >= 2 for score in core_scores):
        return "DEMONSTRATED"
    if any(score == 0 for score in core_scores):
        return "NEEDS VERIFICATION"
    return "PARTIAL"


def _build_skill_narrative(
    skill_name: str,
    repo_evidence: str,
    understanding: UnderstandingLevel,
    items: list[TranscriptItem],
) -> tuple[str, str]:
    if repo_evidence == "NOT FOUND":
        return (
            f"No matching AST evidence for {skill_name} in core Python files",
            "Ask candidate to share a repo containing this skill or cover live",
        )
    if understanding == "NOT ASSESSED" or not any(i.answer_text is not None for i in items):
        return (
            f"Evidence located ({repo_evidence}) but no answers recorded yet",
            "Complete the defense questions for this skill",
        )

    bug_items = [i for i in items if i.category == "planted_bug" and i.total_score is not None]
    if understanding == "DEMONSTRATED":
        if bug_items:
            return (
                "Explained code flow and caught the planted bug",
                "Optionally probe scale, edge cases, or trade-offs live",
            )
        return (
            "Clearly explained code flow and design trade-offs",
            "Optionally test live debugging on a related module",
        )

    if bug_items and bug_items[0].total_score == 0:
        return (
            "Missed the planted bug location and defect impact",
            "Review exception-safe cleanup and error-path behavior together",
        )
    if bug_items and bug_items[0].location_score == 0:
        return (
            "Explained the concept partially but missed the planted bug line",
            "Walk through the exact mutant diff and line-by-line control flow",
        )
    if bug_items and bug_items[0].explanation_score == 0:
        return (
            "Located the planted bug line but explanation was incomplete",
            "Ask follow-up on runtime impact when an exception or retry occurs",
        )
    if understanding == "NEEDS VERIFICATION":
        return (
            "At least one defense answer contradicted or lacked code support",
            "Verify this area directly in a short live walkthrough",
        )
    return (
        "Partial understanding across flow, design, or verification prompts",
        "Probe the cited gap lines in a follow-up mentor review",
    )


def build_report(conn: sqlite3.Connection, session_id: str) -> ReportResponse:
    """Assemble the complete two-axis report and transcript for a session."""
    session_row = conn.execute(
        """
        SELECT s.*, r.name AS repo_name, r.url AS repo_url
        FROM sessions s
        JOIN repos r ON r.id = s.repo_id
        WHERE s.id = ?
        """,
        (session_id,),
    ).fetchone()
    if session_row is None:
        raise KeyError(f"Session not found: {session_id}")

    skill_rows = conn.execute(
        "SELECT * FROM session_skills WHERE session_id = ? ORDER BY id ASC",
        (session_id,),
    ).fetchall()

    q_rows = conn.execute(
        """
        SELECT q.*,
               a.answer_text,
               a.selected_lines_json,
               a.elapsed_sec,
               a.location_score,
               a.explanation_score,
               a.total_score,
               a.verdict_label,
               a.feedback_text,
               a.citations_json,
               a.invalid_citations_json
        FROM questions q
        LEFT JOIN answers a ON a.question_id = q.id
        WHERE q.session_id = ?
        ORDER BY q.order_index ASC
        """,
        (session_id,),
    ).fetchall()

    transcript: list[TranscriptItem] = []
    by_skill: dict[str, list[TranscriptItem]] = {}
    valid_citation_total = 0
    invalid_citation_total = 0
    bugs_planted = 0
    bugs_located = 0

    for row in q_rows:
        bug_meta = (
            json.loads(row["planted_bug_meta_json"])
            if row["planted_bug_meta_json"]
            else None
        )
        if bug_meta:
            bugs_planted += 1
            if row["location_score"] == 1:
                bugs_located += 1

        valid_cits = [
            Citation(**c) for c in json.loads(row["citations_json"] or "[]")
        ]
        invalid_cits = [
            Citation(**c) for c in json.loads(row["invalid_citations_json"] or "[]")
        ]
        valid_citation_total += len(valid_cits)
        invalid_citation_total += len(invalid_cits)

        item = TranscriptItem(
            question_id=row["id"],
            order_index=row["order_index"],
            skill_name=row["skill_name"],
            category=row["category"],
            prompt_text=row["prompt_text"],
            file_path=row["file_path"],
            start_line=row["start_line"],
            end_line=row["end_line"],
            original_code=row["original_code"],
            displayed_code=row["displayed_code"],
            planted_lines=bug_meta["planted_lines"] if bug_meta else None,
            defect_description=bug_meta["defect_description"] if bug_meta else None,
            template_id=bug_meta["template_id"] if bug_meta else None,
            answer_text=row["answer_text"],
            selected_lines=json.loads(row["selected_lines_json"] or "[]"),
            elapsed_sec=row["elapsed_sec"],
            location_score=row["location_score"],
            explanation_score=row["explanation_score"],
            total_score=row["total_score"],
            verdict_label=row["verdict_label"],
            feedback_text=row["feedback_text"],
            valid_citations=valid_cits,
            invalid_citations=invalid_cits,
        )
        transcript.append(item)
        by_skill.setdefault(row["skill_name"], []).append(item)

    skills: list[SkillMappingResult] = []
    for srow in skill_rows:
        s_name = srow["skill_name"]
        repo_evidence = srow["repo_evidence"]
        s_items = by_skill.get(s_name, [])
        core_scores = [
            item.total_score
            for item in s_items
            if item.category in ("code_flow", "design_choice", "planted_bug")
            and item.total_score is not None
        ]
        understanding = compute_understanding(repo_evidence, core_scores)
        summary, next_step = _build_skill_narrative(
            s_name, repo_evidence, understanding, s_items
        )

        # Persist freshly computed two-axis verdict
        conn.execute(
            """
            UPDATE session_skills
            SET understanding = ?, summary = ?, next_step = ?
            WHERE id = ?
            """,
            (understanding, summary, next_step, srow["id"]),
        )

        ev_syms = [
            SkillEvidenceSymbol(**e)
            for e in json.loads(srow["evidence_symbols_json"] or "[]")
        ]
        skills.append(
            SkillMappingResult(
                skill_name=s_name,
                repo_evidence=repo_evidence,
                understanding=understanding,
                evidence_symbols=ev_syms,
                summary=summary,
                next_step=next_step,
            )
        )
    conn.commit()

    mode = session_row["mode"]
    total_cits = valid_citation_total + invalid_citation_total
    citation_validity_pct = (
        round((valid_citation_total / total_cits) * 100.0, 1)
        if total_cits > 0
        else 100.0
    )

    return ReportResponse(
        session_id=session_row["id"],
        repo_id=session_row["repo_id"],
        repo_name=session_row["repo_name"],
        repo_url=session_row["repo_url"],
        mode=mode,
        model_name=session_row["model_name"],
        provider=get_settings().llm_provider,
        status=session_row["status"],
        started_at=session_row["started_at"],
        completed_at=session_row["completed_at"],
        privacy_notice=PRIVACY_NOTICES.get(mode, PRIVACY_NOTICES["local_ollama"]),
        disclaimer=DISCLAIMER_TEXT,
        skills=skills,
        transcript=transcript,
        stats={
            "total_questions": len(transcript),
            "answered_questions": sum(1 for t in transcript if t.answer_text is not None),
            "planted_bugs": bugs_planted,
            "planted_bugs_located": bugs_located,
            "valid_citations": valid_citation_total,
            "invalid_citations": invalid_citation_total,
            "citation_validity_pct": citation_validity_pct,
        },
    )
