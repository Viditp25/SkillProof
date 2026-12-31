"""Tests for static Python AST indexing and exact line spans."""

from backend.app.services.ast_indexer import PythonASTParser, index_repository_files


def test_indexes_functions_try_finally_and_async() -> None:
    source = """from sqlalchemy.orm import Session

def get_session():
    db = Session()
    try:
        yield db
    finally:
        db.close()

async def fetch_data(client):
    return await client.get("/status")
"""
    parser = PythonASTParser()
    result = parser.index_file("db.py", source)
    assert result.error is None

    by_name = {s.symbol_name: s for s in result.symbols if s.symbol_type in ("function", "async_function")}
    assert "get_session" in by_name
    assert by_name["get_session"].has_try_finally is True
    assert by_name["get_session"].has_yield is True
    assert by_name["get_session"].start_line == 3
    assert by_name["get_session"].end_line == 8

    assert "fetch_data" in by_name
    assert by_name["fetch_data"].symbol_type == "async_function"
    assert by_name["fetch_data"].has_await is True


def test_handles_syntax_error_gracefully() -> None:
    symbols, errors = index_repository_files([("broken.py", "def bad(:\n    pass")])
    assert symbols == []
    assert len(errors) == 1
    assert "SyntaxError" in errors[0]
