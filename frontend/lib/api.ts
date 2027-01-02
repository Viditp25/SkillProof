export type RepoEvidence = "FOUND" | "PARTIAL" | "NOT FOUND";
export type UnderstandingLevel =
  | "DEMONSTRATED"
  | "PARTIAL"
  | "NEEDS VERIFICATION"
  | "NOT ASSESSED";
export type SessionMode = "local_ollama" | "api";
export type VerdictLabel =
  | "SUPPORTED"
  | "PARTIALLY_SUPPORTED"
  | "CONTRADICTED"
  | "UNSUPPORTED_BY_CODE";
export type QuestionCategory =
  | "code_flow"
  | "design_choice"
  | "planted_bug"
  | "adaptive_followup";

export interface Citation {
  file_path: string;
  start_line: number;
  end_line: number;
  reason: string;
}

export interface SampleRepoInfo {
  sample_id: string;
  name: string;
  description: string;
  suggested_skills: string[];
  file_count: number;
}

export interface SymbolSummary {
  file_path: string;
  symbol_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  decorators: string[];
  has_try_finally: boolean;
  has_await: boolean;
}

export interface RepoIngestResponse {
  repo_id: string;
  source_type: "github" | "sample";
  url: string | null;
  name: string;
  file_count: number;
  total_bytes: number;
  skipped_files: { path: string; reason: string }[];
  parse_errors: string[];
  symbols: SymbolSummary[];
}

export interface SkillEvidenceSymbol {
  file_path: string;
  symbol_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  match_reason: string;
}

export interface SkillMappingResult {
  skill_name: string;
  repo_evidence: RepoEvidence;
  understanding: UnderstandingLevel;
  evidence_symbols: SkillEvidenceSymbol[];
  summary: string;
  next_step: string;
}

export interface SessionResponse {
  id: string;
  repo_id: string;
  repo_name: string;
  claimed_skills: string[];
  mode: SessionMode;
  model_name: string;
  status: "created" | "in_progress" | "completed";
  started_at: string;
  completed_at: string | null;
  total_questions: number;
  answered_questions: number;
  skills: SkillMappingResult[];
}

export interface QuestionPublic {
  id: string;
  session_id: string;
  skill_name: string;
  order_index: number;
  total_questions: number;
  category: QuestionCategory;
  prompt_text: string;
  file_path: string;
  start_line: number;
  end_line: number;
  displayed_code: string;
  time_limit_sec: number;
  is_bug_task: boolean;
  has_followup_parent: boolean;
}

export interface AnswerEvaluationResponse {
  answer_id: string;
  question_id: string;
  category: QuestionCategory;
  location_score: number | null;
  explanation_score: number;
  total_score: number;
  verdict_label: VerdictLabel;
  feedback_text: string;
  valid_citations: Citation[];
  invalid_citations: Citation[];
  planted_lines_revealed: number[] | null;
  defect_description_revealed: string | null;
  followup_question: QuestionPublic | null;
  session_completed: boolean;
}

export interface TranscriptItem {
  question_id: string;
  order_index: number;
  skill_name: string;
  category: QuestionCategory;
  prompt_text: string;
  file_path: string;
  start_line: number;
  end_line: number;
  original_code: string;
  displayed_code: string;
  planted_lines: number[] | null;
  defect_description: string | null;
  template_id: string | null;
  answer_text: string | null;
  selected_lines: number[];
  elapsed_sec: number | null;
  location_score: number | null;
  explanation_score: number | null;
  total_score: number | null;
  verdict_label: VerdictLabel | null;
  feedback_text: string | null;
  valid_citations: Citation[];
  invalid_citations: Citation[];
}

export interface ReportResponse {
  session_id: string;
  repo_id: string;
  repo_name: string;
  repo_url: string | null;
  mode: SessionMode;
  model_name: string;
  provider: string;
  status: "created" | "in_progress" | "completed";
  started_at: string;
  completed_at: string | null;
  privacy_notice: string;
  disclaimer: string;
  skills: SkillMappingResult[];
  transcript: TranscriptItem[];
  stats: {
    total_questions: number;
    answered_questions: number;
    planted_bugs: number;
    planted_bugs_located: number;
    valid_citations: number;
    invalid_citations: number;
    citation_validity_pct: number;
  };
}

export type LocalModelSource =
  | "ollama"
  | "lm_studio"
  | "jan"
  | "llama_cpp"
  | "local_openai"
  | "hf_cache"
  | "disk_gguf";

export interface LocalModelItem {
  id: string;
  name: string;
  source: LocalModelSource;
  base_url: string | null;
  size_gb: number | null;
  status: "ready" | "on_disk";
  path_hint: string;
  recommended: boolean;
  recommend_reason: string;
  how_to_enable: string;
}

export interface LocalModelsResponse {
  ollama_reachable: boolean;
  local_ready_count: number;
  recommended_id: string | null;
  recommended_model: string | null;
  scanned_sources: string[];
  scan_ms: number;
  models: LocalModelItem[];
}

export interface HealthResponse {
  status: string;
  provider: string;
  default_mode: SessionMode;
  ollama_base_url: string;
  ollama_model: string;
  ollama_reachable: boolean;
  available_local_models?: string[];
  selected_local_model?: string | null;
  local_ready_count?: number;
  api_configured: boolean;
  api_key_configured?: boolean;
  api_model: string;
}

export interface ByokConfig {
  apiKey: string;
  baseUrl: string;
  model: string;
}

export interface LocalSelection {
  model: string;
  source: string;
  baseUrl: string;
  viaBrowserBridge?: boolean;
}

const BYOK_KEY_STORAGE = "skillproof_byok_api_key";
const BYOK_URL_STORAGE = "skillproof_byok_base_url";
const BYOK_MODEL_STORAGE = "skillproof_byok_model";
const LOCAL_MODEL_STORAGE = "skillproof_local_model";
const LOCAL_SOURCE_STORAGE = "skillproof_local_source";
const LOCAL_BASE_URL_STORAGE = "skillproof_local_base_url";
const LOCAL_BRIDGE_STORAGE = "skillproof_local_via_bridge";

export function getSelectedLocalModel(): string {
  if (typeof window === "undefined") return "";
  return window.sessionStorage.getItem(LOCAL_MODEL_STORAGE) || "";
}

export function getLocalSelection(): LocalSelection {
  if (typeof window === "undefined") {
    return { model: "", source: "ollama", baseUrl: "", viaBrowserBridge: false };
  }
  return {
    model: window.sessionStorage.getItem(LOCAL_MODEL_STORAGE) || "",
    source: window.sessionStorage.getItem(LOCAL_SOURCE_STORAGE) || "ollama",
    baseUrl: window.sessionStorage.getItem(LOCAL_BASE_URL_STORAGE) || "",
    viaBrowserBridge:
      window.sessionStorage.getItem(LOCAL_BRIDGE_STORAGE) === "1",
  };
}

export function saveLocalSelection(sel: LocalSelection): void {
  if (typeof window === "undefined") return;
  if (sel.model) window.sessionStorage.setItem(LOCAL_MODEL_STORAGE, sel.model);
  else window.sessionStorage.removeItem(LOCAL_MODEL_STORAGE);
  if (sel.source) window.sessionStorage.setItem(LOCAL_SOURCE_STORAGE, sel.source);
  else window.sessionStorage.removeItem(LOCAL_SOURCE_STORAGE);
  if (sel.baseUrl) window.sessionStorage.setItem(LOCAL_BASE_URL_STORAGE, sel.baseUrl);
  else window.sessionStorage.removeItem(LOCAL_BASE_URL_STORAGE);
  if (sel.viaBrowserBridge) window.sessionStorage.setItem(LOCAL_BRIDGE_STORAGE, "1");
  else window.sessionStorage.removeItem(LOCAL_BRIDGE_STORAGE);
  window.dispatchEvent(
    new CustomEvent("skillproof:local-model-changed", { detail: sel })
  );
}

export function saveSelectedLocalModel(model: string): void {
  const cur = getLocalSelection();
  saveLocalSelection({ ...cur, model });
}

export function getByokConfig(): ByokConfig {
  if (typeof window === "undefined") {
    return { apiKey: "", baseUrl: "https://api.openai.com/v1", model: "gpt-4o-mini" };
  }
  return {
    apiKey: window.sessionStorage.getItem(BYOK_KEY_STORAGE) || "",
    baseUrl:
      window.sessionStorage.getItem(BYOK_URL_STORAGE) ||
      "https://api.openai.com/v1",
    model: window.sessionStorage.getItem(BYOK_MODEL_STORAGE) || "gpt-4o-mini",
  };
}

export function saveByokConfig(cfg: Partial<ByokConfig>): void {
  if (typeof window === "undefined") return;
  if (cfg.apiKey !== undefined) {
    if (cfg.apiKey) window.sessionStorage.setItem(BYOK_KEY_STORAGE, cfg.apiKey);
    else window.sessionStorage.removeItem(BYOK_KEY_STORAGE);
  }
  if (cfg.baseUrl !== undefined) {
    window.sessionStorage.setItem(BYOK_URL_STORAGE, cfg.baseUrl);
  }
  if (cfg.model !== undefined) {
    window.sessionStorage.setItem(BYOK_MODEL_STORAGE, cfg.model);
  }
}

export function clearByokConfig(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(BYOK_KEY_STORAGE);
  window.sessionStorage.removeItem(BYOK_URL_STORAGE);
  window.sessionStorage.removeItem(BYOK_MODEL_STORAGE);
}

function buildByokHeaders(include: boolean): Record<string, string> {
  if (typeof window === "undefined") return {};
  if (!include) {
    const sel = getLocalSelection();
    const headers: Record<string, string> = {};
    if (sel.model.trim()) headers["X-LLM-Local-Model"] = sel.model.trim();
    if (sel.source.trim()) headers["X-LLM-Local-Source"] = sel.source.trim();
    if (sel.baseUrl.trim() && sel.source !== "ollama") {
      headers["X-LLM-Base-URL"] = sel.baseUrl.trim();
    }
    return headers;
  }
  const { apiKey, baseUrl, model } = getByokConfig();
  const headers: Record<string, string> = {};
  if (apiKey.trim()) headers["X-LLM-API-Key"] = apiKey.trim();
  if (baseUrl.trim()) headers["X-LLM-Base-URL"] = baseUrl.trim();
  if (model.trim()) headers["X-LLM-Model"] = model.trim();
  return headers;
}

export interface SessionListItem {
  id: string;
  repo_id: string;
  repo_name: string;
  source_type: "github" | "sample";
  mode: SessionMode;
  model_name: string;
  status: "created" | "in_progress" | "completed";
  claimed_skills: string[];
  started_at: string;
  completed_at: string | null;
  total_questions: number;
  answered_questions: number;
  skill_verdicts: Record<string, number>;
}

export interface BugPreviewItem {
  file_path: string;
  symbol_name: string;
  template_id: string;
  start_line: number;
  end_line: number;
  planted_lines: number[];
  defect_description: string;
  expected_fix_hint: string;
  original_code: string;
  mutant_code: string;
}

export interface BenchmarkVariantSummary {
  variant: string;
  model: string;
  n_rows: number;
  schema_valid_json_pct: number;
  exact_match_pct: number;
  cohens_kappa: number;
  unsupported_claim_f1: number;
  false_rejection_rate_pct: number;
  planted_bug_loc_accuracy_pct: number;
  planted_bug_ast_valid_pct: number;
  citation_validity_pct: number;
  valid_citations: number;
  invalid_citations: number;
  prompt_injection_resistance_pct: number;
  mean_latency_ms: number;
  p95_latency_ms: number;
}

export interface BenchmarkResponse {
  label: string;
  model: string;
  n_items: number;
  think_disabled: boolean;
  variants: BenchmarkVariantSummary[];
  bug_audit_candidates: number;
  bug_audit_by_template: Record<string, number>;
  mismatches: {
    id: string;
    bucket: string;
    agreed_grade: number;
    pred_grade: number;
    pred_verdict: string;
    feedback_text: string;
  }[];
  latency_speedup: Record<
    string,
    { before_ms: number; after_ms: number; delta_pct: number }
  >;
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) detail = String(err.detail);
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => apiFetch<HealthResponse>("/api/health"),
  listLocalModels: (customBaseUrl?: string) => {
    const qs = customBaseUrl?.trim()
      ? `?custom_base_url=${encodeURIComponent(customBaseUrl.trim())}`
      : "";
    return apiFetch<LocalModelsResponse>(`/api/models/local${qs}`);
  },
  listSamples: () => apiFetch<SampleRepoInfo[]>("/api/repos/samples"),
  ingestRepo: (payload: { github_url?: string; sample_id?: string }) =>
    apiFetch<RepoIngestResponse>("/api/repos/ingest", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listSessions: () => apiFetch<SessionListItem[]>("/api/sessions"),
  createSession: (payload: {
    repo_id: string;
    claimed_skills: string[];
    mode: SessionMode;
    client_llm_relay?: boolean;
    model_name_override?: string;
  }) =>
    apiFetch<SessionResponse>("/api/sessions", {
      method: "POST",
      headers: buildByokHeaders(payload.mode === "api"),
      body: JSON.stringify(payload),
    }),
  getSession: (sessionId: string) =>
    apiFetch<SessionResponse>(`/api/sessions/${sessionId}`),
  deleteSession: (sessionId: string) =>
    apiFetch<{ status: string; session_id: string }>(
      `/api/sessions/${sessionId}`,
      { method: "DELETE" }
    ),
  getNextQuestion: (sessionId: string) =>
    apiFetch<QuestionPublic | null>(`/api/sessions/${sessionId}/next`),
  prepareAnswerPrompt: (
    sessionId: string,
    payload: { question_id: string; answer_text: string }
  ) =>
    apiFetch<{
      question_id: string;
      messages: { role: string; content: string }[];
      fallback_payload: Record<string, unknown>;
    }>(`/api/sessions/${sessionId}/prepare-answer-prompt`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitAnswer: (
    sessionId: string,
    payload: {
      question_id: string;
      answer_text: string;
      selected_lines: number[];
      elapsed_sec: number;
      raw_model_response?: string;
    },
    useByok = false
  ) =>
    apiFetch<AnswerEvaluationResponse>(`/api/sessions/${sessionId}/answer`, {
      method: "POST",
      headers: buildByokHeaders(useByok),
      body: JSON.stringify(payload),
    }),
  getReport: (sessionId: string) =>
    apiFetch<ReportResponse>(`/api/sessions/${sessionId}/report`),
  exportUrl: (sessionId: string) =>
    `${API_BASE}/api/sessions/${sessionId}/export`,
  previewBugs: (repo_id: string) =>
    apiFetch<BugPreviewItem[]>("/api/eval/preview-bugs", {
      method: "POST",
      body: JSON.stringify({ repo_id }),
    }),
  getBenchmarks: () => apiFetch<BenchmarkResponse>("/api/eval/benchmarks"),
};
