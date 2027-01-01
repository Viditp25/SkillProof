"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Code2 } from "lucide-react";
import {
  api,
  getByokConfig,
  getLocalSelection,
  type HealthResponse,
  type LocalSelection,
} from "@/lib/api";

const NAV_LINKS = [
  { href: "/", label: "New Assessment" },
  { href: "/history", label: "History" },
  { href: "/bugs", label: "Bug Inspector" },
  { href: "/benchmarks", label: "Benchmarks" },
] as const;

export function Navbar() {
  const pathname = usePathname();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [localSel, setLocalSel] = useState<LocalSelection>({
    model: "",
    source: "ollama",
    baseUrl: "",
  });
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    setLocalSel(getLocalSelection());
    const onModelChange = (evt: Event) => {
      const detail = (evt as CustomEvent<LocalSelection>).detail;
      if (detail) setLocalSel(detail);
    };
    window.addEventListener("skillproof:local-model-changed", onModelChange);
    api
      .health()
      .then((h) => {
        setHealth(h);
        const cur = getLocalSelection();
        if (!cur.model && h.selected_local_model) {
          setLocalSel({
            model: h.selected_local_model,
            source: "ollama",
            baseUrl: h.ollama_base_url,
          });
        }
      })
      .catch(() => setHealth(null))
      .finally(() => setChecked(true));

    return () => {
      window.removeEventListener("skillproof:local-model-changed", onModelChange);
    };
  }, []);

  let dotClass = "bg-zinc-400";
  let pillClass = "border-[#E4E4E7] bg-white text-[#64748B]";
  let statusText = "Local Model";

  if (checked) {
    const byok = getByokConfig();
    const hasActiveApiKey = Boolean(
      byok.apiKey.trim() || health?.api_key_configured || health?.api_configured
    );
    const activeLocalModel = localSel.model || health?.selected_local_model || "";

    if (!health) {
      dotClass = "bg-red-500";
      pillClass = "border-red-200 bg-red-50 text-[#991B1B]";
      statusText = "Offline";
    } else if (health.provider === "api") {
      if (hasActiveApiKey && (byok.model.trim() || health.api_model)) {
        dotClass = "bg-[#D97706]";
        pillClass = "border-amber-200 bg-amber-50 text-amber-900";
        statusText = `API Key · ${byok.model.trim() || health.api_model}`;
      } else {
        dotClass = "bg-[#D97706]";
        pillClass = "border-amber-200 bg-amber-50 text-amber-900";
        statusText = "API Key";
      }
    } else if (health.provider === "ollama") {
      const readyCount =
        health.local_ready_count ?? health.available_local_models?.length ?? 0;
      if (activeLocalModel && (readyCount > 0 || localSel.model)) {
        dotClass = "bg-[#059669]";
        pillClass = "border-emerald-200 bg-emerald-50 text-emerald-900";
        statusText = `Local Model · ${activeLocalModel}`;
      } else {
        dotClass = "bg-[#D97706]";
        pillClass = "border-amber-200 bg-amber-50 text-amber-900";
        statusText = "Local Model";
      }
    } else {
      dotClass = "bg-[#64748B]";
      pillClass = "border-[#E4E4E7] bg-white text-[#64748B]";
      statusText = "Local Model";
    }
  }

  return (
    <header className="no-print sticky top-0 z-30 border-b border-[#E4E4E7] bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-6">
        <Link href="/" className="flex shrink-0 items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#09090B]">
            <Code2 className="h-3.5 w-3.5 text-[#059669]" />
          </div>
          <span className="text-sm font-semibold tracking-tight text-[#09090B]">
            SkillProof
          </span>
          <span className="hidden rounded border border-[#E4E4E7] bg-[#FAFAFA] px-1.5 py-0.5 font-mono text-[10px] text-[#64748B] sm:inline-flex">
            ShunyaTech
          </span>
        </Link>

        <nav className="flex items-center gap-1 sm:gap-5">
          {NAV_LINKS.map((link) => {
            const active =
              link.href === "/"
                ? pathname === "/"
                : pathname.startsWith(link.href);
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`relative whitespace-nowrap px-1.5 py-4 text-xs font-medium transition-colors sm:text-[13px] ${
                  active
                    ? "text-[#09090B]"
                    : "text-[#64748B] hover:text-[#09090B]"
                }`}
              >
                {link.label}
                {active && (
                  <span className="absolute bottom-0 left-0 right-0 h-[2px] bg-[#059669]" />
                )}
              </Link>
            );
          })}
        </nav>

        <div
          className={`hidden shrink-0 items-center gap-2 rounded-full border px-2.5 py-1 font-mono text-[11px] font-medium md:inline-flex ${pillClass}`}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${dotClass}`} />
          <span>{statusText}</span>
        </div>
      </div>
    </header>
  );
}
