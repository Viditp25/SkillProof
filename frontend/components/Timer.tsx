"use client";

import { useEffect, useState } from "react";
import { Clock } from "lucide-react";

interface TimerProps {
  questionKey: string;
  limitSec: number;
  paused: boolean;
  onTickElapsed?: (elapsed: number) => void;
}

export function Timer({ questionKey, limitSec, paused, onTickElapsed }: TimerProps) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    setElapsed(0);
  }, [questionKey]);

  useEffect(() => {
    if (paused) return;
    const handle = window.setInterval(() => {
      setElapsed((prev) => {
        const next = prev + 1;
        onTickElapsed?.(next);
        return next;
      });
    }, 1000);
    return () => window.clearInterval(handle);
  }, [paused, onTickElapsed, questionKey]);

  const remaining = Math.max(0, limitSec - elapsed);
  const mins = Math.floor(remaining / 60);
  const secs = remaining % 60;
  const formatted = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  const isLow = remaining <= 20;

  return (
    <div
      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono text-xs font-medium ${
        isLow
          ? "border-red-200 bg-red-50 text-red-700"
          : "border-[#E4E4E7] bg-white text-[#09090B]"
      }`}
    >
      <Clock className="h-3.5 w-3.5" />
      <span>{formatted}</span>
    </div>
  );
}
