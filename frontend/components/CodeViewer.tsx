"use client";

interface CodeViewerProps {
  code: string;
  filePath: string;
  startLineOffset?: number;
  selectable?: boolean;
  selectedLines?: number[];
  onToggleLine?: (lineNumber: number) => void;
  plantedLines?: number[] | null;
  highlightMode?: "display" | "relative";
}

export function CodeViewer({
  code,
  filePath,
  startLineOffset = 1,
  selectable = false,
  selectedLines = [],
  onToggleLine,
  plantedLines = null,
  highlightMode = "relative",
}: CodeViewerProps) {
  const lines = code.split("\n");
  const selectedSet = new Set(selectedLines);
  const plantedSet = new Set(plantedLines || []);

  return (
    <div className="overflow-hidden rounded-lg border border-[#E4E4E7] bg-[#09090B] text-zinc-100">
      <div className="flex items-center justify-between border-b border-zinc-800 bg-zinc-950 px-4 py-2">
        <span className="font-mono text-xs text-zinc-300">{filePath}</span>
        {selectable ? (
          <span className="font-mono text-[11px] text-emerald-400">
            Click line numbers to flag bug ({selectedLines.length} selected)
          </span>
        ) : (
          <span className="font-mono text-[11px] text-zinc-500">
            Lines {startLineOffset}–{startLineOffset + lines.length - 1}
          </span>
        )}
      </div>
      <div className="overflow-x-auto p-2 font-mono text-[13px] leading-6">
        {lines.map((line, idx) => {
          const relLine = idx + 1;
          const displayLine =
            highlightMode === "relative" ? relLine : startLineOffset + idx;
          const isSelected = selectedSet.has(relLine);
          const isPlanted = plantedSet.has(relLine);

          let rowClass = "hover:bg-zinc-900/80";
          if (isPlanted) {
            rowClass = "bg-[#991B1B]/35 border-l-2 border-[#DC2626]";
          } else if (isSelected) {
            rowClass = "bg-emerald-900/40 border-l-2 border-emerald-500";
          }

          return (
            <button
              key={relLine}
              type="button"
              disabled={!selectable}
              onClick={() => selectable && onToggleLine?.(relLine)}
              className={`flex w-full items-start rounded-sm px-2 text-left transition-colors ${rowClass} ${
                selectable ? "cursor-pointer" : "cursor-default"
              }`}
            >
              <span
                className={`mr-4 inline-block w-8 shrink-0 select-none text-right text-xs ${
                  isPlanted
                    ? "font-semibold text-red-400"
                    : isSelected
                    ? "font-semibold text-emerald-400"
                    : "text-zinc-500"
                }`}
              >
                {displayLine}
              </span>
              <span className="whitespace-pre text-zinc-100">{line || " "}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
