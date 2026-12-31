"use client";

import { useEffect, useMemo, useState } from "react";
import { Bug, GitBranch, Loader2, Search } from "lucide-react";
import { api, type BugPreviewItem, type SampleRepoInfo } from "@/lib/api";
import { CodeViewer } from "@/components/CodeViewer";

const ALL_TEMPLATES = [
  "all",
  "unwrap_try_finally",
  "drop_await",
  "remove_error_return",
  "invert_boundary",
  "drop_context_manager",
] as const;

export default function BugsPage() {
  const [samples, setSamples] = useState<SampleRepoInfo[]>([]);
  const [selectedSample, setSelectedSample] = useState("fastapi_users_app");
  const [githubUrl, setGithubUrl] = useState("");
  const [bugs, setBugs] = useState<BugPreviewItem[]>([]);
  const [repoLabel, setRepoLabel] = useState<string>("");
  const [templateFilter, setTemplateFilter] = useState<string>("all");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listSamples().then(setSamples).catch(() => setSamples([]));
  }, []);

  async function scanRepo(payload: { github_url?: string; sample_id?: string }) {
    setLoading(true);
    setError(null);
    setTemplateFilter("all");
    try {
      const ingested = await api.ingestRepo(payload);
      const previews = await api.previewBugs(ingested.repo_id);
      setRepoLabel(`${ingested.name} (${ingested.file_count} .py files)`);
      setBugs(previews);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to scan bugs.");
      setBugs([]);
    } finally {
      setLoading(false);
    }
  }

  // Load fastapi_users_app automatically on first open for immediate demo value
  useEffect(() => {
    scanRepo({ sample_id: "fastapi_users_app" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const templateCounts = useMemo(() => {
    const counts: Record<string, number> = { all: bugs.length };
    for (const b of bugs) {
      counts[b.template_id] = (counts[b.template_id] || 0) + 1;
    }
    return counts;
  }, [bugs]);

  const filtered = useMemo(
    () =>
      templateFilter === "all"
        ? bugs
        : bugs.filter((b) => b.template_id === templateFilter),
    [bugs, templateFilter]
  );

  return (
    <main className="mx-auto min-h-[calc(100vh-3.5rem)] max-w-6xl px-6 py-10">
      <div className="border-b border-[#E4E4E7] pb-6">
        <span className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
          Deterministic AST Mutation Engine
        </span>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#09090B]">
          Bug Inspector
        </h1>
        <p className="mt-1 text-sm text-[#64748B]">
          Preview every valid planted bug SkillProof can generate statically on a
          Python repo — zero target-code execution.
        </p>
      </div>

      {/* Scanner Controls */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          scanRepo(
            githubUrl.trim()
              ? { github_url: githubUrl.trim() }
              : { sample_id: selectedSample }
          );
        }}
        className="mt-6 space-y-4 rounded-xl border border-[#E4E4E7] bg-white p-5"
      >
        <div className="flex flex-wrap gap-3">
          <div className="relative flex-1 min-w-[260px]">
            <GitBranch className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
            <input
              type="url"
              value={githubUrl}
              onChange={(e) => {
                setGithubUrl(e.target.value);
                if (e.target.value.trim()) setSelectedSample("");
              }}
              placeholder="https://github.com/owner/public-python-repo"
              className="w-full rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] py-2 pl-9 pr-3 font-mono text-xs focus:border-[#09090B] focus:bg-white focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-[#059669] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-emerald-700 disabled:opacity-60"
          >
            {loading ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Scanning AST...
              </>
            ) : (
              <>
                <Search className="h-3.5 w-3.5" />
                Scan Bugs
              </>
            )}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-[#64748B]">Quick samples:</span>
          {samples.map((sample) => {
            const active =
              !githubUrl.trim() && selectedSample === sample.sample_id;
            return (
              <button
                key={sample.sample_id}
                type="button"
                onClick={() => {
                  setSelectedSample(sample.sample_id);
                  setGithubUrl("");
                  scanRepo({ sample_id: sample.sample_id });
                }}
                className={`rounded-md border px-2.5 py-1 font-mono text-xs transition-colors ${
                  active
                    ? "border-[#09090B] bg-[#09090B] text-white"
                    : "border-[#E4E4E7] bg-[#FAFAFA] text-[#09090B] hover:border-zinc-400"
                }`}
              >
                {sample.sample_id}
              </button>
            );
          })}
          {repoLabel && (
            <span className="ml-auto font-mono text-[11px] text-[#64748B]">
              Scanned: {repoLabel} · {bugs.length} valid bug
              {bugs.length === 1 ? "" : "s"}
            </span>
          )}
        </div>
      </form>

      {error && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {/* Template filter chips */}
      {bugs.length > 0 && (
        <div className="mt-6 flex flex-wrap gap-2">
          {ALL_TEMPLATES.map((tpl) => {
            const cnt = templateCounts[tpl] || 0;
            if (tpl !== "all" && cnt === 0) return null;
            const active = templateFilter === tpl;
            return (
              <button
                key={tpl}
                type="button"
                onClick={() => setTemplateFilter(tpl)}
                className={`rounded-md border px-2.5 py-1 font-mono text-[11px] transition-colors ${
                  active
                    ? "border-[#09090B] bg-[#09090B] text-white"
                    : "border-[#E4E4E7] bg-white text-[#64748B] hover:border-zinc-400 hover:text-[#09090B]"
                }`}
              >
                {tpl} ({cnt})
              </button>
            );
          })}
        </div>
      )}

      {/* Diff Cards */}
      <div className="mt-6 space-y-6">
        {loading ? (
          <div className="flex items-center justify-center rounded-xl border border-[#E4E4E7] bg-white py-16 font-mono text-xs text-[#64748B]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#059669]" />
            Running static AST mutation templates...
          </div>
        ) : filtered.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#E4E4E7] bg-white py-16 text-center">
            <Bug className="mx-auto h-7 w-7 text-zinc-300" />
            <p className="mt-2 text-xs text-[#64748B]">
              No matching planted-bug candidates found for this filter.
            </p>
          </div>
        ) : (
          filtered.map((b, idx) => (
            <div
              key={`${b.file_path}-${b.symbol_name}-${idx}`}
              className="space-y-4 rounded-xl border border-[#E4E4E7] bg-white p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm font-semibold text-[#09090B]">
                    {b.symbol_name}()
                  </span>
                  <span className="rounded border border-red-200 bg-red-50 px-2 py-0.5 font-mono text-[10px] font-medium text-[#991B1B]">
                    {b.template_id}
                  </span>
                  <span className="font-mono text-xs text-[#64748B]">
                    {b.file_path}:{b.start_line}–{b.end_line}
                  </span>
                </div>
                <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-mono text-[10px] text-[#059669]">
                  AST-Valid · Lines [{b.planted_lines.join(", ")}]
                </span>
              </div>

              <p className="text-xs leading-relaxed text-zinc-700">
                {b.defect_description}
              </p>

              <div className="grid gap-4 lg:grid-cols-2">
                <div className="space-y-1">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
                    Original Code
                  </div>
                  <CodeViewer
                    code={b.original_code}
                    filePath={b.file_path}
                    startLineOffset={1}
                    highlightMode="relative"
                  />
                </div>
                <div className="space-y-1">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-[#991B1B]">
                    Planted Bug Mutant (Lines {b.planted_lines.join(", ")})
                  </div>
                  <CodeViewer
                    code={b.mutant_code}
                    filePath={b.file_path}
                    startLineOffset={1}
                    plantedLines={b.planted_lines}
                    highlightMode="relative"
                  />
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </main>
  );
}
