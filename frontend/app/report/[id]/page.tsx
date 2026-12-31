"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ChevronDown,
  ChevronRight,
  Code2,
  Download,
  Loader2,
  Printer,
} from "lucide-react";
import { api, type ReportResponse } from "@/lib/api";
import { CodeViewer } from "@/components/CodeViewer";
import { PrivacyBanner } from "@/components/PrivacyBanner";
import { ProgressStepper } from "@/components/ProgressStepper";
import { SkillMatrix } from "@/components/SkillMatrix";

export default function ReportPage() {
  const params = useParams<{ id: string }>();
  const sessionId = params.id;

  const [report, setReport] = useState<ReportResponse | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getReport(sessionId)
      .then((data) => {
        setReport(data);
        const firstBug = data.transcript.find((t) => t.category === "planted_bug");
        if (firstBug) {
          setExpanded({ [firstBug.question_id]: true });
        }
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load report.")
      )
      .finally(() => setLoading(false));
  }, [sessionId]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAFAFA]">
        <div className="flex items-center gap-2 font-mono text-sm text-[#64748B]">
          <Loader2 className="h-4 w-4 animate-spin text-[#059669]" />
          Building two-axis report...
        </div>
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="mx-auto max-w-3xl px-6 py-16">
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-[#991B1B]">
          {error || "Report not found."}
        </div>
        <Link href="/" className="mt-4 inline-block text-sm text-[#059669] underline">
          Start a new session
        </Link>
      </div>
    );
  }

  return (
    <main className="mx-auto min-h-screen max-w-6xl px-6 py-10">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E4E4E7] pb-6">
        <div className="flex items-center gap-3">
          <Link
            href="/"
            className="flex h-8 w-8 items-center justify-center rounded-md bg-[#09090B] text-white"
          >
            <Code2 className="h-4 w-4 text-[#059669]" />
          </Link>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#09090B]">
              SkillProof Two-Axis Report
            </h1>
            <p className="font-mono text-xs text-[#64748B]">
              {report.repo_name} · Session {report.session_id} · Model:{" "}
              {report.model_name}
            </p>
          </div>
        </div>

        <div className="no-print flex flex-wrap items-center gap-2">
          <a
            href={api.exportUrl(report.session_id)}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#E4E4E7] bg-white px-3 py-1.5 text-xs font-medium text-[#09090B] hover:bg-[#FAFAFA]"
          >
            <Download className="h-3.5 w-3.5" />
            Download JSON
          </a>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-md bg-[#09090B] px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800"
          >
            <Printer className="h-3.5 w-3.5" />
            Print / Save PDF
          </button>
        </div>
      </header>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <ProgressStepper activeStep="REPORT" />
        <PrivacyBanner mode={report.mode} provider={report.provider} compact />
      </div>

      {/* Summary Stats */}
      <section className="mt-8 grid gap-4 sm:grid-cols-4">
        <div className="rounded-lg border border-[#E4E4E7] bg-white p-4">
          <div className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
            Questions Answered
          </div>
          <div className="mt-1 font-mono text-2xl font-semibold text-[#09090B]">
            {report.stats.answered_questions}/{report.stats.total_questions}
          </div>
        </div>
        <div className="rounded-lg border border-[#E4E4E7] bg-white p-4">
          <div className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
            Planted Bugs Located
          </div>
          <div className="mt-1 font-mono text-2xl font-semibold text-[#059669]">
            {report.stats.planted_bugs_located}/{report.stats.planted_bugs}
          </div>
        </div>
        <div className="rounded-lg border border-[#E4E4E7] bg-white p-4">
          <div className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
            AST Citation Validity
          </div>
          <div className="mt-1 font-mono text-2xl font-semibold text-[#09090B]">
            {report.stats.citation_validity_pct}%
          </div>
        </div>
        <div className="rounded-lg border border-[#E4E4E7] bg-white p-4">
          <div className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
            Flagged Citations
          </div>
          <div className="mt-1 font-mono text-2xl font-semibold text-[#D97706]">
            {report.stats.invalid_citations}
          </div>
        </div>
      </section>

      {/* Two-Axis Matrix */}
      <section className="mt-8 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-[#09090B]">
            Repository Evidence vs. Interview Understanding
          </h2>
          <span className="font-mono text-[11px] text-[#64748B]">
            Never collapsed into a single score
          </span>
        </div>
        <SkillMatrix skills={report.skills} />
      </section>

      {/* Expandable Per-Question Transcript */}
      <section className="mt-10 space-y-4">
        <h2 className="text-base font-semibold text-[#09090B]">
          Question-by-Question Evidence & Diffs
        </h2>
        <div className="space-y-3">
          {report.transcript.map((item) => {
            const isOpen = Boolean(expanded[item.question_id]);
            return (
              <div
                key={item.question_id}
                className="overflow-hidden rounded-lg border border-[#E4E4E7] bg-white"
              >
                <button
                  type="button"
                  onClick={() =>
                    setExpanded((prev) => ({
                      ...prev,
                      [item.question_id]: !prev[item.question_id],
                    }))
                  }
                  className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left hover:bg-[#FAFAFA]"
                >
                  <div className="flex items-center gap-3">
                    {isOpen ? (
                      <ChevronDown className="h-4 w-4 text-[#64748B]" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-[#64748B]" />
                    )}
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-medium text-[#09090B]">
                          {item.skill_name}
                        </span>
                        <span className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-1.5 py-0.5 font-mono text-[10px] uppercase text-[#64748B]">
                          {item.category}
                        </span>
                        {item.template_id && (
                          <span className="rounded border border-red-200 bg-red-50 px-1.5 py-0.5 font-mono text-[10px] text-[#991B1B]">
                            {item.template_id}
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 font-mono text-xs text-[#64748B]">
                        {item.file_path}:{item.start_line}–{item.end_line}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 font-mono text-xs">
                    {item.verdict_label && (
                      <span className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5">
                        {item.verdict_label}
                      </span>
                    )}
                    <span className="font-semibold text-[#09090B]">
                      {item.total_score ?? "—"}/2
                    </span>
                  </div>
                </button>

                {isOpen && (
                  <div className="space-y-4 border-t border-[#E4E4E7] bg-[#FAFAFA]/60 p-5">
                    <p className="text-sm text-[#09090B]">{item.prompt_text}</p>

                    {item.category === "planted_bug" ? (
                      <div className="grid gap-4 lg:grid-cols-2">
                        <div className="space-y-1.5">
                          <div className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
                            Original Code
                          </div>
                          <CodeViewer
                            code={item.original_code}
                            filePath={item.file_path}
                            startLineOffset={1}
                            highlightMode="relative"
                          />
                        </div>
                        <div className="space-y-1.5">
                          <div className="font-mono text-[11px] uppercase tracking-wider text-[#991B1B]">
                            Planted Bug Mutant (Lines{" "}
                            {(item.planted_lines || []).join(", ")})
                          </div>
                          <CodeViewer
                            code={item.displayed_code}
                            filePath={item.file_path}
                            startLineOffset={1}
                            plantedLines={item.planted_lines}
                            highlightMode="relative"
                          />
                        </div>
                      </div>
                    ) : (
                      <CodeViewer
                        code={item.displayed_code}
                        filePath={item.file_path}
                        startLineOffset={item.start_line}
                        highlightMode="display"
                      />
                    )}

                    <div className="grid gap-4 sm:grid-cols-2">
                      <div className="rounded-md border border-[#E4E4E7] bg-white p-3">
                        <div className="font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
                          Candidate Answer
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-zinc-800">
                          {item.answer_text || "No answer recorded."}
                        </p>
                        {item.selected_lines.length > 0 && (
                          <div className="mt-2 font-mono text-[11px] text-[#64748B]">
                            Selected lines: {item.selected_lines.join(", ")}
                          </div>
                        )}
                      </div>
                      <div className="rounded-md border border-[#E4E4E7] bg-white p-3">
                        <div className="font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
                          Evaluator Feedback
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-zinc-800">
                          {item.feedback_text || "—"}
                        </p>
                        {item.valid_citations.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {item.valid_citations.map((c, idx) => (
                              <span
                                key={idx}
                                className="rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 font-mono text-[10px] text-[#059669]"
                              >
                                {c.file_path}:{c.start_line}–{c.end_line}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <footer className="mt-12 border-t border-[#E4E4E7] pt-5 text-center text-xs text-[#64748B]">
        {report.disclaimer}
      </footer>
    </main>
  );
}
