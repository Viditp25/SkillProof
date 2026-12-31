"""Transparent rule-based mapper from claimed skills to real AST symbols."""

import re
from dataclasses import dataclass, field

from backend.app.schemas import RepoEvidence, SkillEvidenceSymbol, SkillMappingResult


@dataclass(frozen=True)
class SkillRule:
    """Declarative AST evidence rule for a skill category."""

    key: str
    aliases: tuple[str, ...]
    import_terms: tuple[str, ...]
    decorator_terms: tuple[str, ...]
    code_terms: tuple[str, ...]
    symbol_terms: tuple[str, ...] = ()
    require_try_finally: bool = False
    require_await: bool = False


SKILL_RULES: tuple[SkillRule, ...] = (
    SkillRule(
        key="fastapi routing",
        aliases=("fastapi", "fastapi routing", "rest api", "api routing", "endpoints"),
        import_terms=("fastapi", "apiruter", "apirouter", "depends"),
        decorator_terms=("app.get", "app.post", "app.put", "app.delete", "router.get", "router.post"),
        code_terms=("depends(", "httpexception", "fastapi(", "apiruter", "apirouter"),
    ),
    SkillRule(
        key="sqlalchemy sessions",
        aliases=("sqlalchemy", "sqlalchemy sessions", "orm", "database sessions", "db session", "sql"),
        import_terms=("sqlalchemy", "sessionmaker", "declarativebase", "session"),
        decorator_terms=(),
        code_terms=("sessionlocal", "db.close", "db.query", "db.commit", "yield db", "session"),
        symbol_terms=("get_session", "get_db", "init_db"),
        require_try_finally=True,
    ),
    SkillRule(
        key="async concurrency",
        aliases=("async", "asyncio", "async concurrency", "async/await", "concurrency", "background tasks"),
        import_terms=("asyncio", "httpx", "aiohttp", "anyio"),
        decorator_terms=(),
        code_terms=("async def", "await ", "background_tasks", "gather(", "async with"),
        require_await=True,
    ),
    SkillRule(
        key="redis caching",
        aliases=("redis", "redis caching", "cache", "caching"),
        import_terms=("redis", "aioredis", "cachetools"),
        decorator_terms=("cache", "lru_cache"),
        code_terms=("redis", "hget", "hset", "setex", "get_cache", "cache"),
    ),
    SkillRule(
        key="pydantic validation",
        aliases=("pydantic", "pydantic validation", "schema validation", "data validation"),
        import_terms=("pydantic", "basemodel", "field"),
        decorator_terms=("field_validator", "model_validator", "validator"),
        code_terms=("basemodel", "field(", "model_config", "validationerror"),
    ),
    SkillRule(
        key="error handling",
        aliases=("error handling", "exceptions", "exception handling", "retries", "resilience"),
        import_terms=("httpexception", "logging"),
        decorator_terms=(),
        code_terms=("try:", "except ", "raise ", "finally:", "retries", "httpexception"),
    ),
    SkillRule(
        key="authentication/jwt",
        aliases=("auth", "authentication", "jwt", "authentication/jwt", "oauth", "security"),
        import_terms=("jwt", "jose", "passlib", "bcrypt", "oauth2"),
        decorator_terms=(),
        code_terms=("jwt", "bearer", "oauth2", "token", "verify_password", "decode("),
    ),
    SkillRule(
        key="file/db i/o",
        aliases=("file i/o", "file/db i/o", "io", "file handling", "persistence", "storage"),
        import_terms=("pathlib", "json", "csv", "sqlite3", "aiofiles", "sqlalchemy"),
        decorator_terms=(),
        code_terms=("with ", ".open(", "write(", "read(", "json.dumps", "db.add", "db.commit"),
    ),
)

PRESET_SKILLS: list[str] = [
    "FastAPI routing",
    "SQLAlchemy sessions",
    "Async concurrency",
    "Redis caching",
    "Pydantic validation",
    "Error handling",
    "Authentication/JWT",
    "File/DB I/O",
]


@dataclass
class SymbolRecord:
    """Lightweight dict/row adapter for skill mapping."""

    file_path: str
    symbol_name: str
    symbol_type: str
    start_line: int
    end_line: int
    decorators: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    code_excerpt: str = ""
    has_try_finally: bool = False
    has_await: bool = False


def _find_rule(skill_name: str) -> SkillRule | None:
    lowered = skill_name.strip().lower()
    for rule in SKILL_RULES:
        if lowered == rule.key or lowered in rule.aliases:
            return rule
    for rule in SKILL_RULES:
        if any(alias in lowered for alias in rule.aliases):
            return rule
    return None


def _tokens(skill_name: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", skill_name.lower()) if len(t) >= 3]


def map_skill_to_ast(
    skill_name: str, symbols: list[SymbolRecord]
) -> SkillMappingResult:
    """Map one claimed skill to real AST symbols using transparent rules."""
    rule = _find_rule(skill_name)
    func_symbols = [
        s for s in symbols if s.symbol_type in ("function", "async_function", "class")
    ]
    import_symbols = [s for s in symbols if s.symbol_type == "import"]

    import_hits: list[SkillEvidenceSymbol] = []
    usage_hits: list[SkillEvidenceSymbol] = []

    if rule is not None:
        for imp in import_symbols:
            imp_text = imp.symbol_name.lower()
            matched_term = next(
                (t for t in rule.import_terms if t in imp_text), None
            )
            if matched_term:
                import_hits.append(
                    SkillEvidenceSymbol(
                        file_path=imp.file_path,
                        symbol_name=imp.symbol_name,
                        symbol_type=imp.symbol_type,
                        start_line=imp.start_line,
                        end_line=imp.end_line,
                        match_reason=f"import matches '{matched_term}'",
                    )
                )

        scored_funcs: list[tuple[int, SkillEvidenceSymbol]] = []
        for sym in func_symbols:
            reasons: list[str] = []
            score = 0
            code_l = sym.code_excerpt.lower()
            name_l = sym.symbol_name.lower()
            decs_l = " ".join(sym.decorators).lower()

            for term in rule.symbol_terms:
                if term in name_l:
                    reasons.append(f"symbol name matches '{term}'")
                    score += 3
                    break
            for term in rule.decorator_terms:
                if term in decs_l:
                    reasons.append(f"decorator matches '@{term}'")
                    score += 3
                    break
            matched_code = [t for t in rule.code_terms if t in code_l]
            if matched_code:
                reasons.append(f"body uses '{matched_code[0]}'")
                score += min(3, len(matched_code))
            if rule.require_try_finally and sym.has_try_finally:
                reasons.append("contains try/finally cleanup block")
                score += 4
            if rule.require_await and (sym.symbol_type == "async_function" or sym.has_await):
                reasons.append("async function using await")
                score += 4

            if score > 0:
                scored_funcs.append(
                    (
                        score,
                        SkillEvidenceSymbol(
                            file_path=sym.file_path,
                            symbol_name=sym.symbol_name,
                            symbol_type=sym.symbol_type,
                            start_line=sym.start_line,
                            end_line=sym.end_line,
                            match_reason="; ".join(reasons),
                        ),
                    )
                )

        scored_funcs.sort(key=lambda item: (-item[0], item[1].file_path, item[1].start_line))
        usage_hits = [item[1] for item in scored_funcs[:6]]
    else:
        # Transparent keyword fallback for custom skills
        kws = _tokens(skill_name)
        if kws:
            for imp in import_symbols:
                if any(kw in imp.symbol_name.lower() for kw in kws):
                    import_hits.append(
                        SkillEvidenceSymbol(
                            file_path=imp.file_path,
                            symbol_name=imp.symbol_name,
                            symbol_type=imp.symbol_type,
                            start_line=imp.start_line,
                            end_line=imp.end_line,
                            match_reason=f"import matches keyword from '{skill_name}'",
                        )
                    )
            for sym in func_symbols:
                haystack = f"{sym.symbol_name} {sym.code_excerpt}".lower()
                matched_kws = [kw for kw in kws if kw in haystack]
                if matched_kws:
                    usage_hits.append(
                        SkillEvidenceSymbol(
                            file_path=sym.file_path,
                            symbol_name=sym.symbol_name,
                            symbol_type=sym.symbol_type,
                            start_line=sym.start_line,
                            end_line=sym.end_line,
                            match_reason=f"matches keyword '{matched_kws[0]}'",
                        )
                    )

    combined = usage_hits[:5]
    if len(combined) < 5 and import_hits:
        combined.extend(import_hits[: max(0, 5 - len(combined))])

    repo_evidence: RepoEvidence
    if usage_hits and (import_hits or len(usage_hits) >= 2 or rule is None or not rule.import_terms):
        repo_evidence = "FOUND"
    elif usage_hits or import_hits:
        repo_evidence = "PARTIAL"
    else:
        repo_evidence = "NOT FOUND"

    return SkillMappingResult(
        skill_name=skill_name.strip(),
        repo_evidence=repo_evidence,
        understanding="NOT ASSESSED",
        evidence_symbols=combined,
        summary="",
        next_step="",
    )


def map_skills_to_ast(
    claimed_skills: list[str], symbols: list[SymbolRecord]
) -> list[SkillMappingResult]:
    """Map up to 3 unique claimed skills against indexed AST symbols."""
    seen: set[str] = set()
    results: list[SkillMappingResult] = []
    for raw in claimed_skills:
        cleaned = raw.strip()
        if not cleaned or cleaned.lower() in seen:
            continue
        seen.add(cleaned.lower())
        results.append(map_skill_to_ast(cleaned, symbols))
        if len(results) == 3:
            break
    return results
