"""Session lifecycle, Q&A defense, two-axis report, and export endpoints."""

import json
import sqlite3

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse

from backend.app.db import get_db
from backend.app.schemas import (
    AnswerEvaluationResponse,
    CreateSessionRequest,
    PrepareAnswerPromptRequest,
    PrepareAnswerPromptResponse,
    QuestionPublic,
    ReportResponse,
    SessionListItem,
    SessionResponse,
    SubmitAnswerRequest,
)
from backend.app.services.report_builder import build_report
from backend.app.services.session_engine import (
    create_session,
    get_next_question,
    get_session,
    prepare_answer_prompt,
    submit_answer,
)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.get("", response_model=list[SessionListItem])
def api_list_sessions(
    conn: sqlite3.Connection = Depends(get_db),
) -> list[SessionListItem]:
    """List recent sessions from SQLite ordered newest-first."""
    rows = conn.execute(
        """
        SELECT s.*, r.name AS repo_name, r.source_type AS source_type,
               (SELECT COUNT(*) FROM questions q WHERE q.session_id = s.id) AS total_questions,
               (SELECT COUNT(*) FROM answers a JOIN questions q ON q.id = a.question_id WHERE q.session_id = s.id) AS answered_questions
        FROM sessions s
        JOIN repos r ON r.id = s.repo_id
        ORDER BY s.started_at DESC
        LIMIT 50
        """
    ).fetchall()

    items: list[SessionListItem] = []
    for row in rows:
        skill_rows = conn.execute(
            "SELECT understanding FROM session_skills WHERE session_id = ?",
            (row["id"],),
        ).fetchall()
        counts: dict[str, int] = {}
        for sr in skill_rows:
            u = sr["understanding"]
            counts[u] = counts.get(u, 0) + 1
        items.append(
            SessionListItem(
                id=row["id"],
                repo_id=row["repo_id"],
                repo_name=row["repo_name"],
                source_type=row["source_type"],
                mode=row["mode"],
                model_name=row["model_name"],
                status=row["status"],
                claimed_skills=json.loads(row["claimed_skills_json"] or "[]"),
                started_at=row["started_at"],
                completed_at=row["completed_at"],
                total_questions=int(row["total_questions"]),
                answered_questions=int(row["answered_questions"]),
                skill_verdicts=counts,
            )
        )
    return items


@router.post("", response_model=SessionResponse)
def api_create_session(
    payload: CreateSessionRequest,
    conn: sqlite3.Connection = Depends(get_db),
    x_llm_api_key: str | None = Header(default=None, alias="X-LLM-API-Key"),
    x_llm_base_url: str | None = Header(default=None, alias="X-LLM-Base-URL"),
    x_llm_model: str | None = Header(default=None, alias="X-LLM-Model"),
    x_llm_local_model: str | None = Header(default=None, alias="X-LLM-Local-Model"),
    x_llm_local_source: str | None = Header(default=None, alias="X-LLM-Local-Source"),
) -> SessionResponse:
    """Create a new SkillProof code-defense session.

    BYOK headers are kept strictly in memory and never persisted to SQLite or logs.
    """
    try:
        return create_session(
            conn=conn,
            repo_id=payload.repo_id,
            claimed_skills=payload.claimed_skills,
            mode=payload.mode,
            api_key=x_llm_api_key,
            base_url=x_llm_base_url,
            model_override=x_llm_model,
            local_model=x_llm_local_model,
            local_source=x_llm_local_source,
            client_llm_relay=payload.client_llm_relay,
            model_name_override=payload.model_name_override,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{session_id}", response_model=SessionResponse)
def api_get_session(
    session_id: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> SessionResponse:
    """Get full session metadata and AST-mapped skills."""
    try:
        return get_session(conn, session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{session_id}")
def api_delete_session(
    session_id: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict[str, str]:
    """Delete a session and its cascaded skills, questions, and answers from SQLite."""
    row = conn.execute("SELECT id FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
    conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    conn.commit()
    return {"status": "deleted", "session_id": session_id}


@router.get("/{session_id}/next", response_model=QuestionPublic | None)
def api_next_question(
    session_id: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> QuestionPublic | None:
    """Return the next unanswered question without leaking planted bug metadata."""
    try:
        get_session(conn, session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return get_next_question(conn, session_id)


@router.post("/{session_id}/prepare-answer-prompt", response_model=PrepareAnswerPromptResponse)
def api_prepare_answer_prompt(
    session_id: str,
    payload: PrepareAnswerPromptRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> PrepareAnswerPromptResponse:
    """Return the exact injection-fenced prompt for browser-bridged local inference."""
    try:
        messages, fallback = prepare_answer_prompt(
            conn=conn,
            session_id=session_id,
            question_id=payload.question_id,
            answer_text=payload.answer_text,
        )
        return PrepareAnswerPromptResponse(
            question_id=payload.question_id,
            messages=messages,
            fallback_payload=fallback,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{session_id}/answer", response_model=AnswerEvaluationResponse)
def api_submit_answer(
    session_id: str,
    payload: SubmitAnswerRequest,
    conn: sqlite3.Connection = Depends(get_db),
    x_llm_api_key: str | None = Header(default=None, alias="X-LLM-API-Key"),
    x_llm_base_url: str | None = Header(default=None, alias="X-LLM-Base-URL"),
    x_llm_model: str | None = Header(default=None, alias="X-LLM-Model"),
    x_llm_local_model: str | None = Header(default=None, alias="X-LLM-Local-Model"),
    x_llm_local_source: str | None = Header(default=None, alias="X-LLM-Local-Source"),
) -> AnswerEvaluationResponse:
    """Submit a defense answer and receive deterministic + AST-cited feedback."""
    try:
        return submit_answer(
            conn=conn,
            session_id=session_id,
            question_id=payload.question_id,
            answer_text=payload.answer_text,
            selected_lines=payload.selected_lines,
            elapsed_sec=payload.elapsed_sec,
            api_key=x_llm_api_key,
            base_url=x_llm_base_url,
            model_override=x_llm_model,
            local_model=x_llm_local_model,
            local_source=x_llm_local_source,
            raw_model_response=payload.raw_model_response,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        msg = str(exc)
        status_code = 409 if "already been answered" in msg.lower() else 400
        raise HTTPException(status_code=status_code, detail=msg) from exc


@router.get("/{session_id}/report", response_model=ReportResponse)
def api_get_report(
    session_id: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> ReportResponse:
    """Return the two-axis report and complete defense transcript."""
    try:
        return build_report(conn, session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{session_id}/export")
def api_export_report(
    session_id: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> JSONResponse:
    """Download the complete two-axis report as JSON."""
    try:
        report = build_report(conn, session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(
        content=json.loads(report.model_dump_json()),
        headers={
            "Content-Disposition": f'attachment; filename="skillproof-report-{session_id}.json"'
        },
    )
