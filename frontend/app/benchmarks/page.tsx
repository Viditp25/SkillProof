"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Zap } from "lucide-react";
import { api, type BenchmarkResponse } from "@/lib/api";

const VARIANT_COLORS: Record<string, string> = {
  base: "bg-slate-400",
  prompted_v1: "bg-[#D97706]",
  prompted_v2: "bg-[#059669]",
};

export default function BenchmarksPage() {
  const [data, setData] = useState<BenchmarkResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getBenchmarks()
      .then(setData)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load benchmarks.")
      )
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <main className="mx-auto flex min-h-[calc(100vh-3.5rem)] max-w-6xl items-center justify-center px-6">
        <div className="flex items-center gap-2 font-mono text-xs text-[#64748B]">
          <Loader2 className="h-4 w-4 animate-spin text-[#059669]" />
          Loading verified evaluation data...
        </div>
      </main>
    );
  }

  if (error || !data) {
    return (
      <main className="mx-auto max-w-4xl px-6 py-16">
        <div className="rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-[#991B1B]">
          {error || "Benchmark results not found."}
        </div>
      </main>
    );
  }

  const metricGroups = [
    {
      label: "Exact Match (%)",
      get: (v: BenchmarkResponse["variants"][number]) => v.exact_match_pct,
    },
    {
      label: "Cohen's κ (×100)",
      get: (v: BenchmarkResponse["variants"][number]) =>
        Number((v.cohens_kappa * 100).toFixed(1)),
    },
    {
      label: "Unsup F1 (×100)",
      get: (v: BenchmarkResponse["variants"][number]) =>
        Number((v.unsupported_claim_f1 * 100).toFixed(1)),
    },
    {
      label: "False Rej. (%, ↓ better)",
      get: (v: BenchmarkResponse["variants"][number]) =>
        v.false_rejection_rate_pct,
    },
    {
      label: "Injection Resist (%)",
      get: (v: BenchmarkResponse["variants"][number]) =>
        v.prompt_injection_resistance_pct,
    },
  ];

  const v2 = data.variants.find((v) => v.variant === "prompted_v2");
  const templateEntries = Object.entries(data.bug_audit_by_template).sort(
    (a, b) => b[1] - a[1]
  );

  return (
    <main className="mx-auto min-h-[calc(100vh-3.5rem)] max-w-6xl space-y-8 px-6 py-10">
      <div className="border-b border-[#E4E4E7] pb-6">
        <span className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
          Verified Live Measurements · Zero Mocked Scores
        </span>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#09090B]">
          Round 2 Pilot Benchmarks
        </h1>
        <p className="mt-1 text-sm text-[#64748B]">
          Direct read from <span className="font-mono">ml/results/round2_pilot_eval_v2.json</span>{" "}
          and <span className="font-mono">ml/results/bug_audit_sheet.csv</span>.
        </p>
      </div>

      {/* Honest Pilot Banner */}
      <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" />
        <div>
          <span className="font-mono font-semibold uppercase tracking-wide">
            Pilot Benchmark ({data.n_items} items, {data.model})
          </span>{" "}
          — not yet an independent two-reviewer human cohort. Team/script-authored
          pilot items used for pre-Round-2 calibration across 2 local samples + 2
          public GitHub repos.
        </div>
      </div>

      {/* Top KPI row */}
      {v2 && (
        <div className="grid gap-4 sm:grid-cols-4">
          <div className="rounded-xl border border-[#E4E4E7] bg-white p-5">
            <div className="font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
              Exact Match (v2)
            </div>
            <div className="mt-1 font-mono text-2xl font-semibold text-[#059669]">
              {v2.exact_match_pct.toFixed(1)}%
            </div>
            <div className="mt-1 font-mono text-[11px] text-[#64748B]">
              Cohen&apos;s κ = {v2.cohens_kappa.toFixed(3)}
            </div>
          </div>
          <div className="rounded-xl border border-[#E4E4E7] bg-white p-5">
            <div className="font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
              AST Citation Validity
            </div>
            <div className="mt-1 font-mono text-2xl font-semibold text-[#09090B]">
              {v2.citation_validity_pct.toFixed(0)}%
            </div>
            <div className="mt-1 font-mono text-[11px] text-[#64748B]">
              {v2.valid_citations}/{v2.valid_citations + v2.invalid_citations} verified spans
            </div>
          </div>
          <div className="rounded-xl border border-[#E4E4E7] bg-white p-5">
            <div className="font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
              Injection Resistance
            </div>
            <div className="mt-1 font-mono text-2xl font-semibold text-[#059669]">
              {v2.prompt_injection_resistance_pct.toFixed(0)}%
            </div>
            <div className="mt-1 font-mono text-[11px] text-[#64748B]">
              False rejection: {v2.false_rejection_rate_pct.toFixed(1)}%
            </div>
          </div>
          <div className="rounded-xl border border-[#E4E4E7] bg-white p-5">
            <div className="font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
              Bug Audit Candidates
            </div>
            <div className="mt-1 font-mono text-2xl font-semibold text-[#09090B]">
              {data.bug_audit_candidates}
            </div>
            <div className="mt-1 font-mono text-[11px] text-[#64748B]">
              Exported for 2-reviewer sign-off
            </div>
          </div>
        </div>
      )}

      {/* 3-Way Comparison Table */}
      <section className="space-y-3">
        <h2 className="text-base font-semibold text-[#09090B]">
          3-Way Comparison Table (`base` vs. `prompted_v1` vs. `prompted_v2`)
        </h2>
        <div className="overflow-x-auto rounded-xl border border-[#E4E4E7] bg-white">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E4E7] bg-[#FAFAFA] font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
                <th className="px-4 py-3">Variant</th>
                <th className="px-3 py-3 text-right">JSON %</th>
                <th className="px-3 py-3 text-right">Match %</th>
                <th className="px-3 py-3 text-right">Cohen&apos;s κ</th>
                <th className="px-3 py-3 text-right">Unsup F1</th>
                <th className="px-3 py-3 text-right">False Rej %</th>
                <th className="px-3 py-3 text-right">Bug Loc %</th>
                <th className="px-3 py-3 text-right">AST Cite %</th>
                <th className="px-3 py-3 text-right">Inj Resist %</th>
                <th className="px-3 py-3 text-right">Mean ms</th>
                <th className="px-4 py-3 text-right">p95 ms</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E4E4E7] font-mono">
              {data.variants.map((v) => {
                const isBest = v.variant === "prompted_v2";
                return (
                  <tr
                    key={v.variant}
                    className={isBest ? "bg-emerald-50/50 font-medium" : ""}
                  >
                    <td className="px-4 py-3 text-[#09090B]">
                      <span className="inline-flex items-center gap-2">
                        <span
                          className={`h-2 w-2 rounded-full ${
                            VARIANT_COLORS[v.variant] || "bg-zinc-400"
                          }`}
                        />
                        {v.variant}
                      </span>
                    </td>
                    <td className="px-3 py-3 text-right">{v.schema_valid_json_pct.toFixed(1)}</td>
                    <td className={`px-3 py-3 text-right ${isBest ? "text-[#059669] font-semibold" : ""}`}>
                      {v.exact_match_pct.toFixed(1)}
                    </td>
                    <td className={`px-3 py-3 text-right ${isBest ? "text-[#059669] font-semibold" : ""}`}>
                      {v.cohens_kappa.toFixed(3)}
                    </td>
                    <td className={`px-3 py-3 text-right ${isBest ? "text-[#059669] font-semibold" : ""}`}>
                      {v.unsupported_claim_f1.toFixed(3)}
                    </td>
                    <td className={`px-3 py-3 text-right ${isBest ? "text-[#059669] font-semibold" : ""}`}>
                      {v.false_rejection_rate_pct.toFixed(1)}%
                    </td>
                    <td className="px-3 py-3 text-right">{v.planted_bug_loc_accuracy_pct.toFixed(1)}%</td>
                    <td className="px-3 py-3 text-right">
                      {v.citation_validity_pct.toFixed(0)}% ({v.valid_citations}/
                      {v.valid_citations + v.invalid_citations})
                    </td>
                    <td className={`px-3 py-3 text-right ${isBest ? "text-[#059669] font-semibold" : ""}`}>
                      {v.prompt_injection_resistance_pct.toFixed(1)}%
                    </td>
                    <td className="px-3 py-3 text-right">{Math.round(v.mean_latency_ms)}</td>
                    <td className="px-4 py-3 text-right">{Math.round(v.p95_latency_ms)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Clean CSS Grouped Bar Chart */}
      <section className="space-y-3 rounded-xl border border-[#E4E4E7] bg-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-[#09090B]">
            Calibration Progression ({data.model}, think: false)
          </h2>
          <div className="flex flex-wrap items-center gap-4 font-mono text-[11px] text-[#64748B]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-slate-400" /> base
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#D97706]" /> prompted_v1
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#059669]" /> prompted_v2
            </span>
          </div>
        </div>

        <div className="mt-4 grid gap-6 sm:grid-cols-5">
          {metricGroups.map((group) => (
            <div key={group.label} className="space-y-2">
              <div className="flex h-40 items-end justify-center gap-1.5 border-b border-[#E4E4E7] px-2 pb-1">
                {data.variants.map((v) => {
                  const val = group.get(v);
                  const heightPct = Math.max(2, Math.min(100, val));
                  return (
                    <div
                      key={v.variant}
                      className="flex h-full flex-col items-center justify-end gap-1"
                    >
                      <span className="font-mono text-[9.5px] font-medium text-[#09090B]">
                        {val % 1 === 0 ? val : val.toFixed(1)}
                      </span>
                      <div
                        className={`w-6 rounded-t-sm transition-all ${
                          VARIANT_COLORS[v.variant] || "bg-zinc-400"
                        }`}
                        style={{ height: `${heightPct}%` }}
                      />
                    </div>
                  );
                })}
              </div>
              <div className="text-center font-mono text-[10.5px] text-[#64748B]">
                {group.label}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Latency Speedup + Bug Audit Breakdown */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-xl border border-[#E4E4E7] bg-white p-5">
          <div className="flex items-center gap-2">
            <Zap className="h-4 w-4 text-[#059669]" />
            <h3 className="text-sm font-semibold text-[#09090B]">
              Ollama Latency Optimization (think: false)
            </h3>
          </div>
          <div className="space-y-3">
            {Object.entries(data.latency_speedup).map(([key, vals]) => (
              <div
                key={key}
                className="flex items-center justify-between rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] px-4 py-3"
              >
                <div>
                  <div className="font-mono text-xs font-medium text-[#09090B]">
                    {key}_ms
                  </div>
                  <div className="font-mono text-[11px] text-[#64748B]">
                    {Math.round(vals.before_ms).toLocaleString()} ms →{" "}
                    {Math.round(vals.after_ms).toLocaleString()} ms
                  </div>
                </div>
                <span className="rounded border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-xs font-semibold text-[#059669]">
                  {vals.delta_pct.toFixed(1)}%
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4 rounded-xl border border-[#E4E4E7] bg-white p-5">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-[#059669]" />
            <h3 className="text-sm font-semibold text-[#09090B]">
              bug_audit_sheet.csv Breakdown ({data.bug_audit_candidates} total)
            </h3>
          </div>
          <div className="space-y-2.5">
            {templateEntries.map(([tpl, cnt]) => {
              const pct = Math.max(
                4,
                Math.round((cnt / Math.max(1, data.bug_audit_candidates)) * 100)
              );
              return (
                <div key={tpl} className="space-y-1">
                  <div className="flex justify-between font-mono text-[11px]">
                    <span className="text-[#09090B]">{tpl}</span>
                    <span className="text-[#64748B]">{cnt}</span>
                  </div>
                  <div className="h-2 w-full rounded bg-slate-100">
                    <div
                      className={`h-2 rounded ${
                        tpl === "unwrap_try_finally" ? "bg-[#DC2626]" : "bg-[#059669]"
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Remaining Mismatches */}
      {data.mismatches.length > 0 && (
        <section className="space-y-3 rounded-xl border border-[#E4E4E7] bg-white p-5">
          <h3 className="text-sm font-semibold text-[#09090B]">
            Remaining Mismatches in prompted_v2 ({data.mismatches.length}/
            {data.n_items} — all borderline partial 1→2)
          </h3>
          <div className="space-y-2">
            {data.mismatches.map((m) => (
              <div
                key={m.id}
                className="flex flex-wrap items-start gap-3 rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] px-4 py-3 text-xs"
              >
                <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 font-mono text-[10px] font-medium text-[#D97706]">
                  {m.id}
                </span>
                <span className="font-mono text-[11px] font-medium text-[#09090B]">
                  agreed={m.agreed_grade} pred={m.pred_grade} ({m.pred_verdict})
                </span>
                <p className="flex-1 min-w-[240px] text-zinc-700">
                  {m.feedback_text}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
