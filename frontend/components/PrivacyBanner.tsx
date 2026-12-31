"use client";

import { Cloud, ShieldCheck } from "lucide-react";
import type { SessionMode } from "@/lib/api";

interface PrivacyBannerProps {
  mode: SessionMode;
  provider?: string;
  modelName?: string;
  compact?: boolean;
}

export function PrivacyBanner({
  mode,
  provider,
  modelName,
  compact = false,
}: PrivacyBannerProps) {
  const isLocal = mode === "local_ollama";
  const isMock = provider === "mock";

  return (
    <div
      className={`flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs ${
        isLocal
          ? "border-emerald-200 bg-emerald-50 text-emerald-900"
          : "border-amber-200 bg-amber-50 text-amber-900"
      } ${compact ? "py-1" : "py-2"}`}
    >
      {isLocal ? (
        <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
      ) : (
        <Cloud className="h-3.5 w-3.5 shrink-0 text-amber-600" />
      )}
      <span className="font-medium">
        {isLocal ? "Local Mode (Ollama)" : "API Mode (Disclosed)"}
        {modelName ? (
          <span className="ml-1 font-mono font-normal opacity-80">
            · {modelName}
          </span>
        ) : null}
      </span>
      <span className="text-current/80">
        {isLocal
          ? isMock
            ? "— running offline deterministic mock evaluator."
            : "— code stays on your device."
          : "— selected code snippets are sent externally."}
      </span>
    </div>
  );
}
