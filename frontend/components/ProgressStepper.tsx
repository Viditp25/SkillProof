"use client";

const STEPS = ["MAP", "ASK", "DEFEND", "VERIFY", "REPORT"] as const;

interface ProgressStepperProps {
  activeStep: (typeof STEPS)[number];
}

export function ProgressStepper({ activeStep }: ProgressStepperProps) {
  const activeIdx = STEPS.indexOf(activeStep);

  return (
    <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] tracking-wider">
      {STEPS.map((step, idx) => {
        const isActive = idx === activeIdx;
        const isDone = idx < activeIdx;
        return (
          <div key={step} className="flex items-center gap-2">
            <span
              className={`rounded border px-2.5 py-1 transition-colors ${
                isActive
                  ? "border-[#09090B] bg-[#09090B] text-white"
                  : isDone
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-[#E4E4E7] bg-white text-[#64748B]"
              }`}
            >
              {step}
            </span>
            {idx < STEPS.length - 1 && (
              <span className="text-zinc-300">→</span>
            )}
          </div>
        );
      })}
    </div>
  );
}
