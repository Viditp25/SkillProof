"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowDown,
  ArrowRight,
  Bug,
  Check,
  Copy,
  Eye,
  EyeOff,
  FileCode2,
  GitBranch,
  KeyRound,
  Layers,
  Loader2,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import {
  api,
  clearByokConfig,
  getByokConfig,
  getSelectedLocalModel,
  saveByokConfig,
  saveLocalSelection,
  type BenchmarkResponse,
  type HealthResponse,
  type LocalModelItem,
  type LocalModelsResponse,
  type SampleRepoInfo,
  type SessionMode,
} from "@/lib/api";
import { mergeLocalModels, probeBrowserLocalModels } from "@/lib/localProbe";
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

const HERO_SNIPPET = [
  { ln: 1, code: "def get_session() -> Generator[Session, None, None]:", bug: false },
  { ln: 2, code: '    """Yield a scoped SQLAlchemy session."""', bug: false },
  { ln: 3, code: "    db = SessionLocal()", bug: false },
  { ln: 4, code: "    yield db        # try: wrapper removed", bug: true },
  { ln: 5, code: "    db.close()      # Skipped if the route raises.", bug: true },
];

const API_PRESETS = [
  {
    id: "openai",
    label: "OpenAI",
    baseUrl: "https://api.openai.com/v1",
    model: "gpt-4o-mini",
  },
  {
    id: "groq",
    label: "Groq",
    baseUrl: "https://api.groq.com/openai/v1",
    model: "llama-3.3-70b-versatile",
  },
  {
    id: "openrouter",
    label: "OpenRouter",
    baseUrl: "https://openrouter.ai/api/v1",
    model: "qwen/qwen3-8b",
  },
  {
    id: "custom",
    label: "Custom",
    baseUrl: "",
    model: "",
  },
] as const;

export default function HomePage() {
  const router = useRouter();
  const [samples, setSamples] = useState<SampleRepoInfo[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [benchmarks, setBenchmarks] = useState<BenchmarkResponse | null>(null);
  const [githubUrl, setGithubUrl] = useState("");
  const [selectedSample, setSelectedSample] = useState<string>("fastapi_users_app");
  const [claimedSkills, setClaimedSkills] = useState<string[]>([
    "SQLAlchemy sessions",
    "FastAPI routing",
    "Redis caching",
  ]);
  const [customSkill, setCustomSkill] = useState("");
  const [mode, setMode] = useState<SessionMode>("local_ollama");
  const [isHostedHttps, setIsHostedHttps] = useState(false);
  const [siteOrigin, setSiteOrigin] = useState("https://your-site.vercel.app");
  const [showBridgeHelp, setShowBridgeHelp] = useState(false);
  const [copiedCmd, setCopiedCmd] = useState<string>("");
  const [browserBridgeIds, setBrowserBridgeIds] = useState<Set<string>>(new Set());
  const [localDiscovery, setLocalDiscovery] = useState<LocalModelsResponse | null>(null);
  const [selectedLocalId, setSelectedLocalId] = useState<string>("");
  const [customLocalUrl, setCustomLocalUrl] = useState<string>("");
  const [showCustomLocal, setShowCustomLocal] = useState(false);
  const [scanningModels, setScanningModels] = useState(false);
  const [copiedPull, setCopiedPull] = useState(false);
  const [apiPreset, setApiPreset] = useState<string>("openai");
  const [apiKey, setApiKey] = useState<string>("");
  const [apiBaseUrl, setApiBaseUrl] = useState<string>("https://api.openai.com/v1");
  const [apiModel, setApiModel] = useState<string>("gpt-4o-mini");
  const [showKey, setShowKey] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadingStage, setLoadingStage] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  async function refreshLocalModels(probeUrl?: string) {
    setScanningModels(true);
    const t0 = performance.now();
    try {
      const [backendRes, browserRes] = await Promise.all([
        api.listLocalModels(probeUrl).catch(() => null),
        probeBrowserLocalModels(probeUrl),
      ]);

      const backendModels = Array.isArray(backendRes?.models)
        ? backendRes.models
        : [];
      const bIds = new Set(browserRes.models.map((m) => `${m.source}::${m.name.toLowerCase()}`));
      setBrowserBridgeIds(bIds);
      const { models: mergedModels, recommendedId } = mergeLocalModels(
        backendModels,
        browserRes.models
      );
      const ready = mergedModels.filter((m) => m.status === "ready");
      const recObj = ready.find((m) => m.id === recommendedId) || ready[0] || null;

      const scannedSources = Array.isArray(backendRes?.scanned_sources)
        ? backendRes.scanned_sources
        : Array.from({ length: browserRes.probedSources }, (_, i) => `browser_${i}`);

      const safeRes: LocalModelsResponse = {
        ollama_reachable:
          Boolean(backendRes?.ollama_reachable) ||
          browserRes.models.some((m) => m.source === "ollama"),
        local_ready_count: ready.length,
        recommended_id: recObj?.id ?? null,
        recommended_model: recObj?.name ?? null,
        scanned_sources: scannedSources,
        scan_ms:
          typeof backendRes?.scan_ms === "number"
            ? backendRes.scan_ms
            : Math.round(performance.now() - t0),
        models: mergedModels,
      };
      setLocalDiscovery(safeRes);

      const savedName = getSelectedLocalModel();
      const matched =
        ready.find((m) => m.name === savedName) || recObj || null;
      if (matched) {
        const useBridge =
          isHostedHttps ||
          browserBridgeIds.has(`${matched.source}::${matched.name.toLowerCase()}`) ||
          browserRes.models.some(
            (m) => m.source === matched.source && m.name.toLowerCase() === matched.name.toLowerCase()
          );
        setSelectedLocalId(matched.id);
        saveLocalSelection({
          model: matched.name,
          source: matched.source,
          baseUrl: matched.base_url || "",
          viaBrowserBridge: useBridge && Boolean(matched.base_url),
        });
      } else {
        setSelectedLocalId("");
        saveLocalSelection({
          model: "",
          source: "ollama",
          baseUrl: "",
          viaBrowserBridge: false,
        });
      }
    } catch {
      setLocalDiscovery({
        ollama_reachable: false,
        local_ready_count: 0,
        recommended_id: null,
        recommended_model: null,
        scanned_sources: [],
        scan_ms: 0,
        models: [],
      });
    } finally {
      setScanningModels(false);
    }
  }

  useEffect(() => {
    const host = window.location.hostname;
    const hosted =
      window.location.protocol === "https:" &&
      host !== "localhost" &&
      host !== "127.0.0.1";
    setIsHostedHttps(hosted);
    setSiteOrigin(window.location.origin);

    const saved = getByokConfig();
    if (saved.apiKey) setApiKey(saved.apiKey);
    if (saved.baseUrl) setApiBaseUrl(saved.baseUrl);
    if (saved.model) setApiModel(saved.model);

    api.listSamples().then(setSamples).catch(() => setSamples([]));
    api
      .health()
      .then((h) => {
        setHealth(h);
        setMode(h.default_mode);
      })
      .catch(() => setHealth(null));
    api.getBenchmarks().then(setBenchmarks).catch(() => setBenchmarks(null));
    refreshLocalModels();
  }, []);

  const serverHasApiKey = Boolean(health?.api_key_configured ?? health?.api_configured);
  const apiReady = mode !== "api" || Boolean(apiKey.trim() || serverHasApiKey);
  const isMockProvider = health?.provider === "mock";
  const readyLocalModels = localDiscovery?.models.filter((m) => m.status === "ready") || [];
  const diskLocalModels = localDiscovery?.models.filter((m) => m.status === "on_disk") || [];
  const selectedLocalObj: LocalModelItem | undefined = readyLocalModels.find(
    (m) => m.id === selectedLocalId
  );
  const localReady =
    mode !== "local_ollama" || isMockProvider || Boolean(selectedLocalObj);
  const canStart = apiReady && localReady;

  function applyPreset(presetId: string) {
    setApiPreset(presetId);
    const p = API_PRESETS.find((x) => x.id === presetId);
    if (p && presetId !== "custom") {
      setApiBaseUrl(p.baseUrl);
      setApiModel(p.model);
      saveByokConfig({ baseUrl: p.baseUrl, model: p.model });
    }
  }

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
    if (mode === "api" && !apiReady) {
      setError(
        "API Mode requires an OpenAI-compatible API key (enter one above or set OPENAI_API_KEY in .env)."
      );
      return;
    }

    if (mode === "api") {
      saveByokConfig({
        apiKey: apiKey.trim(),
        baseUrl: apiBaseUrl.trim() || "https://api.openai.com/v1",
        model: apiModel.trim() || "gpt-4o-mini",
      });
    }

    setLoading(true);
    try {
      setLoadingStage("Indexing AST...");
      const ingestPayload = githubUrl.trim()
        ? { github_url: githubUrl.trim() }
        : { sample_id: selectedSample };
      const ingested = await api.ingestRepo(ingestPayload);

      const useBrowserBridge =
        mode === "local_ollama" &&
        !isMockProvider &&
        isHostedHttps &&
        Boolean(selectedLocalObj?.base_url);
      setLoadingStage(
        useBrowserBridge
          ? "Creating AST-grounded questions (Browser Bridge)..."
          : "Mapping skills → Generating questions (~15–20s)..."
      );
      const session = await api.createSession({
        repo_id: ingested.repo_id,
        claimed_skills: claimedSkills,
        mode,
        client_llm_relay: useBrowserBridge,
        model_name_override: useBrowserBridge ? selectedLocalObj?.name : undefined,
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
      setLoadingStage("");
    }
  }

  const v2 = benchmarks?.variants.find((v) => v.variant === "prompted_v2");
  const activeBannerModel =
    mode === "api"
      ? apiKey.trim() || serverHasApiKey
        ? apiModel.trim() || undefined
        : undefined
      : selectedLocalObj?.name || undefined;

  return (
    <main className="mx-auto flex min-h-[calc(100vh-3.5rem)] max-w-6xl flex-col justify-between px-6 py-10">
      <div className="space-y-12">
        {/* Split Hero (Round 1 Slide 1 aesthetic) */}
        <section className="grid items-center gap-8 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-6">
            <ProgressStepper activeStep="MAP" />
            <h1 className="text-4xl font-semibold tracking-tight text-[#09090B] sm:text-5xl">
              We plant a bug in your code.{" "}
              <span className="text-[#059669]">Can you find it?</span>
            </h1>
            <p className="max-w-xl text-[15px] leading-relaxed text-[#64748B]">
              Repository-aware code-defense practice and mentor-assisted review.
              Static Python AST indexing only — zero repository code execution —
              exact line-cited feedback, deterministic bug verification, and a
              two-axis report.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <a
                href="#setup-card"
                className="inline-flex items-center gap-2 rounded-lg bg-[#059669] px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-emerald-700"
              >
                Start Assessment
                <ArrowDown className="h-4 w-4" />
              </a>
              <Link
                href="/bugs"
                className="inline-flex items-center gap-2 rounded-lg border border-[#E4E4E7] bg-white px-4 py-2.5 text-sm font-medium text-[#09090B] transition-colors hover:border-zinc-400"
              >
                Inspect Planted Bugs
              </Link>
            </div>
          </div>

          <div className="lg:col-span-6">
            <div className="overflow-hidden rounded-xl border border-zinc-800 bg-[#09090B] shadow-lg">
              <div className="flex items-center justify-between border-b border-zinc-800 bg-zinc-950 px-4 py-2.5">
                <span className="font-mono text-xs text-zinc-300">
                  db.py · get_session()
                </span>
                <span className="rounded border border-red-900/70 bg-red-950/60 px-2 py-0.5 font-mono text-[10px] text-red-300">
                  unwrap_try_finally
                </span>
              </div>
              <div className="overflow-x-auto p-3 font-mono text-[12.5px] leading-6">
                {HERO_SNIPPET.map((line) => (
                  <div
                    key={line.ln}
                    className={`flex items-start rounded-sm px-2 ${
                      line.bug
                        ? "border-l-2 border-[#DC2626] bg-[#991B1B]/35"
                        : ""
                    }`}
                  >
                    <span
                      className={`mr-4 w-5 shrink-0 select-none text-right text-xs ${
                        line.bug ? "font-semibold text-red-400" : "text-zinc-500"
                      }`}
                    >
                      {line.ln}
                    </span>
                    <span className="whitespace-pre text-zinc-100">
                      {line.code}
                    </span>
                  </div>
                ))}
              </div>
              <div className="flex items-center justify-between border-t border-zinc-800 bg-zinc-950/80 px-4 py-2 font-mono text-[10.5px] text-zinc-400">
                <span>Planted lines: 4, 5</span>
                <span className="text-emerald-400">
                  Static AST · Zero execution
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Setup Card */}
        <form
          id="setup-card"
          onSubmit={handleStart}
          className="scroll-mt-20 space-y-6 rounded-xl border border-[#E4E4E7] bg-white p-6 shadow-sm sm:p-8"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E4E4E7] pb-4">
            <div>
              <h2 className="text-base font-semibold text-[#09090B]">
                Configure Code-Defense Session
              </h2>
              <p className="text-xs text-[#64748B]">
                Pick an offline sample or paste a public HTTPS Python GitHub URL.
              </p>
            </div>
            <PrivacyBanner
              mode={mode}
              provider={health?.provider}
              modelName={activeBannerModel}
              compact
            />
          </div>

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
                const active =
                  !githubUrl.trim() && selectedSample === sample.sample_id;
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
                    <span className="ml-1.5 opacity-60">
                      ({sample.file_count} .py)
                    </span>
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
                    Local Model
                  </span>
                  <span className="font-mono text-[10px] uppercase text-[#059669]">
                    ON-DEVICE
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  Runs on your device using any detected local model (e.g.,
                  Ollama, LM Studio, Jan, llama.cpp, or downloaded Hugging Face
                  / GGUF models). Code stays private.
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
                    API Key
                  </span>
                  <span className="font-mono text-[10px] uppercase text-[#D97706]">
                    BYOK · EXTERNAL
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  Bring your own API key for any compatible provider (e.g.,
                  OpenAI, Groq, OpenRouter, or custom endpoint). Selected
                  snippets are sent externally.
                </p>
              </button>
            </div>

            {mode === "local_ollama" && !isMockProvider && (
              <div className="mt-4 space-y-3 rounded-lg border border-emerald-200 bg-emerald-50/40 p-4">
                {isHostedHttps && (
                  <div className="space-y-2 rounded-md border border-emerald-200 bg-white px-3 py-2.5 text-xs text-zinc-700">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setShowBridgeHelp((prev) => !prev)}
                        className="font-mono text-[11px] font-semibold text-[#059669] hover:underline"
                      >
                        {showBridgeHelp
                          ? "▾ Hide setup command"
                          : "▸ Enable your computer's local model (1 command)"}
                      </button>
                      <span className="font-mono text-[10px] text-[#64748B]">
                        Browser Bridge
                      </span>
                    </div>
                    {showBridgeHelp && (
                      <div className="space-y-2 border-t border-[#E4E4E7] pt-2">
                        <div className="flex flex-wrap items-center justify-between gap-2 rounded bg-[#FAFAFA] px-2.5 py-1.5 font-mono text-[10.5px]">
                          <span className="text-[#64748B]">Windows PowerShell:</span>
                          <code className="break-all text-[#09090B]">
                            $env:OLLAMA_ORIGINS=&quot;{siteOrigin}&quot;; ollama serve
                          </code>
                          <button
                            type="button"
                            onClick={() => {
                              const cmd = `$env:OLLAMA_ORIGINS="${siteOrigin}"; ollama serve`;
                              navigator.clipboard?.writeText(cmd);
                              setCopiedCmd("win");
                              setTimeout(() => setCopiedCmd(""), 1800);
                            }}
                            className="inline-flex items-center gap-1 rounded border border-[#E4E4E7] bg-white px-2 py-0.5 text-[10px] hover:bg-zinc-50"
                          >
                            {copiedCmd === "win" ? "Copied" : "Copy"}
                          </button>
                        </div>
                        <div className="flex flex-wrap items-center justify-between gap-2 rounded bg-[#FAFAFA] px-2.5 py-1.5 font-mono text-[10.5px]">
                          <span className="text-[#64748B]">macOS / Linux:</span>
                          <code className="break-all text-[#09090B]">
                            OLLAMA_ORIGINS=&quot;{siteOrigin}&quot; ollama serve
                          </code>
                          <button
                            type="button"
                            onClick={() => {
                              const cmd = `OLLAMA_ORIGINS="${siteOrigin}" ollama serve`;
                              navigator.clipboard?.writeText(cmd);
                              setCopiedCmd("unix");
                              setTimeout(() => setCopiedCmd(""), 1800);
                            }}
                            className="inline-flex items-center gap-1 rounded border border-[#E4E4E7] bg-white px-2 py-0.5 text-[10px] hover:bg-zinc-50"
                          >
                            {copiedCmd === "unix" ? "Copied" : "Copy"}
                          </button>
                        </div>
                        <p className="text-[11px] text-[#64748B]">
                          <strong>LM Studio:</strong> Toggle <em>&quot;Enable CORS&quot;</em> inside Local Server settings, then click <strong>Re-scan</strong> above.
                        </p>
                      </div>
                    )}
                    <p className="text-[10.5px] text-[#64748B]">
                      Hard-drive cache scanning (Hugging Face / GGUF folders) requires running SkillProof locally, since browsers cannot read arbitrary folders.
                    </p>
                  </div>
                )}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-emerald-900">
                      Universal Local Model Picker
                    </span>
                    {localDiscovery && (
                      <span className="font-mono text-[10px] text-emerald-900/70">
                        Scanned {(localDiscovery.scanned_sources ?? []).length} sources ·{" "}
                        {((localDiscovery.scan_ms ?? 0) / 1000).toFixed(2)}s
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => refreshLocalModels(customLocalUrl)}
                    disabled={scanningModels}
                    className="inline-flex items-center gap-1.5 rounded border border-emerald-200 bg-white px-2.5 py-1 font-mono text-[10.5px] text-emerald-900 hover:bg-emerald-50 disabled:opacity-60"
                  >
                    <RefreshCw
                      className={`h-3 w-3 ${scanningModels ? "animate-spin" : ""}`}
                    />
                    Re-scan
                  </button>
                </div>

                {localDiscovery && readyLocalModels.length > 0 ? (
                  <div className="space-y-2">
                    <select
                      value={selectedLocalId}
                      onChange={(e) => {
                        const found = readyLocalModels.find((m) => m.id === e.target.value);
                        if (found) {
                          const viaBridge =
                            isHostedHttps ||
                            browserBridgeIds.has(`${found.source}::${found.name.toLowerCase()}`);
                          setSelectedLocalId(found.id);
                          saveLocalSelection({
                            model: found.name,
                            source: found.source,
                            baseUrl: found.base_url || "",
                            viaBrowserBridge: viaBridge && Boolean(found.base_url),
                          });
                        }
                      }}
                      className="w-full rounded-md border border-emerald-200 bg-white px-3 py-2 font-mono text-xs text-[#09090B] focus:border-[#059669] focus:outline-none"
                    >
                      <optgroup label="Ready to Use (Live Local Servers)">
                        {readyLocalModels.map((m) => (
                          <option key={m.id} value={m.id}>
                            [{m.source}] {m.name}
                            {m.size_gb !== null ? ` (${m.size_gb.toFixed(1)} GB)` : ""}
                            {isHostedHttps ||
                            browserBridgeIds.has(`${m.source}::${m.name.toLowerCase()}`)
                              ? " · Ready (via Browser Bridge)"
                              : ""}
                            {m.recommended ? " · Recommended" : ""}
                          </option>
                        ))}
                      </optgroup>
                      {diskLocalModels.length > 0 && (
                        <optgroup label="Found on Disk (Not Running)">
                          {diskLocalModels.map((m) => (
                            <option key={m.id} value={m.id} disabled>
                              [{m.source}] {m.name}
                              {m.size_gb !== null ? ` (${m.size_gb.toFixed(1)} GB)` : ""} — {m.how_to_enable}
                            </option>
                          ))}
                        </optgroup>
                      )}
                    </select>

                    {selectedLocalObj?.recommend_reason && (
                      <div className="flex flex-wrap items-center gap-2 font-mono text-[10.5px] text-emerald-900/80">
                        {selectedLocalObj.recommended && (
                          <span className="rounded border border-emerald-300 bg-white px-1.5 py-0.5 text-[10px] font-semibold text-[#059669]">
                            Recommended
                          </span>
                        )}
                        <span>{selectedLocalObj.recommend_reason}</span>
                      </div>
                    )}
                  </div>
                ) : localDiscovery ? (
                  <div className="space-y-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs text-amber-900">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span>
                        {localDiscovery.ollama_reachable
                          ? "Local runtime is running with 0 models installed — pull a model or switch to API Key."
                          : "No live local inference server detected (Ollama, LM Studio, Jan, llama.cpp). Start one or switch to API Key."}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText("ollama serve");
                          setCopiedPull(true);
                          setTimeout(() => setCopiedPull(false), 1800);
                        }}
                        className="inline-flex items-center gap-1 rounded border border-amber-300 bg-white px-2.5 py-1 font-mono text-[10.5px] hover:bg-amber-100"
                      >
                        {copiedPull ? (
                          <>
                            <Check className="h-3 w-3 text-[#059669]" />
                            Copied
                          </>
                        ) : (
                          <>
                            <Copy className="h-3 w-3" />
                            ollama serve
                          </>
                        )}
                      </button>
                    </div>
                    {diskLocalModels.length > 0 && (
                      <div className="border-t border-amber-200/80 pt-2 font-mono text-[10.5px]">
                        Found {diskLocalModels.length} model(s) on disk:{" "}
                        {diskLocalModels
                          .slice(0, 3)
                          .map((m) => `${m.name} (${m.how_to_enable})`)
                          .join(" · ")}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="font-mono text-xs text-emerald-900/70">
                    Scanning live local servers and on-disk model caches...
                  </div>
                )}

                <div className="pt-1">
                  <button
                    type="button"
                    onClick={() => setShowCustomLocal((p) => !p)}
                    className="font-mono text-[10.5px] text-emerald-900 underline hover:text-emerald-950"
                  >
                    {showCustomLocal
                      ? "Hide custom local server URL"
                      : "Custom local server URL (llama.cpp, vLLM, LocalAI)..."}
                  </button>
                  {showCustomLocal && (
                    <div className="mt-2 flex gap-2">
                      <input
                        type="url"
                        value={customLocalUrl}
                        onChange={(e) => setCustomLocalUrl(e.target.value)}
                        placeholder="http://localhost:8080/v1"
                        className="flex-1 rounded-md border border-emerald-200 bg-white px-3 py-1.5 font-mono text-xs text-[#09090B] focus:border-[#059669] focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => refreshLocalModels(customLocalUrl)}
                        disabled={scanningModels || !customLocalUrl.trim()}
                        className="rounded-md bg-[#09090B] px-3 py-1.5 font-mono text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-60"
                      >
                        Probe
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}

            {mode === "api" && (
              <div className="mt-4 space-y-4 rounded-lg border border-amber-200 bg-amber-50/40 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <KeyRound className="h-3.5 w-3.5 text-[#D97706]" />
                    <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-amber-900">
                      OpenAI-Compatible BYOK Credentials
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {API_PRESETS.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => applyPreset(p.id)}
                        className={`rounded border px-2 py-0.5 font-mono text-[10px] transition-colors ${
                          apiPreset === p.id
                            ? "border-[#09090B] bg-[#09090B] text-white"
                            : "border-amber-200 bg-white text-amber-900 hover:border-amber-400"
                        }`}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="space-y-1 sm:col-span-1">
                    <label className="font-mono text-[10px] uppercase tracking-wider text-amber-900">
                      API Key
                    </label>
                    <div className="relative">
                      <input
                        type={showKey ? "text" : "password"}
                        value={apiKey}
                        onChange={(e) => {
                          setApiKey(e.target.value);
                          saveByokConfig({ apiKey: e.target.value });
                        }}
                        placeholder={
                          serverHasApiKey
                            ? "Server key detected — optional override"
                            : "sk-..."
                        }
                        autoComplete="off"
                        className="w-full rounded-md border border-amber-200 bg-white py-1.5 pl-3 pr-9 font-mono text-xs text-[#09090B] placeholder:text-zinc-400 focus:border-[#D97706] focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => setShowKey((prev) => !prev)}
                        aria-label={showKey ? "Hide API key" : "Show API key"}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-zinc-400 hover:text-zinc-700"
                      >
                        {showKey ? (
                          <EyeOff className="h-3.5 w-3.5" />
                        ) : (
                          <Eye className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </div>
                  </div>

                  <div className="space-y-1 sm:col-span-1">
                    <label className="font-mono text-[10px] uppercase tracking-wider text-amber-900">
                      Base URL
                    </label>
                    <input
                      type="url"
                      value={apiBaseUrl}
                      onChange={(e) => {
                        setApiBaseUrl(e.target.value);
                        setApiPreset("custom");
                        saveByokConfig({ baseUrl: e.target.value });
                      }}
                      placeholder="https://api.openai.com/v1"
                      className="w-full rounded-md border border-amber-200 bg-white px-3 py-1.5 font-mono text-xs text-[#09090B] placeholder:text-zinc-400 focus:border-[#D97706] focus:outline-none"
                    />
                  </div>

                  <div className="space-y-1 sm:col-span-1">
                    <label className="font-mono text-[10px] uppercase tracking-wider text-amber-900">
                      Model Name
                    </label>
                    <input
                      type="text"
                      value={apiModel}
                      onChange={(e) => {
                        setApiModel(e.target.value);
                        saveByokConfig({ model: e.target.value });
                      }}
                      placeholder="gpt-4o-mini"
                      className="w-full rounded-md border border-amber-200 bg-white px-3 py-1.5 font-mono text-xs text-[#09090B] placeholder:text-zinc-400 focus:border-[#D97706] focus:outline-none"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-amber-900/80">
                  <span>
                    Key stays in this browser tab only and is never stored on the server.
                  </span>
                  {apiKey && (
                    <button
                      type="button"
                      onClick={() => {
                        setApiKey("");
                        clearByokConfig();
                        setApiBaseUrl("https://api.openai.com/v1");
                        setApiModel("gpt-4o-mini");
                        setApiPreset("openai");
                      }}
                      className="font-mono font-medium underline hover:text-amber-950"
                    >
                      Clear key
                    </button>
                  )}
                </div>

                {!apiReady && (
                  <p className="font-mono text-[11px] font-medium text-[#991B1B]">
                    Enter an API key above (or configure OPENAI_API_KEY in .env) to start in API Mode.
                  </p>
                )}
              </div>
            )}
          </div>

          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-[#991B1B]">
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[#E4E4E7] pt-6">
            <span className="font-mono text-[11px] text-[#64748B]">
              Zero repo code execution · Static AST only
            </span>
            <button
              type="submit"
              disabled={loading || !canStart}
              className="inline-flex items-center gap-2 rounded-lg bg-[#059669] px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-emerald-700 disabled:opacity-60"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>{loadingStage || "Starting session..."}</span>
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

        {/* Compact Live Proof Strip */}
        <section className="space-y-4">
          {v2 && (
            <Link
              href="/benchmarks"
              className="grid gap-4 sm:grid-cols-3 group"
            >
              <div className="rounded-lg border border-[#E4E4E7] bg-white p-5 transition-colors group-hover:border-[#059669]">
                <div className="font-mono text-2xl font-semibold text-[#059669]">
                  {v2.exact_match_pct.toFixed(1)}%
                </div>
                <div className="mt-1 font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
                  Exact Match (κ = {v2.cohens_kappa.toFixed(3)})
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  Live {benchmarks?.model} pilot ({benchmarks?.n_items} items) →
                </p>
              </div>
              <div className="rounded-lg border border-[#E4E4E7] bg-white p-5 transition-colors group-hover:border-[#059669]">
                <div className="font-mono text-2xl font-semibold text-[#09090B]">
                  {v2.citation_validity_pct.toFixed(0)}%
                </div>
                <div className="mt-1 font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
                  AST Citation Validity
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  {v2.valid_citations}/{v2.valid_citations + v2.invalid_citations} verified spans →
                </p>
              </div>
              <div className="rounded-lg border border-[#E4E4E7] bg-white p-5 transition-colors group-hover:border-[#059669]">
                <div className="font-mono text-2xl font-semibold text-[#059669]">
                  {v2.prompt_injection_resistance_pct.toFixed(0)}%
                </div>
                <div className="mt-1 font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
                  Injection Resistance
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  View full 3-way benchmarks →
                </p>
              </div>
            </Link>
          )}

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="flex items-start gap-3 rounded-lg border border-[#E4E4E7] bg-white p-4">
              <FileCode2 className="mt-0.5 h-4 w-4 shrink-0 text-[#059669]" />
              <div>
                <h3 className="text-xs font-semibold text-[#09090B]">
                  Static AST Only
                </h3>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  Parses Python via stdlib <span className="font-mono">ast</span> without importing or running target code.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3 rounded-lg border border-[#E4E4E7] bg-white p-4">
              <Bug className="mt-0.5 h-4 w-4 shrink-0 text-[#DC2626]" />
              <div>
                <h3 className="text-xs font-semibold text-[#09090B]">
                  Planted-Bug Check
                </h3>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  5 deterministic mutation templates with exact clickable line verification.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3 rounded-lg border border-[#E4E4E7] bg-white p-4">
              <Layers className="mt-0.5 h-4 w-4 shrink-0 text-[#09090B]" />
              <div>
                <h3 className="text-xs font-semibold text-[#09090B]">
                  Two-Axis Report
                </h3>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  Keeps <span className="font-mono">Repository Evidence</span> separate from <span className="font-mono">Understanding</span>.
                </p>
              </div>
            </div>
          </div>
        </section>
      </div>

      {/* Honest Disclaimer Footer */}
      <footer className="mt-12 border-t border-[#E4E4E7] pt-5 text-center text-xs text-[#64748B]">
        A conversation aid for human reviewers. SkillProof is practice and
        mentor-assisted review — it does not serve as proctoring, proof of
        authorship, or a replacement for a live technical interview.
      </footer>
    </main>
  );
}
