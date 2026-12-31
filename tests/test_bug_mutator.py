"""Tests for every deterministic AST-templated planted-bug mutation."""

import ast

from backend.app.services.bug_mutator import generate_planted_bug


def test_unwrap_try_finally_get_session() -> None:
    code = """def get_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
"""
    mut = generate_planted_bug(code, preferred_templates=("unwrap_try_finally",))
    assert mut is not None
    assert mut.is_valid is True
    assert mut.template_id == "unwrap_try_finally"
    assert "try:" not in mut.mutant_code
    assert "finally:" not in mut.mutant_code
    assert "db.close()" in mut.mutant_code
    assert mut.planted_lines
    ast.parse(mut.mutant_code)


def test_drop_await() -> None:
    code = """async def check(url):
    data = await fetch_remote_status(url)
    return data
"""
    mut = generate_planted_bug(code, preferred_templates=("drop_await",))
    assert mut is not None
    assert mut.template_id == "drop_await"
    assert "await " not in mut.mutant_code
    assert mut.planted_lines == [2]
    ast.parse(mut.mutant_code)


def test_remove_error_return() -> None:
    code = """def call_api():
    try:
        return 1
    except RuntimeError:
        raise ValueError("boom")
"""
    mut = generate_planted_bug(code, preferred_templates=("remove_error_return",))
    assert mut is not None
    assert mut.template_id == "remove_error_return"
    assert "pass" in mut.mutant_code
    assert mut.planted_lines == [5]
    ast.parse(mut.mutant_code)


def test_invert_boundary() -> None:
    code = """def validate(limit):
    if limit <= 0:
        raise ValueError("bad")
    return limit
"""
    mut = generate_planted_bug(code, preferred_templates=("invert_boundary",))
    assert mut is not None
    assert mut.template_id == "invert_boundary"
    assert "if limit < 0:" in mut.mutant_code
    assert mut.planted_lines == [2]
    ast.parse(mut.mutant_code)


def test_drop_context_manager() -> None:
    code = """def write_log(path, line):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line)
"""
    mut = generate_planted_bug(code, preferred_templates=("drop_context_manager",))
    assert mut is not None
    assert mut.template_id == "drop_context_manager"
    assert "with open(" not in mut.mutant_code
    assert "handle = open(" in mut.mutant_code
    assert mut.planted_lines == [2]
    ast.parse(mut.mutant_code)
