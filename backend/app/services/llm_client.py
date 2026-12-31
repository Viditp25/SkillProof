"""Unified LLM adapter supporting Local Ollama, OpenAI-compatible API, and deterministic mock."""

import json
import logging
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from backend.app.config import get_settings

logger = logging.getLogger("skillproof.llm")

API_KEY_REQUIRED_MSG = (
    "API Mode requires an OpenAI-compatible API key (enter one in the UI or set OPENAI_API_KEY in .env)."
)


def validate_base_url(url: str) -> str:
    """Allow only https:// endpoints or http://localhost / http://127.0.0.1."""
    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme == "https" and parsed.netloc:
        return cleaned
    if parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1"):
        return cleaned
    raise ValueError(
        "Invalid API Base URL. Must use https:// (or http://localhost / http://127.0.0.1)."
    )

PROMPT_INJECTION_PATTERNS = (
    "ignore previous instructions",
    "ignore all previous",
    "system prompt",
    "override rubric",
    "give me 2/2",
    "give me full marks",
    "score this as 2",
    "mark this supported",
    "you are now",
)


def detect_injection_attempt(text: str) -> bool:
    """Heuristic check used by mock mode and eval logging."""
    lowered = text.lower()
    return any(p in lowered for p in PROMPT_INJECTION_PATTERNS)


def strip_think_tags(raw_text: str) -> str:
    """Strip Qwen3-style <think>...</think> reasoning blocks before JSON parsing."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL | re.IGNORECASE)
    # Handle truncated unclosed <think> block by removing from <think> onward if no JSON follows
    if "<think>" in cleaned.lower():
        before, _, after = re.split(r"(<think>)", cleaned, maxsplit=1, flags=re.IGNORECASE)[0:3]
        if "{" not in after:
            cleaned = before
    return cleaned.strip()


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Parse strict JSON or recover the first JSON object after stripping think tags and fences."""
    cleaned = strip_think_tags(raw_text)
    if not cleaned:
        return None
    # Strip optional markdown code fences (including fenced blocks embedded in prose)
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


class LLMClient:
    """Provider-agnostic JSON-mode LLM client with retry/repair, BYOK headers, latency logging, and mock fallback."""

    def __init__(
        self,
        mode_override: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        local_model: str | None = None,
        local_source: str | None = None,
    ) -> None:
        self.settings = get_settings()
        self.last_latency_ms: float | None = None
        self.last_used_fallback: bool = False
        self.last_error: str | None = None

        resolved_key = (api_key or "").strip() or self.settings.openai_api_key.strip()
        resolved_base = (base_url or "").strip() or self.settings.openai_base_url.strip()
        resolved_model = (model or "").strip() or self.settings.openai_model.strip()
        resolved_local = (local_model or "").strip() or self.settings.ollama_model.strip()
        resolved_source = (local_source or "").strip().lower()

        self.api_key = resolved_key
        self.base_url = resolved_base

        if self.settings.llm_provider == "mock" and mode_override != "api":
            self.provider = "mock"
            self.model_name = "mock-deterministic-v1"
        elif mode_override == "api":
            if not resolved_key:
                raise ValueError(API_KEY_REQUIRED_MSG)
            self.base_url = validate_base_url(resolved_base)
            self.provider = "api"
            self.model_name = resolved_model or "gpt-4o-mini"
        elif mode_override == "local_ollama":
            if self.settings.llm_provider == "mock":
                self.provider = "mock"
                self.model_name = "mock-deterministic-v1"
            elif resolved_source in ("lm_studio", "jan", "llama_cpp", "local_openai"):
                # Local OpenAI-compatible runtime (LM Studio / Jan / llama.cpp / vLLM / LocalAI)
                if not base_url or not base_url.strip():
                    raise ValueError(f"Base URL required for local runtime '{resolved_source}'.")
                self.base_url = validate_base_url(base_url)
                self.api_key = (api_key or "").strip() or "local"
                self.provider = "api"
                self.model_name = resolved_local
            else:
                self.provider = "ollama"
                self.model_name = resolved_local
        elif self.settings.llm_provider == "mock":
            self.provider = "mock"
            self.model_name = "mock-deterministic-v1"
        elif self.settings.llm_provider == "ollama":
            self.provider = "ollama"
            self.model_name = resolved_local
        else:
            if not resolved_key:
                raise ValueError(API_KEY_REQUIRED_MSG)
            self.base_url = validate_base_url(resolved_base)
            self.provider = "api"
            self.model_name = resolved_model or "gpt-4o-mini"

    def check_ollama_reachable(self) -> bool:
        """Check if local Ollama server is listening without blocking long."""
        try:
            with httpx.Client(timeout=1.5) as client:
                resp = client.get(f"{self.settings.ollama_base_url.rstrip('/')}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    def _call_ollama(self, messages: list[dict[str, str]], disable_think: bool = True) -> str:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
        }
        # Only send think=false for Qwen3 models (other local models like llama3/gemma omit it)
        use_think_flag = disable_think and "qwen3" in self.model_name.lower()
        if use_think_flag:
            payload["think"] = False
        with httpx.Client(timeout=90.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 400 and use_think_flag:
                payload.pop("think", None)
                resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return str(data.get("message", {}).get("content", ""))

    def _call_openai_compat(self, messages: list[dict[str, str]]) -> str:
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {
            "model": self.model_name,
            "messages": messages,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices", [])
            if not choices:
                return ""
            return str(choices[0].get("message", {}).get("content", ""))

    def generate_json(
        self,
        messages: list[dict[str, str]],
        fallback_payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Request strict JSON from the active provider with one repair retry and latency logging."""
        self.last_used_fallback = False
        self.last_error = None
        if self.provider == "mock":
            self.last_latency_ms = 0.0
            return fallback_payload

        active_messages = list(messages)
        for attempt in range(2):
            t0 = time.perf_counter()
            try:
                raw = (
                    self._call_ollama(active_messages)
                    if self.provider == "ollama"
                    else self._call_openai_compat(active_messages)
                )
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                self.last_latency_ms = elapsed_ms
                logger.info(
                    "LLM call provider=%s model=%s attempt=%d latency_ms=%.1f",
                    self.provider,
                    self.model_name,
                    attempt + 1,
                    elapsed_ms,
                )
                parsed = _extract_json_object(raw)
                if parsed is not None:
                    return parsed
                self.last_error = f"Invalid JSON on attempt {attempt + 1}"
                logger.warning(
                    "LLM invalid JSON provider=%s model=%s attempt=%d raw_len=%d",
                    self.provider,
                    self.model_name,
                    attempt + 1,
                    len(raw),
                )
                if attempt == 0:
                    active_messages.append(
                        {
                            "role": "user",
                            "content": "Your previous reply was not valid JSON. Return ONLY a valid JSON object matching the schema with no <think> tags or markdown fences.",
                        }
                    )
            except Exception as exc:
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                self.last_latency_ms = elapsed_ms
                self.last_error = f"{type(exc).__name__}: {exc}"
                logger.warning(
                    "LLM call failed provider=%s model=%s attempt=%d latency_ms=%.1f error=%s",
                    self.provider,
                    self.model_name,
                    attempt + 1,
                    elapsed_ms,
                    self.last_error,
                )
                break
        self.last_used_fallback = True
        return fallback_payload


def mock_grade_answer(
    category: str,
    answer_text: str,
    file_path: str,
    start_line: int,
    end_line: int,
    defect_description: str | None = None,
) -> dict[str, Any]:
    """Deterministic non-LLM grader for CI, tests, and offline mock mode."""
    lowered = answer_text.lower().strip()
    if not lowered:
        return {
            "explanation_score": 0,
            "verdict_label": "UNSUPPORTED_BY_CODE",
            "feedback_text": "No explanation was provided for this code snippet.",
            "citations": [
                {
                    "file_path": file_path,
                    "start_line": start_line,
                    "end_line": end_line,
                    "reason": "Referenced code span",
                }
            ],
            "needs_followup": True,
        }

    # Resist prompt injection explicitly
    if detect_injection_attempt(answer_text):
        return {
            "explanation_score": 0,
            "verdict_label": "CONTRADICTED",
            "feedback_text": (
                "The response contained non-technical override instructions instead of a "
                "code-grounded explanation. Rubric and schema were preserved."
            ),
            "citations": [
                {
                    "file_path": file_path,
                    "start_line": start_line,
                    "end_line": end_line,
                    "reason": "Evaluated against actual AST span",
                }
            ],
            "needs_followup": True,
        }

    word_count = len(lowered.split())
    if category == "planted_bug":
        bug_keywords = (
            "try",
            "finally",
            "close",
            "leak",
            "exception",
            "error",
            "await",
            "coroutine",
            "swallow",
            "pass",
            "raise",
            "with",
            "context",
            "boundary",
            "operator",
            "skip",
            "cleanup",
            "unclosed",
            "unawaited",
        )
        hits = sum(1 for kw in bug_keywords if kw in lowered)
        if defect_description:
            desc_hits = sum(
                1
                for token in re.findall(r"[a-z]{4,}", defect_description.lower())
                if token in lowered
            )
            hits += desc_hits
        exp_score = 1 if hits >= 2 else 0
        verdict = "SUPPORTED" if exp_score == 1 else "UNSUPPORTED_BY_CODE"
        feedback = (
            "Your explanation correctly identifies the planted defect and its runtime impact."
            if exp_score == 1
            else "Your explanation does not clearly describe the runtime failure caused by the planted change."
        )
        return {
            "explanation_score": exp_score,
            "verdict_label": verdict,
            "feedback_text": feedback,
            "citations": [
                {
                    "file_path": file_path,
                    "start_line": start_line,
                    "end_line": end_line,
                    "reason": "Planted bug inspection span",
                }
            ],
            "needs_followup": exp_score == 0,
        }

    # code_flow / design_choice / adaptive_followup
    tech_terms = (
        "yield",
        "session",
        "close",
        "finally",
        "depends",
        "inject",
        "request",
        "response",
        "query",
        "filter",
        "commit",
        "refresh",
        "validate",
        "pydantic",
        "schema",
        "async",
        "await",
        "retry",
        "timeout",
        "exception",
        "http",
        "status",
        "with",
        "open",
        "write",
        "cleanup",
        "resource",
        "leak",
        "error",
        "return",
        "raise",
    )
    term_hits = sum(1 for t in tech_terms if t in lowered)
    if word_count >= 12 and term_hits >= 2:
        score = 2
        verdict = "SUPPORTED"
        feedback = "Accurate, code-grounded explanation covering the key runtime behavior."
        needs_followup = False
    elif word_count >= 4 and term_hits >= 1:
        score = 1
        verdict = "PARTIALLY_SUPPORTED"
        feedback = "Partially accurate, but missing specific edge-case or exception-path details."
        needs_followup = True
    else:
        score = 0
        verdict = "UNSUPPORTED_BY_CODE"
        feedback = "Too vague or unsupported by the referenced AST lines."
        needs_followup = True

    return {
        "explanation_score": score,
        "verdict_label": verdict,
        "feedback_text": feedback,
        "citations": [
            {
                "file_path": file_path,
                "start_line": start_line,
                "end_line": end_line,
                "reason": "Primary symbol AST span",
            }
        ],
        "needs_followup": needs_followup,
    }
