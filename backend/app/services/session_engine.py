"""Session engine: question generation, timer, planted-bug verification, and adaptive follow-up."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from backend.app.config import get_settings
from backend.app.schemas import (
    AnswerEvaluationResponse,
    QuestionPublic,
    SessionMode,
    SessionResponse,
    SkillEvidenceSymbol,
    SkillMappingResult,
    VerdictLabel,
)
from backend.app.services.bug_mutator import MutationResult, generate_planted_bug
from backend.app.services.citation_check import validate_citations
from backend.app.services.llm_client import (
    LLMClient,
    _extract_json_object,
    mock_grade_answer,
)
from backend.app.services.model_scanner import scan_all_local_models
from backend.app.services.prompts import (
    build_followup_prompt,
    build_grade_prompt,
    build_question_prompt,
)
from backend.app.services.skill_mapper import SymbolRecord, map_skills_to_ast

ALLOWED_VERDICTS = {
    "SUPPORTED",
    "PARTIALLY_SUPPORTED",
    "CONTRADICTED",
    "UNSUPPORTED_BY_CODE",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_symbol_records(conn: sqlite3.Connection, repo_id: str) -> list[SymbolRecord]:
    rows = conn.execute(
        "SELECT * FROM symbols WHERE repo_id = ? ORDER BY file_path ASC, start_line ASC",
        (repo_id,),
    ).fetchall()
    return [
        SymbolRecord(
            file_path=row["file_path"],
            symbol_name=row["symbol_name"],
            symbol_type=row["symbol_type"],
            start_line=row["start_line"],
            end_line=row["end_line"],
            decorators=json.loads(row["decorators_json"] or "[]"),
            imports=json.loads(row["imports_json"] or "[]"),
            code_excerpt=row["code_excerpt"],
            has_try_finally=bool(row["has_try_finally"]),
            has_await=bool(row["has_await"]),
        )
        for row in rows
    ]


def _preferred_templates_for_skill(skill_name: str) -> tuple[str, ...]:
    s = skill_name.lower()
    if "sql" in s or "session" in s or "db" in s:
        return ("unwrap_try_finally", "drop_context_manager", "remove_error_return", "invert_boundary")
    if "async" in s or "await" in s or "concur" in s:
        return ("drop_await", "remove_error_return", "drop_context_manager")
    if "error" in s or "except" in s or "retry" in s:
        return ("remove_error_return", "unwrap_try_finally", "invert_boundary")
    if "file" in s or "i/o" in s:
        return ("drop_context_manager", "unwrap_try_finally", "remove_error_return")
    return ("unwrap_try_finally", "drop_await", "remove_error_return", "invert_boundary", "drop_context_manager")


def _find_best_bug_candidate(
    skill_name: str,
    evidence_symbols: list[SkillEvidenceSymbol],
    all_symbols: list[SymbolRecord],
) -> tuple[SymbolRecord, MutationResult] | None:
    preferred = _preferred_templates_for_skill(skill_name)
    sym_map = {
        (s.file_path, s.symbol_name, s.start_line): s
        for s in all_symbols
        if s.symbol_type in ("function", "async_function")
    }
    ordered_candidates: list[SymbolRecord] = []
    for ev in evidence_symbols:
        key = (ev.file_path, ev.symbol_name, ev.start_line)
        if key in sym_map:
            ordered_candidates.append(sym_map[key])

    # Prioritize symbols with try/finally or await matching the skill intent
    seen_ids = {(s.file_path, s.symbol_name, s.start_line) for s in ordered_candidates}
    for s in all_symbols:
        if s.symbol_type in ("function", "async_function"):
            key = (s.file_path, s.symbol_name, s.start_line)
            if key not in seen_ids and any(ev.file_path == s.file_path for ev in evidence_symbols):
                ordered_candidates.append(s)
                seen_ids.add(key)

    for candidate in ordered_candidates:
        mut = generate_planted_bug(candidate.code_excerpt, preferred_templates=preferred)
        if mut is not None and mut.is_valid:
            return candidate, mut
    return None


def _pick_symbol_for_question(
    evidence_symbols: list[SkillEvidenceSymbol],
    all_symbols: list[SymbolRecord],
    index: int,
) -> SymbolRecord | None:
    func_matches: list[SymbolRecord] = []
    for ev in evidence_symbols:
        for s in all_symbols:
            if (
                s.file_path == ev.file_path
                and s.symbol_name == ev.symbol_name
                and s.start_line == ev.start_line
                and s.symbol_type in ("function", "async_function", "class")
            ):
                func_matches.append(s)
    if func_matches:
        return func_matches[index % len(func_matches)]
    for ev in evidence_symbols:
        for s in all_symbols:
            if s.file_path == ev.file_path and s.symbol_type in ("function", "async_function", "class"):
                return s
    return None


def _fallback_question_text(skill_name: str, category: str, symbol: SymbolRecord) -> str:
    if category == "code_flow":
        return (
            f"Walk through what happens at runtime in `{symbol.symbol_name}` "
            f"({symbol.file_path}:{symbol.start_line}-{symbol.end_line}) and explain how it supports {skill_name}."
        )
    if category == "design_choice":
        return (
            f"Why is `{symbol.symbol_name}` in `{symbol.file_path}` structured this way, "
            f"and what could go wrong under an unexpected error or edge-case input?"
        )
    return (
        f"Explain the key failure mode to guard against in `{symbol.symbol_name}` "
        f"({symbol.file_path}:{symbol.start_line}-{symbol.end_line})."
    )


def create_session(
    conn: sqlite3.Connection,
    repo_id: str,
    claimed_skills: list[str],
    mode: SessionMode,
    api_key: str | None = None,
    base_url: str | None = None,
    model_override: str | None = None,
    local_model: str | None = None,
    local_source: str | None = None,
    client_llm_relay: bool = False,
    model_name_override: str | None = None,
) -> SessionResponse:
    """Create a session, map skills to AST, and generate up to 3 questions per found/partial skill."""
    repo_row = conn.execute("SELECT * FROM repos WHERE id = ?", (repo_id,)).fetchone()
    if repo_row is None:
        raise KeyError(f"Repository not found: {repo_id}")

    all_symbols = _load_symbol_records(conn, repo_id)
    mapped_skills = map_skills_to_ast(claimed_skills, all_symbols)
    resolved_local = local_model
    resolved_source = local_source
    resolved_base = base_url
    if client_llm_relay:
        # Browser-bridged mode: do not call server-side LLM; use AST-grounded templates cleanly
        llm = LLMClient(mode_override="local_ollama", local_model=model_name_override or resolved_local)
        llm.provider = "mock"
        llm.model_name = (model_name_override or resolved_local or "browser-local-model").strip()
    else:
        if mode == "local_ollama" and not resolved_local and get_settings().llm_provider != "mock":
            scan = scan_all_local_models()
            ready = [m for m in scan.models if m.status == "ready"]
            if ready:
                resolved_local = ready[0].name
                resolved_source = resolved_source or ready[0].source
                resolved_base = resolved_base or ready[0].base_url
            else:
                resolved_local = get_settings().ollama_model
        llm = LLMClient(
            mode_override=mode,
            api_key=api_key,
            base_url=resolved_base,
            model=model_override,
            local_model=resolved_local,
            local_source=resolved_source,
        )
    settings = get_settings()

    session_id = uuid.uuid4().hex[:12]
    started_at = _now_iso()

    conn.execute(
        """
        INSERT INTO sessions (id, repo_id, claimed_skills_json, mode, model_name, status, started_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            repo_id,
            json.dumps([s.skill_name for s in mapped_skills]),
            mode,
            llm.model_name,
            "created",
            started_at,
        ),
    )

    order_idx = 0
    for skill in mapped_skills:
        understanding = "NOT ASSESSED" if skill.repo_evidence == "NOT FOUND" else "NOT ASSESSED"
        conn.execute(
            """
            INSERT INTO session_skills
            (session_id, skill_name, repo_evidence, evidence_symbols_json, understanding, summary, next_step)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                skill.skill_name,
                skill.repo_evidence,
                json.dumps([e.model_dump() for e in skill.evidence_symbols]),
                understanding,
                "",
                "",
            ),
        )

        if skill.repo_evidence == "NOT FOUND":
            continue

        # Q1: code_flow
        sym_q1 = _pick_symbol_for_question(skill.evidence_symbols, all_symbols, 0)
        if sym_q1 is not None:
            fb_q1 = _fallback_question_text(skill.skill_name, "code_flow", sym_q1)
            q1_data = llm.generate_json(
                build_question_prompt(
                    skill.skill_name,
                    "code_flow",
                    sym_q1.file_path,
                    sym_q1.start_line,
                    sym_q1.end_line,
                    sym_q1.code_excerpt,
                ),
                {"question": fb_q1},
            )
            conn.execute(
                """
                INSERT INTO questions
                (id, session_id, skill_name, order_index, category, prompt_text, file_path,
                 start_line, end_line, original_code, displayed_code, planted_bug_meta_json, time_limit_sec, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex[:12],
                    session_id,
                    skill.skill_name,
                    order_idx,
                    "code_flow",
                    str(q1_data.get("question") or fb_q1),
                    sym_q1.file_path,
                    sym_q1.start_line,
                    sym_q1.end_line,
                    sym_q1.code_excerpt,
                    sym_q1.code_excerpt,
                    None,
                    settings.default_time_limit_sec,
                    _now_iso(),
                ),
            )
            order_idx += 1

        # Q2: design_choice
        sym_q2 = _pick_symbol_for_question(skill.evidence_symbols, all_symbols, 1)
        if sym_q2 is not None:
            fb_q2 = _fallback_question_text(skill.skill_name, "design_choice", sym_q2)
            q2_data = llm.generate_json(
                build_question_prompt(
                    skill.skill_name,
                    "design_choice",
                    sym_q2.file_path,
                    sym_q2.start_line,
                    sym_q2.end_line,
                    sym_q2.code_excerpt,
                ),
                {"question": fb_q2},
            )
            conn.execute(
                """
                INSERT INTO questions
                (id, session_id, skill_name, order_index, category, prompt_text, file_path,
                 start_line, end_line, original_code, displayed_code, planted_bug_meta_json, time_limit_sec, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex[:12],
                    session_id,
                    skill.skill_name,
                    order_idx,
                    "design_choice",
                    str(q2_data.get("question") or fb_q2),
                    sym_q2.file_path,
                    sym_q2.start_line,
                    sym_q2.end_line,
                    sym_q2.code_excerpt,
                    sym_q2.code_excerpt,
                    None,
                    settings.default_time_limit_sec,
                    _now_iso(),
                ),
            )
            order_idx += 1

        # Q3: planted_bug (deterministic AST mutation, fallback to comprehension if no valid template)
        bug_pair = _find_best_bug_candidate(skill.skill_name, skill.evidence_symbols, all_symbols)
        if bug_pair is not None:
            bug_sym, mutation = bug_pair
            meta = {
                "template_id": mutation.template_id,
                "planted_lines": mutation.planted_lines,
                "defect_description": mutation.defect_description,
                "expected_fix": mutation.expected_fix_hint,
            }
            prompt_text = (
                f"We planted a bug in `{bug_sym.symbol_name}` (`{bug_sym.file_path}`). "
                "Click the buggy line(s) in the code viewer and explain what breaks at runtime."
            )
            conn.execute(
                """
                INSERT INTO questions
                (id, session_id, skill_name, order_index, category, prompt_text, file_path,
                 start_line, end_line, original_code, displayed_code, planted_bug_meta_json, time_limit_sec, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex[:12],
                    session_id,
                    skill.skill_name,
                    order_idx,
                    "planted_bug",
                    prompt_text,
                    bug_sym.file_path,
                    bug_sym.start_line,
                    bug_sym.end_line,
                    mutation.original_code,
                    mutation.mutant_code,
                    json.dumps(meta),
                    settings.default_time_limit_sec,
                    _now_iso(),
                ),
            )
            order_idx += 1
        elif sym_q1 is not None:
            fb_q3 = _fallback_question_text(skill.skill_name, "comprehension", sym_q1)
            conn.execute(
                """
                INSERT INTO questions
                (id, session_id, skill_name, order_index, category, prompt_text, file_path,
                 start_line, end_line, original_code, displayed_code, planted_bug_meta_json, time_limit_sec, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex[:12],
                    session_id,
                    skill.skill_name,
                    order_idx,
                    "design_choice",
                    fb_q3,
                    sym_q1.file_path,
                    sym_q1.start_line,
                    sym_q1.end_line,
                    sym_q1.code_excerpt,
                    sym_q1.code_excerpt,
                    None,
                    settings.default_time_limit_sec,
                    _now_iso(),
                ),
            )
            order_idx += 1

    # If all claimed skills were NOT FOUND, complete immediately
    if order_idx == 0:
        conn.execute(
            "UPDATE sessions SET status = 'completed', completed_at = ? WHERE id = ?",
            (_now_iso(), session_id),
        )
    conn.commit()
    return get_session(conn, session_id)


def get_session(conn: sqlite3.Connection, session_id: str) -> SessionResponse:
    """Fetch full session state and mapped skills."""
    row = conn.execute(
        """
        SELECT s.*, r.name AS repo_name
        FROM sessions s
        JOIN repos r ON r.id = s.repo_id
        WHERE s.id = ?
        """,
        (session_id,),
    ).fetchone()
    if row is None:
        raise KeyError(f"Session not found: {session_id}")

    skill_rows = conn.execute(
        "SELECT * FROM session_skills WHERE session_id = ? ORDER BY id ASC",
        (session_id,),
    ).fetchall()
    total_q = conn.execute(
        "SELECT COUNT(*) FROM questions WHERE session_id = ?", (session_id,)
    ).fetchone()[0]
    answered_q = conn.execute(
        """
        SELECT COUNT(*) FROM answers a
        JOIN questions q ON q.id = a.question_id
        WHERE q.session_id = ?
        """,
        (session_id,),
    ).fetchone()[0]

    skills = [
        SkillMappingResult(
            skill_name=sr["skill_name"],
            repo_evidence=sr["repo_evidence"],
            understanding=sr["understanding"],
            evidence_symbols=[
                SkillEvidenceSymbol(**e)
                for e in json.loads(sr["evidence_symbols_json"] or "[]")
            ],
            summary=sr["summary"],
            next_step=sr["next_step"],
        )
        for sr in skill_rows
    ]

    return SessionResponse(
        id=row["id"],
        repo_id=row["repo_id"],
        repo_name=row["repo_name"],
        claimed_skills=json.loads(row["claimed_skills_json"]),
        mode=row["mode"],
        model_name=row["model_name"],
        status=row["status"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        total_questions=int(total_q),
        answered_questions=int(answered_q),
        skills=skills,
    )


def _row_to_public_question(row: sqlite3.Row, total_questions: int) -> QuestionPublic:
    return QuestionPublic(
        id=row["id"],
        session_id=row["session_id"],
        skill_name=row["skill_name"],
        order_index=row["order_index"],
        total_questions=total_questions,
        category=row["category"],
        prompt_text=row["prompt_text"],
        file_path=row["file_path"],
        start_line=row["start_line"],
        end_line=row["end_line"],
        displayed_code=row["displayed_code"],
        time_limit_sec=row["time_limit_sec"],
        is_bug_task=row["category"] == "planted_bug",
        has_followup_parent=row["category"] == "adaptive_followup",
    )


def get_next_question(
    conn: sqlite3.Connection, session_id: str
) -> QuestionPublic | None:
    """Return the next unanswered question without leaking planted_bug_meta."""
    total_q = int(
        conn.execute(
            "SELECT COUNT(*) FROM questions WHERE session_id = ?", (session_id,)
        ).fetchone()[0]
    )
    row = conn.execute(
        """
        SELECT q.* FROM questions q
        LEFT JOIN answers a ON a.question_id = q.id
        WHERE q.session_id = ? AND a.id IS NULL
        ORDER BY q.order_index ASC
        LIMIT 1
        """,
        (session_id,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_public_question(row, total_q)


def prepare_answer_prompt(
    conn: sqlite3.Connection,
    session_id: str,
    question_id: str,
    answer_text: str,
) -> tuple[list[dict[str, str]], dict]:
    """Return the exact injection-fenced grading prompt for browser-bridged local inference."""
    q_row = conn.execute(
        "SELECT * FROM questions WHERE id = ? AND session_id = ?",
        (question_id, session_id),
    ).fetchone()
    if q_row is None:
        raise KeyError(f"Question not found in session: {question_id}")

    bug_meta = (
        json.loads(q_row["planted_bug_meta_json"])
        if q_row["planted_bug_meta_json"]
        else None
    )
    defect_desc = str(bug_meta.get("defect_description", "")) if bug_meta else None
    category = q_row["category"]
    messages = build_grade_prompt(
        category=category,
        skill_name=q_row["skill_name"],
        question_text=q_row["prompt_text"],
        file_path=q_row["file_path"],
        start_line=q_row["start_line"],
        end_line=q_row["end_line"],
        displayed_code=q_row["displayed_code"],
        student_answer=answer_text,
        defect_description=defect_desc,
    )
    fallback = mock_grade_answer(
        category=category,
        answer_text=answer_text,
        file_path=q_row["file_path"],
        start_line=q_row["start_line"],
        end_line=q_row["end_line"],
        defect_description=defect_desc,
    )
    return messages, fallback


def submit_answer(
    conn: sqlite3.Connection,
    session_id: str,
    question_id: str,
    answer_text: str,
    selected_lines: list[int],
    elapsed_sec: float,
    api_key: str | None = None,
    base_url: str | None = None,
    model_override: str | None = None,
    local_model: str | None = None,
    local_source: str | None = None,
    raw_model_response: str | None = None,
) -> AnswerEvaluationResponse:
    """Evaluate a candidate answer with deterministic bug check + AST citation validation."""
    s_row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if s_row is None:
        raise KeyError(f"Session not found: {session_id}")

    q_row = conn.execute(
        "SELECT * FROM questions WHERE id = ? AND session_id = ?",
        (question_id, session_id),
    ).fetchone()
    if q_row is None:
        raise KeyError(f"Question not found in session: {question_id}")

    existing = conn.execute(
        "SELECT id FROM answers WHERE question_id = ?", (question_id,)
    ).fetchone()
    if existing is not None:
        raise ValueError("Question has already been answered.")

    if s_row["status"] == "created":
        conn.execute(
            "UPDATE sessions SET status = 'in_progress' WHERE id = ?", (session_id,)
        )

    bug_meta = (
        json.loads(q_row["planted_bug_meta_json"])
        if q_row["planted_bug_meta_json"]
        else None
    )
    category = q_row["category"]
    location_score: int | None = None
    defect_desc: str | None = None
    planted_lines: list[int] | None = None

    if category == "planted_bug" and bug_meta:
        planted_lines = [int(ln) for ln in bug_meta.get("planted_lines", [])]
        defect_desc = str(bug_meta.get("defect_description", ""))
        selected_set = {int(ln) for ln in selected_lines}
        location_score = 1 if (selected_set & set(planted_lines)) else 0

    # Grade explanation via browser-relayed raw completion OR server-side LLM adapter
    fallback = mock_grade_answer(
        category=category,
        answer_text=answer_text,
        file_path=q_row["file_path"],
        start_line=q_row["start_line"],
        end_line=q_row["end_line"],
        defect_description=defect_desc,
    )
    if raw_model_response is not None:
        parsed_relay = _extract_json_object(raw_model_response)
        raw_eval = parsed_relay if parsed_relay is not None else fallback
        llm = None
    else:
        llm = LLMClient(
            mode_override=s_row["mode"],
            api_key=api_key,
            base_url=base_url,
            model=model_override or s_row["model_name"],
            local_model=local_model or s_row["model_name"],
            local_source=local_source,
        )
        raw_eval = llm.generate_json(
            build_grade_prompt(
                category=category,
                skill_name=q_row["skill_name"],
                question_text=q_row["prompt_text"],
                file_path=q_row["file_path"],
                start_line=q_row["start_line"],
                end_line=q_row["end_line"],
                displayed_code=q_row["displayed_code"],
                student_answer=answer_text,
                defect_description=defect_desc,
            ),
            fallback,
        )

    try:
        raw_exp = int(raw_eval.get("explanation_score", fallback["explanation_score"]))
    except (TypeError, ValueError):
        raw_exp = int(fallback["explanation_score"])

    if category == "planted_bug":
        explanation_score = max(0, min(1, raw_exp))
        total_score = (location_score or 0) + explanation_score
    else:
        explanation_score = max(0, min(2, raw_exp))
        total_score = explanation_score

    verdict_raw = str(raw_eval.get("verdict_label", fallback["verdict_label"])).upper()
    verdict_label: VerdictLabel = (
        verdict_raw if verdict_raw in ALLOWED_VERDICTS else "PARTIALLY_SUPPORTED"  # type: ignore[assignment]
    )
    # Fail closed if the model emits a contradictory score/verdict pair
    if explanation_score == 0 and verdict_label in ("SUPPORTED", "PARTIALLY_SUPPORTED"):
        verdict_label = (
            "CONTRADICTED" if verdict_raw == "PARTIALLY_SUPPORTED" else "UNSUPPORTED_BY_CODE"
        )
    feedback_text = str(raw_eval.get("feedback_text") or fallback["feedback_text"]).strip()

    # Programmatic AST citation validation
    file_rows = conn.execute(
        "SELECT path, line_count FROM files WHERE repo_id = ?", (s_row["repo_id"],)
    ).fetchall()
    file_line_counts = {r["path"]: int(r["line_count"]) for r in file_rows}
    sym_rows = conn.execute(
        "SELECT file_path, start_line, end_line FROM symbols WHERE repo_id = ?",
        (s_row["repo_id"],),
    ).fetchall()
    symbol_spans = [(r["file_path"], int(r["start_line"]), int(r["end_line"])) for r in sym_rows]

    raw_cits = raw_eval.get("citations")
    if not isinstance(raw_cits, list):
        raw_cits = fallback["citations"]
    valid_cits, invalid_cits = validate_citations(raw_cits, file_line_counts, symbol_spans)

    answer_id = uuid.uuid4().hex[:12]
    conn.execute(
        """
        INSERT INTO answers
        (id, question_id, answer_text, selected_lines_json, elapsed_sec, location_score,
         explanation_score, total_score, verdict_label, citations_json, invalid_citations_json,
         feedback_text, raw_model_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            answer_id,
            question_id,
            answer_text,
            json.dumps(selected_lines),
            elapsed_sec,
            location_score,
            explanation_score,
            total_score,
            verdict_label,
            json.dumps([c.model_dump() for c in valid_cits]),
            json.dumps([c.model_dump() for c in invalid_cits]),
            feedback_text,
            json.dumps(raw_eval),
            _now_iso(),
        ),
    )

    # Adaptive follow-up: at most 1 per skill when score < 2 and not already a follow-up
    followup_public: QuestionPublic | None = None
    already_has_followup = conn.execute(
        """
        SELECT COUNT(*) FROM questions
        WHERE session_id = ? AND skill_name = ? AND category = 'adaptive_followup'
        """,
        (session_id, q_row["skill_name"]),
    ).fetchone()[0]

    needs_followup = bool(total_score < 2 and category != "adaptive_followup" and already_has_followup == 0)
    if needs_followup:
        # Insert directly after the current question by shifting subsequent order_index
        next_order = int(q_row["order_index"]) + 1
        conn.execute(
            """
            UPDATE questions
            SET order_index = order_index + 1
            WHERE session_id = ? AND order_index >= ?
            """,
            (session_id, next_order),
        )
        fb_followup = (
            f"Follow-up on `{q_row['file_path']}` (lines {q_row['start_line']}-{q_row['end_line']}): "
            f"{defect_desc or 'What specific runtime edge case or exception path did your previous answer leave out?'}"
        )
        fu_data = (
            llm.generate_json(
                build_followup_prompt(
                    skill_name=q_row["skill_name"],
                    file_path=q_row["file_path"],
                    start_line=q_row["start_line"],
                    end_line=q_row["end_line"],
                    code_snippet=q_row["displayed_code"],
                    previous_question=q_row["prompt_text"],
                    previous_answer=answer_text,
                    feedback_text=feedback_text,
                ),
                {"question": fb_followup},
            )
            if llm is not None
            else {"question": fb_followup}
        )
        fu_id = uuid.uuid4().hex[:12]
        conn.execute(
            """
            INSERT INTO questions
            (id, session_id, skill_name, order_index, category, prompt_text, file_path,
             start_line, end_line, original_code, displayed_code, planted_bug_meta_json, time_limit_sec, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fu_id,
                session_id,
                q_row["skill_name"],
                next_order,
                "adaptive_followup",
                str(fu_data.get("question") or fb_followup),
                q_row["file_path"],
                q_row["start_line"],
                q_row["end_line"],
                q_row["original_code"],
                q_row["displayed_code"],
                None,
                get_settings().default_time_limit_sec,
                _now_iso(),
            ),
        )
        total_q = int(
            conn.execute(
                "SELECT COUNT(*) FROM questions WHERE session_id = ?", (session_id,)
            ).fetchone()[0]
        )
        fu_row = conn.execute("SELECT * FROM questions WHERE id = ?", (fu_id,)).fetchone()
        followup_public = _row_to_public_question(fu_row, total_q)

    # Check if session is now completed
    remaining = int(
        conn.execute(
            """
            SELECT COUNT(*) FROM questions q
            LEFT JOIN answers a ON a.question_id = q.id
            WHERE q.session_id = ? AND a.id IS NULL
            """,
            (session_id,),
        ).fetchone()[0]
    )
    session_completed = remaining == 0
    if session_completed:
        conn.execute(
            "UPDATE sessions SET status = 'completed', completed_at = ? WHERE id = ?",
            (_now_iso(), session_id),
        )

    conn.commit()

    return AnswerEvaluationResponse(
        answer_id=answer_id,
        question_id=question_id,
        category=category,
        location_score=location_score,
        explanation_score=explanation_score,
        total_score=total_score,
        verdict_label=verdict_label,
        feedback_text=feedback_text,
        valid_citations=valid_cits,
        invalid_citations=invalid_cits,
        planted_lines_revealed=planted_lines,
        defect_description_revealed=defect_desc,
        followup_question=followup_public,
        session_completed=session_completed,
    )
