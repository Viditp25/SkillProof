"""Tests for two-axis report aggregation rules."""

from backend.app.services.report_builder import compute_understanding


def test_two_axis_rules() -> None:
    assert compute_understanding("FOUND", [2, 2, 2]) == "DEMONSTRATED"
    assert compute_understanding("FOUND", [2, 1, 0]) == "NEEDS VERIFICATION"
    assert compute_understanding("PARTIAL", [2, 1, 1]) == "PARTIAL"
    assert compute_understanding("NOT FOUND", [2, 2, 2]) == "NOT ASSESSED"
    assert compute_understanding("FOUND", []) == "NOT ASSESSED"
