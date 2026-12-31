"use client";

import { AlertTriangle, CheckCircle2, FileCode2 } from "lucide-react";
import type { AnswerEvaluationResponse, VerdictLabel } from "@/lib/api";

function verdictStyle(label: VerdictLabel): string {
  switch (label) {
    case "SUPPORTED":
      return "border-emerald-200 bg-emerald-50 text-[#059669]";
    case "PARTIALLY_SUPPORTED":
      return "border-amber-200 bg-amber-50 text-[#D97706]";
    case "CONTRADICTED":
      return "border-red-200 bg-red-50 text-[#991B1B]";
    default:
      return "border-slate-200 bg-slate-50 text-[#64748B]";
  }
}

interface EvidenceCardProps {
  evaluation: AnswerEvaluationResponse;
}

export function EvidenceCard({ evaluation }: EvidenceCardProps) {
  return (
    <div className="space-y-4 rounded-lg border border-[#E4E4E7] bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {evaluation.total_score >= 2 ? (
            <CheckCircle2 className="h-4 w-4 text-[#059669]" />
          ) : (
            <AlertTriangle className="h-4 w-4 text-[#D97706]" />
          )}
          <span
            className={`rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${verdictStyle(
              evaluation.verdict_label
            )}`}
          >
            {evaluation.verdict_label}
          </span>
        </div>

        <div className="flex items-center gap-2 font-mono text-xs">
          {evaluation.category === "planted_bug" ? (
            <>
              <span className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5">
                Location: {evaluation.location_score ?? 0}/1
              </span>
              <span className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5">
                Explanation: {evaluation.explanation_score}/1
              </span>
            </>
          ) : (
            <span className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5">
              Score: {evaluation.total_score}/2
            </span>
          )}
        </div>
      </div>

      <p className="text-sm leading-relaxed text-zinc-800">
        {evaluation.feedback_text}
      </p>

      {evaluation.defect_description_revealed && (
        <div className="rounded-md border border-red-200 bg-red-50/70 p-3 text-xs text-[#991B1B]">
          <div className="font-mono font-semibold">
            Planted Bug Lines:{" "}
            {(evaluation.planted_lines_revealed || []).join(", ")}
          </div>
          <p className="mt-1 leading-relaxed">
            {evaluation.defect_description_revealed}
          </p>
        </div>
      )}

      {evaluation.valid_citations.length > 0 && (
        <div className="space-y-1.5">
          <div className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
            Validated AST Citations
          </div>
          <div className="flex flex-wrap gap-2">
            {evaluation.valid_citations.map((cit, idx) => (
              <span
                key={`${cit.file_path}-${cit.start_line}-${idx}`}
                className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-mono text-[11px] text-emerald-900"
              >
                <FileCode2 className="h-3 w-3 text-[#059669]" />
                {cit.file_path}:{cit.start_line}–{cit.end_line}
              </span>
            ))}
          </div>
        </div>
      )}

      {evaluation.invalid_citations.length > 0 && (
        <div className="space-y-1">
          <div className="font-mono text-[11px] uppercase tracking-wider text-amber-700">
            Flagged / Stripped Citations ({evaluation.invalid_citations.length})
          </div>
          <p className="text-xs text-amber-800">
            Out-of-range or non-AST line references were programmatically excluded.
          </p>
        </div>
      )}

      {evaluation.followup_question && (
        <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
          <span className="font-mono font-semibold uppercase tracking-wide">
            Adaptive Follow-up Triggered
          </span>
          <p className="mt-1">
            Continue to the next step to answer a targeted follow-up grounded in this gap.
          </p>
        </div>
      )}
    </div>
  );
}
