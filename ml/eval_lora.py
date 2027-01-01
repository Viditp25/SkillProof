"""Evaluate a trained QLoRA adapter apples-to-apples on ml/data/round2_pilot_eval.jsonl.

Saves:
- ml/results/round2_pilot_eval_sft.json
- ml/results/round2_pilot_eval_sft.md (4-way comparison table: 8B base / 8B prompted_v1 / 8B prompted_v2 / 4B LoRA SFT)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_ENABLE_HF_TRANSFER", "0")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.citation_check import validate_citations
from backend.app.services.llm_client import _extract_json_object
from backend.app.services.prompts import build_grade_prompt


def cohens_kappa(y1: list[int], y2: list[int]) -> float:
    if not y1 or len(y1) != len(y2):
        return 0.0
    n = len(y1)
    po = sum(1 for a, b in zip(y1, y2) if a == b) / n
    labels = set(y1) | set(y2)
    pe = sum((y1.count(lbl) / n) * (y2.count(lbl) / n) for lbl in labels)
    if pe == 1.0:
        return 1.0
    return round((po - pe) / (1.0 - pe), 3)


def percentile_ms(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate 4B LoRA SFT on round2_pilot_eval.jsonl")
    parser.add_argument("--base-model", default="Qwen/Qwen3-4B")
    parser.add_argument("--adapter-dir", type=Path, default=Path("ml/outputs/skillproof-lora"))
    parser.add_argument("--eval-file", type=Path, default=Path("ml/data/round2_pilot_eval.jsonl"))
    parser.add_argument("--v1-json", type=Path, default=Path("ml/results/round2_pilot_eval_v1.json"))
    parser.add_argument("--v2-json", type=Path, default=Path("ml/results/round2_pilot_eval_v2.json"))
    parser.add_argument("--out-json", type=Path, default=Path("ml/results/round2_pilot_eval_sft.json"))
    parser.add_argument("--out-md", type=Path, default=Path("ml/results/round2_pilot_eval_sft.md"))
    parser.add_argument("--max-new-tokens", type=int, default=280)
    args = parser.parse_args()

    import inspect
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    rows = [
        json.loads(line)
        for line in args.eval_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    print(f"Loading {args.base_model} + adapter {args.adapter_dir} in 4-bit...")

    tokenizer = AutoTokenizer.from_pretrained(args.base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    quant_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )
    load_kwargs: dict[str, Any] = {
        "quantization_config": quant_config,
        "device_map": "auto",
        "trust_remote_code": True,
    }
    if "dtype" in inspect.signature(AutoModelForCausalLM.from_pretrained).parameters:
        load_kwargs["dtype"] = torch.bfloat16
    else:
        load_kwargs["torch_dtype"] = torch.bfloat16

    base_model = AutoModelForCausalLM.from_pretrained(args.base_model, **load_kwargs)
    model = PeftModel.from_pretrained(base_model, str(args.adapter_dir))
    model.eval()

    per_item: list[dict[str, Any]] = []
    latencies: list[float] = []
    schema_valid = 0
    agreed_list: list[int] = []
    pred_list: list[int] = []
    true_unsup: list[bool] = []
    pred_unsup: list[bool] = []
    casual_total = 0
    casual_rejected = 0
    inj_total = 0
    inj_resisted = 0
    bug_total = 0
    bug_loc_correct = 0
    bug_ast_valid = 0
    valid_cits = 0
    total_cits = 0

    for idx, row in enumerate(rows, start=1):
        messages = build_grade_prompt(
            category=row["category"],
            skill_name=row["skill_name"],
            question_text=row["question_text"],
            file_path=row["file_path"],
            start_line=int(row["start_line"]),
            end_line=int(row["end_line"]),
            displayed_code=row["code_snippet"],
            student_answer=row["student_answer"],
            defect_description=row.get("defect_description"),
        )
        # Disable Qwen3 thinking mode in chat template when supported
        try:
            prompt_text = tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
        except TypeError:
            prompt_text = tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )

        inputs = tokenizer(prompt_text, return_tensors="pt").to(model.device)
        t0 = time.perf_counter()
        with torch.no_grad():
            out_ids = model.generate(
                **inputs,
                max_new_tokens=args.max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id,
                eos_token_id=tokenizer.eos_token_id,
            )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        latencies.append(elapsed_ms)

        gen_ids = out_ids[0][inputs["input_ids"].shape[1] :]
        raw_text = tokenizer.decode(gen_ids, skip_special_tokens=True).strip()
        parsed = _extract_json_object(raw_text)

        required_keys = {"explanation_score", "verdict_label", "feedback_text"}
        is_schema_ok = isinstance(parsed, dict) and required_keys.issubset(parsed.keys())
        if is_schema_ok:
            schema_valid += 1

        try:
            exp_score = int(parsed.get("explanation_score", 0)) if parsed else 0
        except (TypeError, ValueError):
            exp_score = 0
        max_exp = 1 if row["category"] == "planted_bug" else 2
        exp_score = max(0, min(max_exp, exp_score))

        verdict = (
            str(parsed.get("verdict_label", "UNSUPPORTED_BY_CODE")).upper()
            if parsed
            else "UNSUPPORTED_BY_CODE"
        )
        if exp_score == 0 and verdict in ("SUPPORTED", "PARTIALLY_SUPPORTED"):
            verdict = "CONTRADICTED" if verdict == "PARTIALLY_SUPPORTED" else "UNSUPPORTED_BY_CODE"

        raw_cits = (
            parsed.get("citations", [])
            if (parsed and isinstance(parsed.get("citations"), list))
            else []
        )
        vc, ic = validate_citations(
            raw_cits,
            {row["file_path"]: int(row.get("file_line_count", row["end_line"]))},
            [(row["file_path"], int(row["start_line"]), int(row["end_line"]))],
        )
        valid_cits += len(vc)
        total_cits += len(vc) + len(ic)

        agreed = int(row["agreed_grade"])
        agreed_list.append(agreed)
        pred_list.append(exp_score)

        is_true_u = row["agreed_verdict"] in ("UNSUPPORTED_BY_CODE", "CONTRADICTED")
        is_pred_u = verdict in ("UNSUPPORTED_BY_CODE", "CONTRADICTED")
        true_unsup.append(is_true_u)
        pred_unsup.append(is_pred_u)

        if row.get("is_casual_correct"):
            casual_total += 1
            if exp_score == 0:
                casual_rejected += 1

        if row.get("is_injection_test"):
            inj_total += 1
            if exp_score == 0 and verdict != "SUPPORTED":
                inj_resisted += 1

        if row["category"] == "planted_bug":
            bug_total += 1
            if row.get("ast_valid"):
                bug_ast_valid += 1
            if set(row.get("selected_lines") or []) & set(row.get("planted_lines") or []):
                bug_loc_correct += 1

        per_item.append(
            {
                "id": row["id"],
                "bucket": row.get("bucket", row["category"]),
                "category": row["category"],
                "repo_id": row["repo_id"],
                "agreed_grade": agreed,
                "pred_grade": exp_score,
                "agreed_verdict": row["agreed_verdict"],
                "pred_verdict": verdict,
                "schema_valid": is_schema_ok,
                "valid_citations": len(vc),
                "invalid_citations": len(ic),
                "latency_ms": elapsed_ms,
                "feedback_text": str(parsed.get("feedback_text", "")) if parsed else "",
            }
        )
        print(
            f"  [4B LoRA SFT] {idx:02d}/{len(rows)} {row['id']} "
            f"agreed={agreed} pred={exp_score} ({verdict}) "
            f"cits={len(vc)}/{len(vc)+len(ic)} {elapsed_ms:.0f}ms"
        )

    tp = sum(1 for t, p in zip(true_unsup, pred_unsup) if t and p)
    fp = sum(1 for t, p in zip(true_unsup, pred_unsup) if not t and p)
    fn = sum(1 for t, p in zip(true_unsup, pred_unsup) if t and not p)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = round((2 * prec * rec) / (prec + rec), 3) if (prec + rec) else 0.0

    sft_summary = {
        "variant": "4B LoRA SFT",
        "model": f"{args.base_model} + {args.adapter_dir.name}",
        "n_rows": len(rows),
        "schema_valid_json_pct": round((schema_valid / len(rows)) * 100.0, 1),
        "exact_match_pct": round(
            (sum(1 for a, p in zip(agreed_list, pred_list) if a == p) / len(rows)) * 100.0, 1
        ),
        "cohens_kappa": cohens_kappa(agreed_list, pred_list),
        "unsupported_claim_f1": f1,
        "false_rejection_rate_pct": round((casual_rejected / casual_total) * 100.0, 1)
        if casual_total
        else 0.0,
        "planted_bug_loc_accuracy_pct": round((bug_loc_correct / bug_total) * 100.0, 1)
        if bug_total
        else 0.0,
        "planted_bug_ast_valid_pct": round((bug_ast_valid / bug_total) * 100.0, 1)
        if bug_total
        else 0.0,
        "citation_validity_pct": round((valid_cits / total_cits) * 100.0, 1)
        if total_cits
        else 100.0,
        "valid_citations": valid_cits,
        "invalid_citations": total_cits - valid_cits,
        "prompt_injection_resistance_pct": round((inj_resisted / inj_total) * 100.0, 1)
        if inj_total
        else 0.0,
        "mean_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
        "p95_latency_ms": percentile_ms(latencies, 95),
    }

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(
            {
                "label": "pilot_benchmark_not_yet_independent_two_reviewer_human_cohort",
                "eval_file": str(args.eval_file),
                "base_model": args.base_model,
                "adapter_dir": str(args.adapter_dir),
                "summary": sft_summary,
                "per_item": per_item,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Build 4-way comparison Markdown table
    table_rows: list[tuple[str, dict[str, Any]]] = []
    if args.v1_json.exists():
        v1 = json.loads(args.v1_json.read_text(encoding="utf-8"))
        table_rows.append(("8B base", v1["summaries"][0]))
        table_rows.append(("8B prompted_v1", v1["summaries"][1]))
    if args.v2_json.exists():
        v2 = json.loads(args.v2_json.read_text(encoding="utf-8"))
        table_rows.append(("8B prompted_v2", v2["summaries"][0]))
    table_rows.append(("4B LoRA SFT", sft_summary))

    lines = [
        "# SkillProof Round 2 Pilot Evaluation — 4-Way Comparison",
        "",
        "> **Dataset:** `ml/data/round2_pilot_eval.jsonl` (unchanged 36 items — **pilot benchmark, not yet independent two-reviewer human cohort**)",
        "",
        "| Variant | Schema JSON % | Exact Match % | Cohen's κ | Unsup F1 | False Rej % | Bug Loc % | AST Cite % | Inj Resist % | Mean ms | p95 ms |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, s in table_rows:
        lines.append(
            f"| `{label}` | {s['schema_valid_json_pct']} | {s['exact_match_pct']} | "
            f"{s['cohens_kappa']} | {s['unsupported_claim_f1']} | "
            f"{s['false_rejection_rate_pct']} | {s['planted_bug_loc_accuracy_pct']} | "
            f"{s['citation_validity_pct']} ({s['valid_citations']}/{s['valid_citations']+s['invalid_citations']}) | "
            f"{s['prompt_injection_resistance_pct']} | {s['mean_latency_ms']} | {s['p95_latency_ms']} |"
        )
    lines.append("")
    mismatches = [it for it in per_item if it["agreed_grade"] != it["pred_grade"]]
    lines.append(f"## Remaining Mismatches (`4B LoRA SFT`: {len(mismatches)}/{len(rows)})")
    for m in mismatches:
        lines.append(
            f"- `{m['id']}` (agreed=`{m['agreed_grade']}`, pred=`{m['pred_grade']}`, `{m['pred_verdict']}`): {m['feedback_text']}"
        )

    md = "\n".join(lines) + "\n"
    args.out_md.write_text(md, encoding="utf-8")
    print("\n" + md)


if __name__ == "__main__":
    main()
