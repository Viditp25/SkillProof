"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowRight, Bug, Code2, KeyRound, Loader2, Send } from "lucide-react";
import {
  api,
  clearByokConfig,
  getByokConfig,
  getLocalSelection,
  saveByokConfig,
  type AnswerEvaluationResponse,
  type QuestionPublic,
  type SessionResponse,
} from "@/lib/api";
import { callBrowserLocalModel } from "@/lib/localProbe";
import { CodeViewer } from "@/components/CodeViewer";
import { EvidenceCard } from "@/components/EvidenceCard";
import { PrivacyBanner } from "@/components/PrivacyBanner";
import { ProgressStepper } from "@/components/ProgressStepper";
import { Timer } from "@/components/Timer";

const CATEGORY_LABELS: Record<string, string> = {
  code_flow: "Q1 · Code Flow",
  design_choice: "Q2 · Design Choice",
  planted_bug: "Q3 · Planted Bug",
  adaptive_followup: "Adaptive Follow-up",
};

export default function SessionPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const sessionId = params.id;

  const [session, setSession] = useState<SessionResponse | null>(null);
  const [question, setQuestion] = useState<QuestionPublic | null>(null);
  const [answerText, setAnswerText] = useState("");
  const [selectedLines, setSelectedLines] = useState<number[]>([]);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [evaluation, setEvaluation] = useState<AnswerEvaluationResponse | null>(null);
  const [serverHasApiKey, setServerHasApiKey] = useState(false);
  const [hasTabKey, setHasTabKey] = useState(false);
  const [reenterKey, setReenterKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadState = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sess, nextQ, health] = await Promise.all([
        api.getSession(sessionId),
        api.getNextQuestion(sessionId),
        api.health().catch(() => null),
      ]);
      setSession(sess);
      setQuestion(nextQ);
      setServerHasApiKey(Boolean(health?.api_key_configured ?? health?.api_configured));
      setHasTabKey(Boolean(getByokConfig().apiKey.trim()));
      setEvaluation(null);
      setAnswerText("");
      setSelectedLines([]);
      setElapsedSec(0);
      if (!nextQ) {
        router.replace(`/report/${sessionId}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load session.");
    } finally {
      setLoading(false);
    }
  }, [sessionId, router]);

  useEffect(() => {
    loadState();
  }, [loadState]);

  function toggleLine(lineNo: number) {
    setSelectedLines((prev) =>
      prev.includes(lineNo)
        ? prev.filter((l) => l !== lineNo)
        : [...prev, lineNo].sort((a, b) => a - b)
    );
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!question || evaluation) return;
    if (!answerText.trim()) {
      setError("Please enter your explanation before submitting.");
      return;
    }
    const isApiSession = session?.mode === "api";
    if (isApiSession && !hasTabKey && !serverHasApiKey) {
      setError("Re-enter your OpenAI-compatible API key above to continue this API Mode session.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      let rawModelResponse: string | undefined;
      if (session?.mode === "local_ollama") {
        const localSel = getLocalSelection();
        if (localSel.viaBrowserBridge && localSel.model && localSel.baseUrl) {
          const prep = await api.prepareAnswerPrompt(sessionId, {
            question_id: question.id,
            answer_text: answerText.trim(),
          });
          try {
            rawModelResponse = await callBrowserLocalModel(
              localSel,
              prep.messages
            );
          } catch {
            // Leave undefined so backend cleanly falls back without crashing
            rawModelResponse = undefined;
          }
        }
      }

      const evalResp = await api.submitAnswer(
        sessionId,
        {
          question_id: question.id,
          answer_text: answerText.trim(),
          selected_lines: selectedLines,
          elapsed_sec: elapsedSec,
          raw_model_response: rawModelResponse,
        },
        isApiSession
      );
      setEvaluation(evalResp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit answer.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleNext() {
    if (evaluation?.session_completed) {
      router.push(`/report/${sessionId}`);
      return;
    }
    loadState();
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAFAFA]">
        <div className="flex items-center gap-2 font-mono text-sm text-[#64748B]">
          <Loader2 className="h-4 w-4 animate-spin text-[#059669]" />
          Loading defense session...
        </div>
      </div>
    );
  }

  if (error && !question) {
    return (
      <div className="mx-auto max-w-2xl px-6 py-16">
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-[#991B1B]">
          {error}
        </div>
        <Link
          href="/"
          className="mt-4 inline-block text-sm font-medium text-[#059669] underline"
        >
          Back to setup
        </Link>
      </div>
    );
  }

  if (!session || !question) return null;

  const activeStep = evaluation
    ? "VERIFY"
    : question.is_bug_task
    ? "DEFEND"
    : "ASK";

  return (
    <div className="mx-auto min-h-screen max-w-7xl px-6 py-6">
      {/* Top Bar */}
      <header className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-[#E4E4E7] pb-4">
        <div className="flex items-center gap-3">
          <Link
            href="/"
            className="flex h-8 w-8 items-center justify-center rounded-md bg-[#09090B] text-white"
          >
            <Code2 className="h-4 w-4 text-[#059669]" />
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-[#09090B]">
                {session.repo_name}
              </span>
              <span className="rounded border border-[#E4E4E7] bg-white px-2 py-0.5 font-mono text-[11px] text-[#64748B]">
                {question.order_index + 1} / {question.total_questions}
              </span>
            </div>
            <div className="font-mono text-[11px] text-[#64748B]">
              Skill: {question.skill_name}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <PrivacyBanner
            mode={session.mode}
            modelName={session.model_name}
            compact
          />
          <Timer
            questionKey={question.id}
            limitSec={question.time_limit_sec}
            paused={Boolean(evaluation)}
            onTickElapsed={setElapsedSec}
          />
        </div>
      </header>

      {session.mode === "api" && !hasTabKey && !serverHasApiKey && (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 shrink-0 text-[#D97706]" />
            <span>
              This API Mode session needs your OpenAI-compatible API key in this browser tab to continue grading.
            </span>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="password"
              value={reenterKey}
              onChange={(e) => setReenterKey(e.target.value)}
              placeholder="sk-..."
              autoComplete="off"
              className="rounded-md border border-amber-300 bg-white px-3 py-1.5 font-mono text-xs text-[#09090B] focus:border-[#D97706] focus:outline-none"
            />
            <button
              type="button"
              onClick={() => {
                if (!reenterKey.trim()) return;
                saveByokConfig({ apiKey: reenterKey.trim(), model: session.model_name });
                setHasTabKey(true);
                setReenterKey("");
                setError(null);
              }}
              className="rounded-md bg-[#09090B] px-3 py-1.5 font-mono text-xs font-medium text-white hover:bg-zinc-800"
            >
              Use Key
            </button>
          </div>
        </div>
      )}

      {session.mode === "api" && hasTabKey && (
        <div className="mb-4 flex items-center justify-end text-[11px] text-[#64748B]">
          <button
            type="button"
            onClick={() => {
              clearByokConfig();
              setHasTabKey(false);
            }}
            className="font-mono underline hover:text-[#09090B]"
          >
            Clear tab API key
          </button>
        </div>
      )}

      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <ProgressStepper activeStep={activeStep} />
        <Link
          href={`/report/${sessionId}`}
          className="font-mono text-xs text-[#64748B] hover:text-[#09090B]"
        >
          View live report →
        </Link>
      </div>

      {/* Main Split Pane */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Code Viewer */}
        <div className="space-y-3 lg:col-span-7">
          <CodeViewer
            code={question.displayed_code}
            filePath={question.file_path}
            startLineOffset={question.start_line}
            selectable={question.is_bug_task && !evaluation}
            selectedLines={selectedLines}
            onToggleLine={toggleLine}
            plantedLines={evaluation?.planted_lines_revealed ?? null}
            highlightMode={question.is_bug_task ? "relative" : "display"}
          />

          {question.is_bug_task && !evaluation && (
            <div className="flex items-center gap-2 rounded-md border border-red-200 bg-red-50/70 px-3 py-2 text-xs text-[#991B1B]">
              <Bug className="h-3.5 w-3.5 shrink-0 text-[#DC2626]" />
              <span>
                Click the buggy line number(s) above, then explain what breaks at
                runtime on the right.
              </span>
            </div>
          )}
        </div>

        {/* Right: Question + Answer + Feedback */}
        <div className="space-y-4 lg:col-span-5">
          <div className="rounded-lg border border-[#E4E4E7] bg-white p-5">
            <div className="mb-2 flex items-center justify-between">
              <span
                className={`rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${
                  question.is_bug_task
                    ? "border-red-200 bg-red-50 text-[#991B1B]"
                    : question.category === "adaptive_followup"
                    ? "border-amber-200 bg-amber-50 text-[#D97706]"
                    : "border-[#E4E4E7] bg-[#FAFAFA] text-[#09090B]"
                }`}
              >
                {CATEGORY_LABELS[question.category] || question.category}
              </span>
              <span className="font-mono text-[11px] text-[#64748B]">
                {question.file_path}:{question.start_line}–{question.end_line}
              </span>
            </div>
            <p className="mt-2 text-sm leading-relaxed text-[#09090B]">
              {question.prompt_text}
            </p>
          </div>

          <form
            onSubmit={handleSubmit}
            className="space-y-3 rounded-lg border border-[#E4E4E7] bg-white p-5"
          >
            <label className="block font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
              Your Explanation
            </label>
            <textarea
              value={answerText}
              onChange={(e) => setAnswerText(e.target.value)}
              disabled={Boolean(evaluation) || submitting}
              rows={5}
              placeholder={
                question.is_bug_task
                  ? "Describe the exact runtime failure caused by the lines you selected..."
                  : "Walk through control flow, design trade-offs, and failure handling..."
              }
              className="w-full rounded-md border border-[#E4E4E7] bg-[#FAFAFA] p-3 text-sm text-[#09090B] placeholder:text-zinc-400 focus:border-[#09090B] focus:bg-white focus:outline-none disabled:opacity-70"
            />
            {error && (
              <p className="text-xs text-[#991B1B]">{error}</p>
            )}

            {!evaluation ? (
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-[#059669] px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-emerald-700 disabled:opacity-60"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Verifying against AST...
                  </>
                ) : (
                  <>
                    <Send className="h-4 w-4" />
                    Submit Defense
                  </>
                )}
              </button>
            ) : (
              <button
                type="button"
                onClick={handleNext}
                className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-[#09090B] px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-zinc-800"
              >
                {evaluation.session_completed
                  ? "Open Two-Axis Report"
                  : evaluation.followup_question
                  ? "Answer Adaptive Follow-up"
                  : "Next Question"}
                <ArrowRight className="h-4 w-4" />
              </button>
            )}
          </form>

          {evaluation && <EvidenceCard evaluation={evaluation} />}
        </div>
      </div>
    </div>
  );
}
