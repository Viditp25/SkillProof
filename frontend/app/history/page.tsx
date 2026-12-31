"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, Clock, History as HistoryIcon, Loader2, Search, Trash2 } from "lucide-react";
import { api, type SessionListItem } from "@/lib/api";

type StatusFilter = "all" | "completed" | "in_progress";

function statusPill(status: SessionListItem["status"]): string {
  if (status === "completed") {
    return "border-emerald-200 bg-emerald-50 text-[#059669]";
  }
  if (status === "in_progress") {
    return "border-amber-200 bg-amber-50 text-[#D97706]";
  }
  return "border-slate-200 bg-slate-50 text-[#64748B]";
}

export default function HistoryPage() {
  const [sessions, setSessions] = useState<SessionListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<StatusFilter>("all");
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  async function handleDelete(sessionId: string) {
    setDeletingId(sessionId);
    setError(null);
    try {
      await api.deleteSession(sessionId);
      setSessions((prev) => prev.filter((item) => item.id !== sessionId));
      setConfirmId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete session.");
    } finally {
      setDeletingId(null);
    }
  }

  useEffect(() => {
    api
      .listSessions()
      .then(setSessions)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load sessions.")
      )
      .finally(() => setLoading(false));
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return sessions.filter((s) => {
      if (filter === "completed" && s.status !== "completed") return false;
      if (filter === "in_progress" && s.status === "completed") return false;
      if (!q) return true;
      return (
        s.repo_name.toLowerCase().includes(q) ||
        s.id.toLowerCase().includes(q) ||
        s.claimed_skills.some((sk) => sk.toLowerCase().includes(q))
      );
    });
  }, [sessions, query, filter]);

  return (
    <main className="mx-auto min-h-[calc(100vh-3.5rem)] max-w-6xl px-6 py-10">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#E4E4E7] pb-6">
        <div>
          <span className="font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
            Session Archive
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#09090B]">
            Assessment History
          </h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Recent SkillProof code-defense sessions persisted in local SQLite.
          </p>
        </div>

        <Link
          href="/"
          className="inline-flex items-center gap-2 rounded-lg bg-[#059669] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-emerald-700"
        >
          New Assessment
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {/* Filters */}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search repo, skill, or session ID..."
            className="w-full rounded-lg border border-[#E4E4E7] bg-white py-2 pl-9 pr-3 text-xs focus:border-[#09090B] focus:outline-none"
          />
        </div>

        <div className="flex items-center gap-1.5 rounded-lg border border-[#E4E4E7] bg-white p-1">
          {(
            [
              ["all", "All"],
              ["completed", "Completed"],
              ["in_progress", "In Progress"],
            ] as const
          ).map(([val, label]) => (
            <button
              key={val}
              type="button"
              onClick={() => setFilter(val)}
              className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                filter === val
                  ? "bg-[#09090B] text-white"
                  : "text-[#64748B] hover:text-[#09090B]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Content */}
      <div className="mt-6">
        {loading ? (
          <div className="flex items-center justify-center rounded-xl border border-[#E4E4E7] bg-white py-16 font-mono text-xs text-[#64748B]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#059669]" />
            Loading sessions...
          </div>
        ) : error ? (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-xs text-[#991B1B]">
            {error}
          </div>
        ) : filtered.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#E4E4E7] bg-white px-6 py-16 text-center">
            <HistoryIcon className="mx-auto h-8 w-8 text-zinc-300" />
            <h2 className="mt-3 text-sm font-semibold text-[#09090B]">
              No sessions found
            </h2>
            <p className="mt-1 text-xs text-[#64748B]">
              {sessions.length === 0
                ? "Run your first code-defense assessment to see history and reports here."
                : "Try adjusting your search query or status filter."}
            </p>
            <Link
              href="/"
              className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-[#09090B] px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800"
            >
              Start Assessment
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            {filtered.map((s) => {
              const isComplete = s.status === "completed";
              const dateLabel = new Date(s.started_at).toLocaleString();
              return (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#E4E4E7] bg-white p-5 transition-colors hover:border-zinc-300"
                >
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-[#09090B]">
                        {s.repo_name}
                      </span>
                      <span
                        className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase font-medium ${statusPill(
                          s.status
                        )}`}
                      >
                        {s.status.replace("_", " ")}
                      </span>
                      <span className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5 font-mono text-[10px] text-[#64748B]">
                        {s.mode === "local_ollama" ? "Local Ollama" : "API Mode"} ·{" "}
                        {s.model_name}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {s.claimed_skills.map((skill) => (
                        <span
                          key={skill}
                          className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5 text-[11px] text-zinc-700"
                        >
                          {skill}
                        </span>
                      ))}
                    </div>

                    <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-[#64748B]">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {dateLabel}
                      </span>
                      <span>
                        Progress: {s.answered_questions}/{s.total_questions}
                      </span>
                      <span>ID: {s.id}</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {isComplete ? (
                      <Link
                        href={`/report/${s.id}`}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-[#09090B] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-zinc-800"
                      >
                        Open Report
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    ) : (
                      <>
                        <Link
                          href={`/report/${s.id}`}
                          className="rounded-lg border border-[#E4E4E7] bg-white px-3 py-2 text-xs font-medium text-[#64748B] hover:text-[#09090B]"
                        >
                          Report
                        </Link>
                        <Link
                          href={`/session/${s.id}`}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-emerald-700"
                        >
                          Resume
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Link>
                      </>
                    )}

                    {confirmId === s.id ? (
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          disabled={deletingId === s.id}
                          onClick={() => handleDelete(s.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#DC2626] px-3 py-2 text-xs font-medium text-white transition-colors hover:bg-red-700 disabled:opacity-60"
                        >
                          {deletingId === s.id ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            "Confirm"
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmId(null)}
                          className="rounded-lg border border-[#E4E4E7] bg-white px-2.5 py-2 text-xs font-medium text-[#64748B] hover:text-[#09090B]"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmId(s.id)}
                        title="Delete assessment"
                        aria-label={`Delete session ${s.id}`}
                        className="inline-flex items-center justify-center rounded-lg border border-[#E4E4E7] bg-white p-2 text-[#64748B] transition-colors hover:border-red-200 hover:bg-red-50 hover:text-[#DC2626]"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </main>
  );
}
