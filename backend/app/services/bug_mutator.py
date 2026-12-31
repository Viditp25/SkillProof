"""Deterministic AST-templated planted-bug engine.

Hard Rule: Always mutate an in-memory copy of a function's source code.
Never edit files on disk and never execute target repository code.
"""

import ast
import textwrap
from dataclasses import dataclass


@dataclass
class MutationResult:
    """Verified deterministic code mutation with exact 1-indexed planted lines."""

    template_id: str
    original_code: str
    mutant_code: str
    planted_lines: list[int]
    defect_description: str
    expected_fix_hint: str
    is_valid: bool


def _verify_mutant(original_code: str, mutant_code: str) -> bool:
    """Verify the mutant parses cleanly and actually differs from the original."""
    if not mutant_code.strip() or mutant_code.strip() == original_code.strip():
        return False
    try:
        orig_tree = ast.parse(textwrap.dedent(original_code))
        mut_tree = ast.parse(textwrap.dedent(mutant_code))
    except SyntaxError:
        return False
    return ast.dump(orig_tree) != ast.dump(mut_tree)


def _changed_lines(original_code: str, mutant_code: str) -> list[int]:
    """Return 1-indexed line numbers in mutant_code that differ from original_code."""
    orig_lines = original_code.splitlines()
    mut_lines = mutant_code.splitlines()
    changed: list[int] = []
    max_len = max(len(orig_lines), len(mut_lines))
    for idx in range(max_len):
        orig_ln = orig_lines[idx] if idx < len(orig_lines) else None
        mut_ln = mut_lines[idx] if idx < len(mut_lines) else None
        if orig_ln != mut_ln:
            line_no = min(idx + 1, max(1, len(mut_lines)))
            if line_no not in changed:
                changed.append(line_no)
    return changed


def _unwrap_try_finally(original_code: str) -> MutationResult | None:
    """Remove a try/finally wrapper, leaving cleanup unguarded on exceptions."""
    dedented = textwrap.dedent(original_code)
    try:
        tree = ast.parse(dedented)
    except SyntaxError:
        return None

    lines = dedented.splitlines()
    target_try: ast.Try | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and node.finalbody and not node.handlers:
            target_try = node
            break
    if target_try is None:
        return None

    try_line_idx = target_try.lineno - 1
    first_body_line_idx = target_try.body[0].lineno - 1
    last_body_line_idx = (
        getattr(target_try.body[-1], "end_lineno", target_try.body[-1].lineno) - 1
    )
    first_final_line_idx = target_try.finalbody[0].lineno - 1
    last_final_line_idx = (
        getattr(target_try.finalbody[-1], "end_lineno", target_try.finalbody[-1].lineno)
        - 1
    )

    try_indent = len(lines[try_line_idx]) - len(lines[try_line_idx].lstrip())
    body_indent = len(lines[first_body_line_idx]) - len(lines[first_body_line_idx].lstrip())
    final_indent = len(lines[first_final_line_idx]) - len(lines[first_final_line_idx].lstrip())

    dedent_body = max(0, body_indent - try_indent)
    dedent_final = max(0, final_indent - try_indent)

    new_lines: list[str] = []
    planted_lines: list[int] = []
    new_lines.extend(lines[:try_line_idx])

    for i in range(first_body_line_idx, last_body_line_idx + 1):
        line = lines[i]
        new_lines.append(line[dedent_body:] if line.strip() else "")
        planted_lines.append(len(new_lines))

    for i in range(first_final_line_idx, last_final_line_idx + 1):
        line = lines[i]
        new_lines.append(line[dedent_final:] if line.strip() else "")
        planted_lines.append(len(new_lines))

    new_lines.extend(lines[last_final_line_idx + 1 :])
    mutant_code = "\n".join(new_lines)

    if not _verify_mutant(dedented, mutant_code):
        return None

    return MutationResult(
        template_id="unwrap_try_finally",
        original_code=dedented,
        mutant_code=mutant_code,
        planted_lines=planted_lines,
        defect_description=(
            "The try/finally wrapper was removed, so if an exception occurs while the "
            "caller uses the resource/yielded session, the cleanup line is skipped and "
            "the resource leaks."
        ),
        expected_fix_hint=(
            "Wrap the yield/work section in `try:` and place the cleanup call inside `finally:`."
        ),
        is_valid=True,
    )


def _drop_await(original_code: str) -> MutationResult | None:
    """Strip `await` from a coroutine call inside an async function."""
    dedented = textwrap.dedent(original_code)
    try:
        tree = ast.parse(dedented)
    except SyntaxError:
        return None

    await_node: ast.Await | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Await):
            await_node = node
            break
    if await_node is None:
        return None

    lines = dedented.splitlines()
    idx = await_node.lineno - 1
    line = lines[idx]
    target = "await "
    if target not in line:
        return None
    new_lines = list(lines)
    new_lines[idx] = line.replace(target, "", 1)
    mutant_code = "\n".join(new_lines)

    if not _verify_mutant(dedented, mutant_code):
        return None

    return MutationResult(
        template_id="drop_await",
        original_code=dedented,
        mutant_code=mutant_code,
        planted_lines=[idx + 1],
        defect_description=(
            f"The `await` keyword was removed on line {idx + 1}, leaving an unawaited "
            "coroutine object instead of executing the async call and retrieving its result."
        ),
        expected_fix_hint="Restore `await` before the coroutine call.",
        is_valid=True,
    )


def _remove_error_return(original_code: str) -> MutationResult | None:
    """Replace a `raise` or error `return` inside an `except` block with `pass`."""
    dedented = textwrap.dedent(original_code)
    try:
        tree = ast.parse(dedented)
    except SyntaxError:
        return None

    target_stmt: ast.stmt | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            for child in ast.walk(node):
                if isinstance(child, (ast.Raise, ast.Return)):
                    target_stmt = child
                    break
        if target_stmt is not None:
            break
    if target_stmt is None:
        return None

    lines = dedented.splitlines()
    start_idx = target_stmt.lineno - 1
    end_idx = getattr(target_stmt, "end_lineno", target_stmt.lineno) - 1
    indent = lines[start_idx][: len(lines[start_idx]) - len(lines[start_idx].lstrip())]

    new_lines = lines[:start_idx] + [f"{indent}pass"] + lines[end_idx + 1 :]
    mutant_code = "\n".join(new_lines)

    if not _verify_mutant(dedented, mutant_code):
        return None

    return MutationResult(
        template_id="remove_error_return",
        original_code=dedented,
        mutant_code=mutant_code,
        planted_lines=[start_idx + 1],
        defect_description=(
            f"The error handling statement inside the `except` block was replaced with `pass` "
            f"at line {start_idx + 1}, silently swallowing the failure."
        ),
        expected_fix_hint="Re-raise or return an explicit error response inside the `except` block.",
        is_valid=True,
    )


def _invert_boundary(original_code: str) -> MutationResult | None:
    """Flip one comparison operator (< <-> <=, > <-> >=, == <-> !=) in a guard `if`."""
    dedented = textwrap.dedent(original_code)
    try:
        tree = ast.parse(dedented)
    except SyntaxError:
        return None

    op_map = {
        "<=": "<",
        ">=": ">",
        "<": "<=",
        ">": ">=",
        "==": "!=",
        "!=": "==",
    }
    lines = dedented.splitlines()

    for node in ast.walk(tree):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            idx = node.test.lineno - 1
            line = lines[idx]
            for orig_op, replacement in op_map.items():
                token = f" {orig_op} "
                if token in line:
                    new_lines = list(lines)
                    new_lines[idx] = line.replace(token, f" {replacement} ", 1)
                    mutant_code = "\n".join(new_lines)
                    if _verify_mutant(dedented, mutant_code):
                        return MutationResult(
                            template_id="invert_boundary",
                            original_code=dedented,
                            mutant_code=mutant_code,
                            planted_lines=[idx + 1],
                            defect_description=(
                                f"The guard comparison operator on line {idx + 1} was inverted "
                                f"from `{orig_op}` to `{replacement}`, breaking the boundary condition."
                            ),
                            expected_fix_hint=f"Change `{replacement}` back to `{orig_op}`.",
                            is_valid=True,
                        )
    return None


def _drop_context_manager(original_code: str) -> MutationResult | None:
    """Unwrap a synchronous `with resource() as name:` block so it is not auto-closed."""
    dedented = textwrap.dedent(original_code)
    try:
        tree = ast.parse(dedented)
    except SyntaxError:
        return None

    target_with: ast.With | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.With) and len(node.items) == 1 and node.items[0].optional_vars:
            target_with = node
            break
    if target_with is None:
        return None

    lines = dedented.splitlines()
    with_idx = target_with.lineno - 1
    first_body_idx = target_with.body[0].lineno - 1
    last_body_idx = (
        getattr(target_with.body[-1], "end_lineno", target_with.body[-1].lineno) - 1
    )

    with_indent = len(lines[with_idx]) - len(lines[with_idx].lstrip())
    body_indent = len(lines[first_body_idx]) - len(lines[first_body_idx].lstrip())
    dedent_body = max(0, body_indent - with_indent)
    indent_str = " " * with_indent

    item = target_with.items[0]
    ctx_expr = ast.unparse(item.context_expr)
    var_name = ast.unparse(item.optional_vars)
    assigned_line = f"{indent_str}{var_name} = {ctx_expr}"

    new_lines: list[str] = lines[:with_idx]
    new_lines.append(assigned_line)
    planted_lines = [len(new_lines)]
    for i in range(first_body_idx, last_body_idx + 1):
        line = lines[i]
        new_lines.append(line[dedent_body:] if line.strip() else "")
    new_lines.extend(lines[last_body_idx + 1 :])

    mutant_code = "\n".join(new_lines)
    if not _verify_mutant(dedented, mutant_code):
        return None

    return MutationResult(
        template_id="drop_context_manager",
        original_code=dedented,
        mutant_code=mutant_code,
        planted_lines=planted_lines,
        defect_description=(
            f"The `with` context manager on line {planted_lines[0]} was removed, so "
            f"`{var_name}` is no longer automatically closed/flushed on exit or exception."
        ),
        expected_fix_hint="Restore the `with ... as ...:` context manager block.",
        is_valid=True,
    )


MUTATION_TEMPLATES = (
    _unwrap_try_finally,
    _drop_await,
    _remove_error_return,
    _invert_boundary,
    _drop_context_manager,
)


def generate_planted_bug(
    original_code: str,
    preferred_templates: tuple[str, ...] | None = None,
) -> MutationResult | None:
    """Apply the first valid deterministic mutation template to a code snippet copy."""
    if preferred_templates:
        ordered = []
        by_name = {
            "unwrap_try_finally": _unwrap_try_finally,
            "drop_await": _drop_await,
            "remove_error_return": _remove_error_return,
            "invert_boundary": _invert_boundary,
            "drop_context_manager": _drop_context_manager,
        }
        for name in preferred_templates:
            if name in by_name:
                ordered.append(by_name[name])
        for fn in MUTATION_TEMPLATES:
            if fn not in ordered:
                ordered.append(fn)
    else:
        ordered = list(MUTATION_TEMPLATES)

    for template_fn in ordered:
        result = template_fn(original_code)
        if result is not None and result.is_valid:
            if not result.planted_lines:
                result.planted_lines = _changed_lines(
                    result.original_code, result.mutant_code
                )
            return result
    return None
