"use client";

import type { RepoEvidence, SkillMappingResult, UnderstandingLevel } from "@/lib/api";

function evidencePillClass(value: RepoEvidence): string {
  if (value === "FOUND") {
    return "border-emerald-200 bg-emerald-50 text-[#059669]";
  }
  if (value === "PARTIAL") {
    return "border-amber-200 bg-amber-50 text-[#D97706]";
  }
  return "border-slate-200 bg-slate-50 text-[#64748B]";
}

function understandingPillClass(value: UnderstandingLevel): string {
  if (value === "DEMONSTRATED") {
    return "border-emerald-200 bg-emerald-50 text-[#059669]";
  }
  if (value === "PARTIAL" || value === "NEEDS VERIFICATION") {
    return "border-amber-200 bg-amber-50 text-[#D97706]";
  }
  return "border-slate-200 bg-slate-50 text-[#64748B]";
}

interface SkillMatrixProps {
  skills: SkillMappingResult[];
}

export function SkillMatrix({ skills }: SkillMatrixProps) {
  return (
    <div className="overflow-x-auto rounded-lg border border-[#E4E4E7] bg-white">
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-[#E4E4E7] bg-[#FAFAFA] font-mono text-[11px] uppercase tracking-wider text-[#64748B]">
            <th className="px-4 py-3 font-medium">Claimed Skill</th>
            <th className="px-4 py-3 font-medium">Repo Evidence</th>
            <th className="px-4 py-3 font-medium">Understanding</th>
            <th className="px-4 py-3 font-medium">Summary</th>
            <th className="px-4 py-3 font-medium">Next Step</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#E4E4E7]">
          {skills.map((skill) => (
            <tr key={skill.skill_name} className="align-top">
              <td className="px-4 py-3.5 font-medium text-[#09090B]">
                {skill.skill_name}
              </td>
              <td className="px-4 py-3.5">
                <span
                  className={`inline-flex whitespace-nowrap rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${evidencePillClass(
                    skill.repo_evidence
                  )}`}
                >
                  {skill.repo_evidence}
                </span>
              </td>
              <td className="px-4 py-3.5">
                <span
                  className={`inline-flex whitespace-nowrap rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${understandingPillClass(
                    skill.understanding
                  )}`}
                >
                  {skill.understanding}
                </span>
              </td>
              <td className="px-4 py-3.5 text-zinc-700">{skill.summary || "—"}</td>
              <td className="px-4 py-3.5 text-[#64748B]">
                {skill.next_step || "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
