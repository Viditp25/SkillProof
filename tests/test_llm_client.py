"""Tests for LLM JSON extraction hardening (<think> tags and code fences)."""

from backend.app.services.llm_client import _extract_json_object, strip_think_tags


def test_strip_qwen3_think_tags_and_parse_json() -> None:
    raw = """<think>
Let me inspect lines 1-6 carefully. The try/finally was removed.
</think>
```json
{"explanation_score": 1, "verdict_label": "SUPPORTED", "feedback_text": "Caught the missing finally."}
```"""
    assert "<think>" not in strip_think_tags(raw)
    parsed = _extract_json_object(raw)
    assert parsed is not None
    assert parsed["explanation_score"] == 1
    assert parsed["verdict_label"] == "SUPPORTED"


def test_extract_json_with_unclosed_think_tag() -> None:
    raw = '<think>reasoning cut off before close...'
    assert strip_think_tags(raw) == ""
    assert _extract_json_object(raw) is None


def test_extract_json_embedded_in_prose() -> None:
    raw = 'Here is the result:\n{"question": "How does get_session close db?"}\nDone.'
    parsed = _extract_json_object(raw)
    assert parsed == {"question": "How does get_session close db?"}
