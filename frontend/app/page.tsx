"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Code2, GitBranch, Loader2, Plus, X } from "lucide-react";
import {
  api,
  type HealthResponse,
  type SampleRepoInfo,
  type SessionMode,
} from "@/lib/api";
import { PrivacyBanner } from "@/components/PrivacyBanner";
import { ProgressStepper } from "@/components/ProgressStepper";

const PRESET_SKILLS = [
  "SQLAlchemy sessions",
  "FastAPI routing",
  "Pydantic validation",
  "Async concurrency",
  "Error handling",
  "Redis caching",
  "Authentication/JWT",
  "File/DB I/O",
];

export default function HomePage() {
  const router = useRouter();
  const [samples, setSamples] = useState<SampleRepoInfo[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [githubUrl, setGithubUrl] = useState("");
  const [selectedSample, setSelectedSample] = useState<string>("fastapi_users_app");
  const [claimedSkills, setClaimedSkills] = useState<string[]>([
    "SQLAlchemy sessions",
    "FastAPI routing",
    "Redis caching",
  ]);
  const [customSkill, setCustomSkill] = useState("");
  const [mode, setMode] = useState<SessionMode>("local_ollama");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listSamples().then(setSamples).catch(() => setSamples([]));
    api
      .health()
      .then((h) => {
        setHealth(h);
        setMode(h.default_mode);
      })
      .catch(() => setHealth(null));
  }, []);

  function toggleSkill(skill: string) {
    setError(null);
    if (claimedSkills.includes(skill)) {
      setClaimedSkills(claimedSkills.filter((s) => s !== skill));
      return;
    }
    if (claimedSkills.length >= 3) {
      setError("Select up to 3 claimed skills per session.");
      return;
    }
    setClaimedSkills([...claimedSkills, skill]);
  }

  function addCustomSkill() {
    const trimmed = customSkill.trim();
    if (!trimmed) return;
    if (claimedSkills.includes(trimmed)) {
      setCustomSkill("");
      return;
    }
    if (claimedSkills.length >= 3) {
      setError("Select up to 3 claimed skills per session.");
      return;
    }
    setClaimedSkills([...claimedSkills, trimmed]);
    setCustomSkill("");
  }

  function selectSample(sample: SampleRepoInfo) {
    setSelectedSample(sample.sample_id);
    setGithubUrl("");
    setClaimedSkills(sample.suggested_skills.slice(0, 3));
    setError(null);
  }

  async function handleStart(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (claimedSkills.length === 0) {
      setError("Choose at least 1 claimed skill to assess.");
      return;
    }
    if (!githubUrl.trim() && !selectedSample) {
      setError("Paste a public GitHub URL or choose a built-in sample repo.");
      return;
    }

    setLoading(true);
    try {
      const ingestPayload = githubUrl.trim()
        ? { github_url: githubUrl.trim() }
        : { sample_id: selectedSample };
      const ingested = await api.ingestRepo(ingestPayload);
      const session = await api.createSession({
        repo_id: ingested.repo_id,
        claimed_skills: claimedSkills,
        mode,
      });
      if (session.total_questions === 0) {
        router.push(`/report/${session.id}`);
      } else {
        router.push(`/session/${session.id}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start session.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col justify-between px-6 py-10">
      <div>
        {/* Header */}
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E4E4E7] pb-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[#09090B] text-white">
              <Code2 className="h-4 w-4 text-[#059669]" />
            </div>
            <div>
              <span className="text-base font-semibold tracking-tight text-[#09090B]">
                SkillProof
              </span>
              <span className="ml-2 rounded border border-[#E4E4E7] bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#64748B]">
                Team ShunyaTech · Build Setu 2026
              </span>
            </div>
          </div>
          <PrivacyBanner mode={mode} provider={health?.provider} compact />
        </header>

        {/* Hero */}
        <section className="py-10">
          <ProgressStepper activeStep="MAP" />
          <h1 className="mt-6 max-w-3xl text-4xl font-semibold tracking-tight text-[#09090B] sm:text-5xl">
            We plant a bug in your code.{" "}
            <span className="text-[#059669]">Can you find it?</span>
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-relaxed text-[#64748B]">
            Repository-aware code-defense practice and mentor-assisted review.
            Static Python AST indexing only — zero repository code execution —
            exact line-cited feedback, deterministic bug verification, and a
            two-axis report.
          </p>
        </section>

        {/* Setup Card */}
        <form
          onSubmit={handleStart}
          className="space-y-6 rounded-xl border border-[#E4E4E7] bg-white p-6 shadow-sm sm:p-8"
        >
          {/* Step 1: Repo source */}
          <div className="space-y-3">
            <label className="flex items-center gap-2 font-mono text-xs font-medium uppercase tracking-wider text-[#64748B]">
              <GitBranch className="h-3.5 w-3.5" />
              1. Repository Source (Python MVP)
            </label>
            <input
              type="url"
              value={githubUrl}
              onChange={(e) => {
                setGithubUrl(e.target.value);
                if (e.target.value.trim()) setSelectedSample("");
              }}
              placeholder="https://github.com/owner/public-python-repo"
              className="w-full rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] px-4 py-2.5 font-mono text-sm text-[#09090B] placeholder:text-zinc-400 focus:border-[#09090B] focus:bg-white focus:outline-none"
            />
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="text-xs text-[#64748B]">Or use an offline sample:</span>
              {samples.map((sample) => {
                const active = !githubUrl.trim() && selectedSample === sample.sample_id;
                return (
                  <button
                    key={sample.sample_id}
                    type="button"
                    onClick={() => selectSample(sample)}
                    className={`rounded-md border px-3 py-1.5 font-mono text-xs transition-colors ${
                      active
                        ? "border-[#09090B] bg-[#09090B] text-white"
                        : "border-[#E4E4E7] bg-[#FAFAFA] text-[#09090B] hover:border-zinc-400"
                    }`}
                  >
                    {sample.sample_id}
                    <span className="ml-1.5 opacity-60">({sample.file_count} .py)</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Step 2: Claimed Skills */}
          <div className="space-y-3 border-t border-[#E4E4E7] pt-6">
            <div className="flex items-center justify-between">
              <label className="font-mono text-xs font-medium uppercase tracking-wider text-[#64748B]">
                2. Claimed Skills (Up to 3)
              </label>
              <span className="font-mono text-xs text-[#64748B]">
                {claimedSkills.length}/3 selected
              </span>
            </div>

            <div className="flex flex-wrap gap-2">
              {PRESET_SKILLS.map((skill) => {
                const active = claimedSkills.includes(skill);
                return (
                  <button
                    key={skill}
                    type="button"
                    onClick={() => toggleSkill(skill)}
                    className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                      active
                        ? "border-[#059669] bg-emerald-50 text-[#059669]"
                        : "border-[#E4E4E7] bg-white text-zinc-700 hover:border-zinc-400"
                    }`}
                  >
                    {skill}
                  </button>
                );
              })}
            </div>

            <div className="flex gap-2 pt-1">
              <input
                type="text"
                value={customSkill}
                onChange={(e) => setCustomSkill(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addCustomSkill();
                  }
                }}
                placeholder="Add custom skill..."
                className="flex-1 rounded-md border border-[#E4E4E7] bg-[#FAFAFA] px-3 py-1.5 text-xs focus:border-[#09090B] focus:bg-white focus:outline-none"
              />
              <button
                type="button"
                onClick={addCustomSkill}
                className="inline-flex items-center gap-1 rounded-md border border-[#E4E4E7] bg-white px-3 py-1.5 text-xs font-medium hover:bg-[#FAFAFA]"
              >
                <Plus className="h-3.5 w-3.5" />
                Add
              </button>
            </div>

            {claimedSkills.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {claimedSkills.map((skill) => (
                  <span
                    key={skill}
                    className="inline-flex items-center gap-1.5 rounded bg-[#09090B] px-2.5 py-1 text-xs text-white"
                  >
                    {skill}
                    <button
                      type="button"
                      onClick={() => toggleSkill(skill)}
                      aria-label={`Remove ${skill}`}
                      className="text-zinc-400 hover:text-white"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Step 3: Privacy Mode */}
          <div className="space-y-3 border-t border-[#E4E4E7] pt-6">
            <label className="font-mono text-xs font-medium uppercase tracking-wider text-[#64748B]">
              3. Privacy & Inference Mode
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <button
                type="button"
                onClick={() => setMode("local_ollama")}
                className={`rounded-lg border p-4 text-left transition-colors ${
                  mode === "local_ollama"
                    ? "border-[#059669] bg-emerald-50/40"
                    : "border-[#E4E4E7] bg-white hover:border-zinc-400"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-[#09090B]">
                    Local Mode (Ollama)
                  </span>
                  <span className="font-mono text-[10px] uppercase text-[#059669]">
                    On-device
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  Code never leaves your device. Uses local Qwen3-4B via Ollama
                  (or offline deterministic mock when configured).
                </p>
              </button>

              <button
                type="button"
                onClick={() => setMode("api")}
                className={`rounded-lg border p-4 text-left transition-colors ${
                  mode === "api"
                    ? "border-[#D97706] bg-amber-50/40"
                    : "border-[#E4E4E7] bg-white hover:border-zinc-400"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-[#09090B]">
                    API Mode (Disclosed)
                  </span>
                  <span className="font-mono text-[10px] uppercase text-[#D97706]">
                    External
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  Disclosed: selected code snippets and answers are sent to the
                  configured OpenAI-compatible endpoint.
                </p>
              </button>
            </div>
          </div>

          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-[#991B1B]">
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[#E4E4E7] pt-6">
            <span className="font-mono text-[11px] text-[#64748B]">
              Zero repo code execution · Static AST only
            </span>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg bg-[#059669] px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-emerald-700 disabled:opacity-60"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Indexing AST...
                </>
              ) : (
                <>
                  Start Assessment
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </div>
        </form>
      </div>

      {/* Honest Disclaimer Footer */}
      <footer className="mt-10 border-t border-[#E4E4E7] pt-5 text-center text-xs text-[#64748B]">
        A conversation aid for human reviewers. SkillProof is practice and
        mentor-assisted review — it does not serve as proctoring, proof of
        authorship, or a replacement for a live technical interview.
      </footer>
    </main>
  );
}
