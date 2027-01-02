import type { LocalModelItem, LocalModelSource } from "@/lib/api";

interface ProbeTarget {
  source: LocalModelSource;
  url: string;
  baseUrl: string;
  label: string;
  kind: "ollama" | "openai";
}

const DEFAULT_BROWSER_TARGETS: ProbeTarget[] = [
  {
    source: "ollama",
    url: "http://localhost:11434/api/tags",
    baseUrl: "http://localhost:11434",
    label: "Ollama",
    kind: "ollama",
  },
  {
    source: "lm_studio",
    url: "http://localhost:1234/v1/models",
    baseUrl: "http://localhost:1234/v1",
    label: "LM Studio",
    kind: "openai",
  },
  {
    source: "jan",
    url: "http://localhost:1337/v1/models",
    baseUrl: "http://localhost:1337/v1",
    label: "Jan",
    kind: "openai",
  },
  {
    source: "llama_cpp",
    url: "http://localhost:8080/v1/models",
    baseUrl: "http://localhost:8080/v1",
    label: "llama.cpp",
    kind: "openai",
  },
];

async function fetchWithTimeout(url: string, timeoutMs = 1200): Promise<Response> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { signal: controller.signal, mode: "cors" });
  } finally {
    window.clearTimeout(timer);
  }
}

async function probeTarget(target: ProbeTarget): Promise<LocalModelItem[]> {
  try {
    const res = await fetchWithTimeout(target.url, 1200);
    if (!res.ok) return [];
    const data = await res.json();
    const out: LocalModelItem[] = [];

    if (target.kind === "ollama" && Array.isArray(data?.models)) {
      for (const item of data.models) {
        const name = String(item?.name || "").trim();
        if (!name) continue;
        const sizeGb =
          typeof item?.size === "number"
            ? Number((item.size / 1024 ** 3).toFixed(2))
            : null;
        out.push({
          id: `ollama::${name}`,
          name,
          source: "ollama",
          base_url: target.baseUrl,
          size_gb: sizeGb,
          status: "ready",
          path_hint: "localhost:11434",
          recommended: false,
          recommend_reason: "detected directly from your browser via Ollama",
          how_to_enable: "Ready via Ollama",
        });
      }
    } else if (target.kind === "openai" && Array.isArray(data?.data)) {
      for (const item of data.data) {
        const name = String(item?.id || "").trim();
        if (!name) continue;
        out.push({
          id: `${target.source}::${name}`,
          name,
          source: target.source,
          base_url: target.baseUrl,
          size_gb: null,
          status: "ready",
          path_hint: target.label,
          recommended: false,
          recommend_reason: `detected directly from your browser via ${target.label}`,
          how_to_enable: `Ready via ${target.label}`,
        });
      }
    }
    return out;
  } catch {
    return [];
  }
}

export async function probeBrowserLocalModels(
  customBaseUrl?: string
): Promise<{ models: LocalModelItem[]; probedSources: number }> {
  if (typeof window === "undefined") {
    return { models: [], probedSources: 0 };
  }

  const targets = [...DEFAULT_BROWSER_TARGETS];
  const trimmed = (customBaseUrl || "").trim().replace(/\/$/, "");
  if (trimmed) {
    const modelsUrl = trimmed.endsWith("/v1")
      ? `${trimmed}/models`
      : `${trimmed}/v1/models`;
    const chatBase = trimmed.endsWith("/v1") ? trimmed : `${trimmed}/v1`;
    targets.push({
      source: "local_openai",
      url: modelsUrl,
      baseUrl: chatBase,
      label: "Custom Local Server",
      kind: "openai",
    });
  }

  const results = await Promise.all(targets.map((t) => probeTarget(t)));
  return {
    models: results.flat(),
    probedSources: targets.length,
  };
}

function rankScore(m: LocalModelItem): [number, number, number] {
  const statusRank = m.status === "ready" ? 0 : 1;
  const low = m.name.toLowerCase();
  let familyRank = 4;
  if (low.startsWith("skillproof-")) familyRank = 0;
  else if (low.includes("qwen3")) familyRank = 1;
  else if (low.includes("qwen")) familyRank = 2;
  else if (
    ["llama", "gemma", "mistral", "deepseek", "phi"].some((k) =>
      low.includes(k)
    )
  ) {
    familyRank = 3;
  }
  const sizeRank =
    m.size_gb !== null && m.size_gb >= 2 && m.size_gb <= 12 ? 0 : 1;
  return [statusRank, familyRank, sizeRank];
}

export function mergeLocalModels(
  backendModels: LocalModelItem[],
  browserModels: LocalModelItem[]
): { models: LocalModelItem[]; recommendedId: string | null } {
  const map = new Map<string, LocalModelItem>();
  for (const m of [...backendModels, ...browserModels]) {
    const key = `${m.source}::${m.name.toLowerCase()}`;
    const existing = map.get(key);
    if (!existing || (existing.status !== "ready" && m.status === "ready")) {
      map.set(key, { ...m, recommended: false });
    }
  }

  const merged = Array.from(map.values()).sort((a, b) => {
    const ka = rankScore(a);
    const kb = rankScore(b);
    for (let i = 0; i < ka.length; i++) {
      if (ka[i] !== kb[i]) return ka[i] - kb[i];
    }
    return a.name.localeCompare(b.name);
  });

  if (merged.length > 0 && merged[0].status === "ready") {
    merged[0].recommended = true;
    return { models: merged, recommendedId: merged[0].id };
  }
  return { models: merged, recommendedId: null };
}

export async function callBrowserLocalModel(
  sel: { model: string; source: string; baseUrl: string },
  messages: { role: string; content: string }[],
  timeoutMs = 90000
): Promise<string> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const cleanBase = (sel.baseUrl || "http://localhost:11434").replace(/\/$/, "");
    if (sel.source === "ollama") {
      const payload: Record<string, unknown> = {
        model: sel.model,
        messages,
        stream: false,
        format: "json",
        options: { temperature: 0.1 },
      };
      if (sel.model.toLowerCase().includes("qwen3")) {
        payload.think = false;
      }
      let res = await fetch(`${cleanBase}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      if (res.status === 400 && "think" in payload) {
        delete payload.think;
        res = await fetch(`${cleanBase}/api/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
          signal: controller.signal,
        });
      }
      if (!res.ok) {
        throw new Error(`Local Ollama error (${res.status})`);
      }
      const data = await res.json();
      return String(data?.message?.content ?? "");
    }

    // OpenAI-compatible local runtime (LM Studio / Jan / llama.cpp / custom)
    const chatUrl = cleanBase.endsWith("/v1")
      ? `${cleanBase}/chat/completions`
      : `${cleanBase}/v1/chat/completions`;
    const res = await fetch(chatUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: sel.model,
        messages,
        temperature: 0.1,
      }),
      signal: controller.signal,
    });
    if (!res.ok) {
      throw new Error(`Local server error (${res.status})`);
    }
    const data = await res.json();
    return String(data?.choices?.[0]?.message?.content ?? "");
  } finally {
    window.clearTimeout(timer);
  }
}
