"""Tests for programmatic AST citation span validation."""

from backend.app.services.citation_check import validate_citations


def test_valid_and_invalid_citations_separated() -> None:
    raw = [
        {"file_path": "db.py", "start_line": 21, "end_line": 27, "reason": "get_session"},
        {"file_path": "db.py", "start_line": 21, "end_line": 999, "reason": "hallucinated line"},
        {"file_path": "missing.py", "start_line": 1, "end_line": 5, "reason": "fake file"},
        {"file_path": "db.py", "start_line": 10, "end_line": 12, "reason": "outside symbol span"},
    ]
    valid, invalid = validate_citations(
        raw_citations=raw,
        file_line_counts={"db.py": 30},
        symbol_spans=[("db.py", 21, 27)],
    )
    assert len(valid) == 1
    assert valid[0].file_path == "db.py"
    assert valid[0].start_line == 21
    assert len(invalid) == 3
