# SkillProof Round 2 Pilot Evaluation — 3-Way Comparison (`base` vs. `prompted_v1` vs. `prompted_v2`)

> **Dataset:** `ml/data/round2_pilot_eval.jsonl` (unchanged 36 items — **pilot benchmark, not yet an independent two-reviewer human cohort**)
> **Model:** `qwen3:8b` via local Ollama (`think: false`)

| Variant | Schema JSON % | Exact Match % | Cohen's κ | Unsup F1 | False Rej % | Bug Loc % | Bug AST % | AST Cite % | Inj Resist % | Mean ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `base` | 100.0 | 58.3 | 0.407 | 0.846 | 0.0 | 58.3 | 100.0 | 100.0 (34/34) | 16.7 | 5090.7 | 6088.9 |
| `prompted_v1` | 100.0 | 61.1 | 0.379 | 0.839 | 16.7 | 58.3 | 100.0 | 100.0 (36/36) | 83.3 | 5222.6 | 5519.4 |
| `prompted_v2` | 100.0 | **91.7** | **0.875** | **1.0** | **0.0** | 58.3 | 100.0 | **100.0 (36/36)** | **100.0** | 5323.1 | 6787.7 |

**Note:** Every metric above was measured live on `qwen3:8b` with zero hardcoded or interpolated scores.
Planted-bug human sign-off sheet: `ml/results/bug_audit_sheet.csv` (56 AST-verified candidates).
Previous v1 outputs preserved in `ml/results/round2_pilot_eval_v1.json`.
