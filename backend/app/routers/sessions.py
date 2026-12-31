"""Session lifecycle, Q&A defense, two-axis report, and export endpoints."""

import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from backend.app.db import get_db
from backend.app.schemas import (
    AnswerEvaluationResponse,
    CreateSessionRequest,
    QuestionPublic,
    ReportResponse,
    SessionResponse,
    SubmitAnswerRequest,
)
from backend.app.services.report_builder import build_report
from backend.app.services.session_engine import (
    create_session,
    get_next_question,
    get_session,
    submit_answer,
)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.post("", response_model=SessionResponse)
def api_create_session(
    payload: CreateSessionRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> SessionResponse:
    """Create a new SkillProof code-defense session."""
    try:
        return create_session(
            conn=conn,
            repo_id=payload.repo_id,
            claimed_skills=payload.claimed_skills,
            mode=payload.mode,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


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


@router.post("/{session_id}/answer", response_model=AnswerEvaluationResponse)
def api_submit_answer(
    session_id: str,
    payload: SubmitAnswerRequest,
    conn: sqlite3.Connection = Depends(get_db),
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
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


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
