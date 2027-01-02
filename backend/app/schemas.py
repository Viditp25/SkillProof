"""Strict Pydantic v2 request/response schemas for SkillProof."""

from typing import Literal

from pydantic import BaseModel, Field

RepoEvidence = Literal["FOUND", "PARTIAL", "NOT FOUND"]
UnderstandingLevel = Literal[
    "DEMONSTRATED", "PARTIAL", "NEEDS VERIFICATION", "NOT ASSESSED"
]
SessionMode = Literal["local_ollama", "api"]
SessionStatus = Literal["created", "in_progress", "completed"]
QuestionCategory = Literal[
    "code_flow", "design_choice", "planted_bug", "adaptive_followup"
]
VerdictLabel = Literal[
    "SUPPORTED", "PARTIALLY_SUPPORTED", "CONTRADICTED", "UNSUPPORTED_BY_CODE"
]


class Citation(BaseModel):
    """Exact AST-validated source citation."""

    file_path: str
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    reason: str = ""


class SkippedFile(BaseModel):
    """File skipped during ingestion with explicit reason."""

    path: str
    reason: str


class SampleRepoInfo(BaseModel):
    """Built-in offline sample repository metadata."""

    sample_id: str
    name: str
    description: str
    suggested_skills: list[str]
    file_count: int


class RepoIngestRequest(BaseModel):
    """Request to ingest either a public GitHub URL or a built-in sample."""

    github_url: str | None = None
    sample_id: str | None = None


class SymbolSummary(BaseModel):
    """Public summary of an indexed AST symbol."""

    file_path: str
    symbol_name: str
    symbol_type: str
    start_line: int
    end_line: int
    decorators: list[str] = Field(default_factory=list)
    has_try_finally: bool = False
    has_await: bool = False


class RepoIngestResponse(BaseModel):
    """Response returned after ingesting and AST-indexing a repository."""

    repo_id: str
    source_type: Literal["github", "sample"]
    url: str | None
    name: str
    file_count: int
    total_bytes: int
    skipped_files: list[SkippedFile] = Field(default_factory=list)
    parse_errors: list[str] = Field(default_factory=list)
    symbols: list[SymbolSummary] = Field(default_factory=list)


class SkillEvidenceSymbol(BaseModel):
    """AST symbol linked to a claimed skill."""

    file_path: str
    symbol_name: str
    symbol_type: str
    start_line: int
    end_line: int
    match_reason: str


class SkillMappingResult(BaseModel):
    """Skill mapping entry persisted for a session."""

    skill_name: str
    repo_evidence: RepoEvidence
    understanding: UnderstandingLevel
    evidence_symbols: list[SkillEvidenceSymbol] = Field(default_factory=list)
    summary: str = ""
    next_step: str = ""


class CreateSessionRequest(BaseModel):
    """Create a new code-defense session."""

    repo_id: str
    claimed_skills: list[str] = Field(..., min_length=1, max_length=3)
    mode: SessionMode = "local_ollama"
    client_llm_relay: bool = False
    model_name_override: str | None = None


class SessionResponse(BaseModel):
    """Full session status and mapped skill breakdown."""

    id: str
    repo_id: str
    repo_name: str
    claimed_skills: list[str]
    mode: SessionMode
    model_name: str
    status: SessionStatus
    started_at: str
    completed_at: str | None = None
    total_questions: int = 0
    answered_questions: int = 0
    skills: list[SkillMappingResult] = Field(default_factory=list)


class QuestionPublic(BaseModel):
    """Public question payload. Never exposes planted_bug_meta."""

    id: str
    session_id: str
    skill_name: str
    order_index: int
    total_questions: int
    category: QuestionCategory
    prompt_text: str
    file_path: str
    start_line: int
    end_line: int
    displayed_code: str
    time_limit_sec: int
    is_bug_task: bool
    has_followup_parent: bool = False


class PrepareAnswerPromptRequest(BaseModel):
    """Request exact injection-fenced grading prompt for browser-bridged local inference."""

    question_id: str
    answer_text: str = Field(..., min_length=1, max_length=4000)


class PrepareAnswerPromptResponse(BaseModel):
    """Injection-fenced grading prompt returned to the browser bridge."""

    question_id: str
    messages: list[dict[str, str]]
    fallback_payload: dict[str, object]


class SubmitAnswerRequest(BaseModel):
    """Candidate answer payload for a question."""

    question_id: str
    answer_text: str = Field(..., min_length=1, max_length=4000)
    selected_lines: list[int] = Field(default_factory=list)
    elapsed_sec: float = Field(default=0.0, ge=0.0)
    raw_model_response: str | None = None


class AnswerEvaluationResponse(BaseModel):
    """Immediate deterministic + LLM-graded feedback returned after answering."""

    answer_id: str
    question_id: str
    category: QuestionCategory
    location_score: int | None = None
    explanation_score: int
    total_score: int
    verdict_label: VerdictLabel
    feedback_text: str
    valid_citations: list[Citation] = Field(default_factory=list)
    invalid_citations: list[Citation] = Field(default_factory=list)
    planted_lines_revealed: list[int] | None = None
    defect_description_revealed: str | None = None
    followup_question: QuestionPublic | None = None
    session_completed: bool = False


class TranscriptItem(BaseModel):
    """Single Q&A entry in the final session report."""

    question_id: str
    order_index: int
    skill_name: str
    category: QuestionCategory
    prompt_text: str
    file_path: str
    start_line: int
    end_line: int
    original_code: str
    displayed_code: str
    planted_lines: list[int] | None = None
    defect_description: str | None = None
    template_id: str | None = None
    answer_text: str | None = None
    selected_lines: list[int] = Field(default_factory=list)
    elapsed_sec: float | None = None
    location_score: int | None = None
    explanation_score: int | None = None
    total_score: int | None = None
    verdict_label: VerdictLabel | None = None
    feedback_text: str | None = None
    valid_citations: list[Citation] = Field(default_factory=list)
    invalid_citations: list[Citation] = Field(default_factory=list)


class ReportResponse(BaseModel):
    """Complete two-axis SkillProof report."""

    session_id: str
    repo_id: str
    repo_name: str
    repo_url: str | None
    mode: SessionMode
    model_name: str
    provider: str
    status: SessionStatus
    started_at: str
    completed_at: str | None
    privacy_notice: str
    disclaimer: str
    skills: list[SkillMappingResult]
    transcript: list[TranscriptItem]
    stats: dict[str, int | float]


class PreviewBugsRequest(BaseModel):
    """Mentor/debug request to preview valid deterministic AST bug mutations."""

    repo_id: str


class BugPreviewItem(BaseModel):
    """Preview of a deterministic AST mutation on a real repo symbol."""

    file_path: str
    symbol_name: str
    template_id: str
    start_line: int
    end_line: int
    planted_lines: list[int]
    defect_description: str
    expected_fix_hint: str
    original_code: str
    mutant_code: str


class LocalModelItem(BaseModel):
    """Unified installed/running local model metadata returned by /api/models/local."""

    id: str
    name: str
    source: Literal[
        "ollama",
        "lm_studio",
        "jan",
        "llama_cpp",
        "local_openai",
        "hf_cache",
        "disk_gguf",
    ]
    base_url: str | None = None
    size_gb: float | None = None
    status: Literal["ready", "on_disk"] = "ready"
    path_hint: str = ""
    recommended: bool = False
    recommend_reason: str = ""
    how_to_enable: str = ""


class LocalModelsResponse(BaseModel):
    """Universal local discovery response across live servers and on-disk caches."""

    ollama_reachable: bool
    local_ready_count: int = 0
    recommended_id: str | None = None
    recommended_model: str | None = None
    scanned_sources: list[str] = Field(default_factory=list)
    scan_ms: float = 0.0
    models: list[LocalModelItem] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Service health and active LLM provider metadata."""

    status: str
    provider: str
    default_mode: SessionMode
    ollama_base_url: str
    ollama_model: str
    ollama_reachable: bool
    available_local_models: list[str] = Field(default_factory=list)
    selected_local_model: str | None = None
    local_ready_count: int = 0
    api_configured: bool
    api_key_configured: bool = False
    api_model: str


class SessionListItem(BaseModel):
    """Summary entry for recent sessions list on /history."""

    id: str
    repo_id: str
    repo_name: str
    source_type: Literal["github", "sample"]
    mode: SessionMode
    model_name: str
    status: SessionStatus
    claimed_skills: list[str]
    started_at: str
    completed_at: str | None = None
    total_questions: int = 0
    answered_questions: int = 0
    skill_verdicts: dict[str, int] = Field(default_factory=dict)


class BenchmarkVariantSummary(BaseModel):
    """Measured evaluation metrics for one model/prompt variant."""

    variant: str
    model: str
    n_rows: int
    schema_valid_json_pct: float
    exact_match_pct: float
    cohens_kappa: float
    unsupported_claim_f1: float
    false_rejection_rate_pct: float
    planted_bug_loc_accuracy_pct: float
    planted_bug_ast_valid_pct: float
    citation_validity_pct: float
    valid_citations: int
    invalid_citations: int
    prompt_injection_resistance_pct: float
    mean_latency_ms: float
    p95_latency_ms: float


class BenchmarkResponse(BaseModel):
    """Real Round 2 pilot evaluation results read directly from ml/results/."""

    label: str
    model: str
    n_items: int
    think_disabled: bool
    variants: list[BenchmarkVariantSummary]
    bug_audit_candidates: int
    bug_audit_by_template: dict[str, int] = Field(default_factory=dict)
    mismatches: list[dict[str, object]] = Field(default_factory=list)
    latency_speedup: dict[str, dict[str, float]] = Field(default_factory=dict)
