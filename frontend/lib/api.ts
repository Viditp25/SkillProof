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

export interface HealthResponse {
  status: string;
  provider: string;
  default_mode: SessionMode;
  ollama_base_url: string;
  ollama_model: string;
  ollama_reachable: boolean;
  api_configured: boolean;
  api_model: string;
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
  listSamples: () => apiFetch<SampleRepoInfo[]>("/api/repos/samples"),
  ingestRepo: (payload: { github_url?: string; sample_id?: string }) =>
    apiFetch<RepoIngestResponse>("/api/repos/ingest", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createSession: (payload: {
    repo_id: string;
    claimed_skills: string[];
    mode: SessionMode;
  }) =>
    apiFetch<SessionResponse>("/api/sessions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSession: (sessionId: string) =>
    apiFetch<SessionResponse>(`/api/sessions/${sessionId}`),
  getNextQuestion: (sessionId: string) =>
    apiFetch<QuestionPublic | null>(`/api/sessions/${sessionId}/next`),
  submitAnswer: (
    sessionId: string,
    payload: {
      question_id: string;
      answer_text: string;
      selected_lines: number[];
      elapsed_sec: number;
    }
  ) =>
    apiFetch<AnswerEvaluationResponse>(`/api/sessions/${sessionId}/answer`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getReport: (sessionId: string) =>
    apiFetch<ReportResponse>(`/api/sessions/${sessionId}/report`),
  exportUrl: (sessionId: string) =>
    `${API_BASE}/api/sessions/${sessionId}/export`,
};
