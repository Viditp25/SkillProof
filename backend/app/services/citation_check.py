"""Programmatic AST line-span citation validator.

Every citation emitted by the LLM is checked against real file line bounds
before reaching the user. Hallucinated or out-of-range citations are
separated into `invalid_citations` and never shown as verified evidence.
"""

from backend.app.schemas import Citation


def validate_citations(
    raw_citations: list[dict[str, object]],
    file_line_counts: dict[str, int],
    symbol_spans: list[tuple[str, int, int]] | None = None,
) -> tuple[list[Citation], list[Citation]]:
    """Split raw citation dicts into (valid_citations, invalid_citations)."""
    valid: list[Citation] = []
    invalid: list[Citation] = []

    for item in raw_citations:
        if not isinstance(item, dict):
            continue
        file_path = str(item.get("file_path", "")).strip().replace("\\", "/")
        reason = str(item.get("reason", "")).strip()
        try:
            start_line = int(item.get("start_line", 0))
            end_line = int(item.get("end_line", start_line))
        except (TypeError, ValueError):
            invalid.append(
                Citation(
                    file_path=file_path or "unknown",
                    start_line=1,
                    end_line=1,
                    reason=f"Invalid line numbers ({reason})".strip(),
                )
            )
            continue

        if not file_path or file_path not in file_line_counts:
            invalid.append(
                Citation(
                    file_path=file_path or "unknown",
                    start_line=max(1, start_line),
                    end_line=max(1, end_line),
                    reason="File not present in indexed repository",
                )
            )
            continue

        max_lines = file_line_counts[file_path]
        if start_line < 1 or end_line < start_line or end_line > max_lines:
            invalid.append(
                Citation(
                    file_path=file_path,
                    start_line=max(1, start_line),
                    end_line=max(1, end_line),
                    reason=f"Line range out of bounds (file has {max_lines} lines)",
                )
            )
            continue

        if symbol_spans is not None:
            overlaps = any(
                s_path == file_path and not (end_line < s_start or start_line > s_end)
                for s_path, s_start, s_end in symbol_spans
            )
            if not overlaps and symbol_spans:
                invalid.append(
                    Citation(
                        file_path=file_path,
                        start_line=start_line,
                        end_line=end_line,
                        reason="Range does not overlap any indexed AST symbol span",
                    )
                )
                continue

        valid.append(
            Citation(
                file_path=file_path,
                start_line=start_line,
                end_line=end_line,
                reason=reason,
            )
        )

    return valid, invalid
