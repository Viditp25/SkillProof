"""Static Python AST parser and exact line-span indexer.

Hard Rule: Uses Python stdlib `ast` only. Zero target code execution.
Designed behind a `BaseCodeParser` protocol so `tree-sitter` parsers
for JS/TS/Java/Go can be added later without modifying callers.
"""

import ast
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class IndexedSymbol:
    """Extracted AST symbol with exact 1-indexed source line bounds."""

    file_path: str
    symbol_name: str
    symbol_type: str  # function | async_function | class | import | decorator
    start_line: int
    end_line: int
    decorators: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    code_excerpt: str = ""
    docstring: str = ""
    args: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    has_try_finally: bool = False
    has_await: bool = False
    has_yield: bool = False


@dataclass
class FileIndexResult:
    """Parsed AST symbols and any non-fatal syntax error for one file."""

    file_path: str
    symbols: list[IndexedSymbol] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    error: str | None = None


class BaseCodeParser(Protocol):
    """Language-agnostic parser interface for future tree-sitter adapters."""

    language: str

    def index_file(self, file_path: str, source: str) -> FileIndexResult: ...


def _slice_lines(lines: list[str], start_line: int, end_line: int) -> str:
    start_idx = max(0, start_line - 1)
    end_idx = min(len(lines), end_line)
    return "\n".join(lines[start_idx:end_idx])


def _decorator_text(node: ast.expr) -> str:
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return _dotted_attr(node.func)
    return ""


def _dotted_attr(node: ast.AST) -> str:
    parts: list[str] = []
    cur: ast.AST | None = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    parts.reverse()
    return ".".join(parts)


class PythonASTParser:
    """Static Python parser backed solely by stdlib `ast`."""

    language = "python"

    def index_file(self, file_path: str, source: str) -> FileIndexResult:
        result = FileIndexResult(file_path=file_path)
        try:
            tree = ast.parse(source, filename=file_path)
        except SyntaxError as exc:
            result.error = f"SyntaxError in {file_path}:{exc.lineno}: {exc.msg}"
            return result

        lines = source.splitlines()
        file_imports: list[str] = []

        # Pass 1: collect module-level imports
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imp_name = alias.name
                    file_imports.append(imp_name)
                    start_ln = node.lineno
                    end_ln = getattr(node, "end_lineno", start_ln) or start_ln
                    result.symbols.append(
                        IndexedSymbol(
                            file_path=file_path,
                            symbol_name=imp_name,
                            symbol_type="import",
                            start_line=start_ln,
                            end_line=end_ln,
                            imports=[imp_name],
                            code_excerpt=_slice_lines(lines, start_ln, end_ln),
                        )
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = [alias.name for alias in node.names]
                full = f"{module}: {', '.join(names)}" if module else ", ".join(names)
                if module:
                    file_imports.append(module)
                file_imports.extend(
                    f"{module}.{n}" if module else n for n in names
                )
                start_ln = node.lineno
                end_ln = getattr(node, "end_lineno", start_ln) or start_ln
                result.symbols.append(
                    IndexedSymbol(
                        file_path=file_path,
                        symbol_name=full,
                        symbol_type="import",
                        start_line=start_ln,
                        end_line=end_ln,
                        imports=[full],
                        code_excerpt=_slice_lines(lines, start_ln, end_ln),
                    )
                )

        result.imports = sorted(set(file_imports))

        # Pass 2: collect functions, async functions, classes, and methods
        def visit_function(
            node: ast.FunctionDef | ast.AsyncFunctionDef, prefix: str = ""
        ) -> None:
            qual_name = f"{prefix}{node.name}"
            decorators = [d for d in (_decorator_text(dec) for dec in node.decorator_list) if d]
            start_ln = node.lineno
            if node.decorator_list:
                start_ln = min(d.lineno for d in node.decorator_list)
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno

            has_try_finally = False
            has_await = False
            has_yield = False
            calls: list[str] = []

            for child in ast.walk(node):
                if isinstance(child, ast.Try) and child.finalbody:
                    has_try_finally = True
                if isinstance(child, ast.Await):
                    has_await = True
                if isinstance(child, (ast.Yield, ast.YieldFrom)):
                    has_yield = True
                if isinstance(child, ast.Call):
                    cname = _call_name(child)
                    if cname:
                        calls.append(cname)

            arg_names = [a.arg for a in node.args.args]
            docstring = ast.get_docstring(node) or ""
            sym_type = "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"

            result.symbols.append(
                IndexedSymbol(
                    file_path=file_path,
                    symbol_name=qual_name,
                    symbol_type=sym_type,
                    start_line=start_ln,
                    end_line=end_ln,
                    decorators=decorators,
                    imports=result.imports,
                    code_excerpt=_slice_lines(lines, start_ln, end_ln),
                    docstring=docstring,
                    args=arg_names,
                    calls=sorted(set(calls)),
                    has_try_finally=has_try_finally,
                    has_await=has_await,
                    has_yield=has_yield,
                )
            )

            for dec in decorators:
                result.symbols.append(
                    IndexedSymbol(
                        file_path=file_path,
                        symbol_name=f"@{dec}",
                        symbol_type="decorator",
                        start_line=start_ln,
                        end_line=node.lineno,
                        decorators=[dec],
                        imports=result.imports,
                        code_excerpt=_slice_lines(lines, start_ln, node.lineno),
                    )
                )

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit_function(node)
            elif isinstance(node, ast.ClassDef):
                decorators = [d for d in (_decorator_text(dec) for dec in node.decorator_list) if d]
                start_ln = node.lineno
                if node.decorator_list:
                    start_ln = min(d.lineno for d in node.decorator_list)
                end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
                result.symbols.append(
                    IndexedSymbol(
                        file_path=file_path,
                        symbol_name=node.name,
                        symbol_type="class",
                        start_line=start_ln,
                        end_line=end_ln,
                        decorators=decorators,
                        imports=result.imports,
                        code_excerpt=_slice_lines(lines, start_ln, end_ln),
                        docstring=ast.get_docstring(node) or "",
                    )
                )
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        visit_function(item, prefix=f"{node.name}.")

        return result


_PYTHON_PARSER = PythonASTParser()


def get_parser_for_file(file_path: str) -> BaseCodeParser:
    """Return the appropriate static parser for a file extension."""
    if file_path.endswith(".py"):
        return _PYTHON_PARSER
    raise ValueError(
        f"Unsupported file extension for '{file_path}'. Python-only MVP supports .py files."
    )


def index_repository_files(
    files: list[tuple[str, str]],
) -> tuple[list[IndexedSymbol], list[str]]:
    """Index a list of (file_path, source_code) pairs using static AST analysis."""
    all_symbols: list[IndexedSymbol] = []
    errors: list[str] = []
    for file_path, source in files:
        parser = get_parser_for_file(file_path)
        res = parser.index_file(file_path, source)
        all_symbols.extend(res.symbols)
        if res.error:
            errors.append(res.error)
    return all_symbols, errors
