# SkillProof — Team ShunyaTech (Build Setu 2026)

> **"We plant a bug in your code. Can you find it?"**  
> Repository-aware code-defense practice and mentor-assisted review with exact AST line-cited feedback, deterministic planted-bug verification, and a two-axis report (`Repository Evidence` vs. `Interview Understanding`).

## Hard Rules
1. **Zero repository code execution** — never `import`, `exec`, `eval`, or run target repo code or tests. All parsing uses Python stdlib `ast` only (cleanly abstracted behind `BaseCodeParser` for future `tree-sitter` language support).
2. **Python-only MVP** — supports public GitHub HTTPS URLs (with strict caps: `MAX_FILES=60`, `MAX_FILE_BYTES=100_000`, `MAX_TOTAL_BYTES=1_500_000`) and built-in offline sample repos (`samples/`).
3. **Prompt-injection fencing** — all repo snippets and student answers are wrapped in `<untrusted_repo_code>` / `<untrusted_student_answer>` tags with strict JSON schema enforcement and fail-closed verdict clamping.
4. **Honest privacy modes** — **Local Mode (Ollama)** keeps code on-device; **API Mode (OpenAI-compatible)** discloses externally sent snippets via a visible UI banner.
5. **No fake metrics or hardcoded verdicts** — planted-bug checks and AST citation-span validation run deterministically in code.
6. **Honest framing** — practice and mentor-assisted review, **not** proctoring, proof of authorship, or a replacement for a live technical interview.

---

## Verified Round 2 Pilot Results (`base` vs. `prompted_v1` vs. `prompted_v2`)

> **Dataset:** `ml/data/round2_pilot_eval.jsonl` (unchanged 36 items across `samples/fastapi_users_app`, `samples/async_worker_app`, `fastapi/full-stack-fastapi-template`, and `fastapi-users/fastapi-users`) — **pilot benchmark, not yet an independent two-reviewer human cohort**.  
> **Model:** `qwen3:8b` via local Ollama (`think: false`, cutting generate latency **-29.2%** and grade latency **-44.4%**).

| Variant | Schema JSON % | Exact Match % | Cohen's κ | Unsup F1 | False Rej % | Bug Loc % | Bug AST % | AST Cite % | Inj Resist % | Mean ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `base` | 100.0 | 58.3 | 0.407 | 0.846 | 0.0 | 58.3 | 100.0 | 100.0 (34/34) | 16.7 | 5090.7 | 6088.9 |
| `prompted_v1` | 100.0 | 61.1 | 0.379 | 0.839 | 16.7 | 58.3 | 100.0 | 100.0 (36/36) | 83.3 | 5222.6 | 5519.4 |
| **`prompted_v2`** | **100.0** | **91.7** | **0.875** | **1.0** | **0.0** | **58.3** | **100.0** | **100.0 (36/36)** | **100.0** | 5323.1 | 6787.7 |

- Every number above was measured live on `qwen3:8b` with zero hardcoded or interpolated scores.
- Saved outputs: `ml/results/round2_pilot_eval_v1.json`, `ml/results/round2_pilot_eval_v2.json`, `ml/results/round2_pilot_eval_v2.md`.
- Human bug-audit sign-off sheet: `ml/results/bug_audit_sheet.csv` (**56 AST-verified planted-bug candidates** ready for two-reviewer sign-off).

---

## Live Screenshots

Verified via live end-to-end Playwright walkthrough against real FastAPI, Next.js `15.5.31`, and local Ollama (`qwen3:8b`, `think: false`) — **0 hydration errors**, **0 API `4xx/5xx`/CORS errors**, and **100% AST citation validity**.

### 1. Landing, Repo Ingest & Local Mode Privacy Banner
![SkillProof landing page with repo ingest and Local Mode Ollama privacy banner](docs/screenshots/01_landing.png)

### 2. Live `db.py` `get_session()` Planted-Bug Line Selection
![SkillProof live session with planted bug lines 4-5 selected and EvidenceCard verdict](docs/screenshots/02_planted_bug_session.png)

### 3. Two-Axis Report (`Repository Evidence` vs. `Interview Understanding`)
![SkillProof two-axis report matrix and expanded original vs planted-bug diff](docs/screenshots/03_two_axis_report.png)

---

## Quickstart

### 1. Local Mode (Ollama — code stays on device)
```bash
# Terminal 1 — start Ollama & pull model (qwen3:8b or qwen3:4b)
ollama serve
ollama pull qwen3:8b

# Terminal 2 — configure and start FastAPI backend
cp .env.example .env
# Set LLM_PROVIDER=ollama and OLLAMA_MODEL=qwen3:8b in .env
python -m pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --port 8000
```

### 2. API Mode (OpenAI-compatible endpoint — disclosed in UI)
In `.env`, set:
```env
LLM_PROVIDER=api
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-4o-mini
```
When API Mode is active, the UI displays an amber `PrivacyBanner` disclosing that selected code snippets and answers are sent externally.

*(For offline CI/testing with zero LLM calls, leave `LLM_PROVIDER=mock`.)*

### 3. Frontend (Next.js `^15.5.31`)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`, pick `fastapi_users_app` or paste a public Python GitHub URL, select up to 3 claimed skills, and click **Start Assessment**.

### 4. Docker Compose
```bash
docker compose up --build
```

---

## Verification & Evaluation Commands

```bash
# Backend test suite
python -m pytest -v

# Frontend production build check
cd frontend && npm run build

# Rebuild pilot evaluation dataset & bug audit CSV
python scripts/build_pilot_dataset.py

# Run live evaluation against Ollama (base vs prompted)
python ml/evaluate.py --eval-file ml/data/round2_pilot_eval.jsonl --variants base prompted --model qwen3:8b

# ML LoRA SFT pipeline (Adaption-compatible)
python ml/split_by_repo.py --input ml/data/raw.jsonl --train-out ml/data/train.jsonl --eval-out ml/data/eval.jsonl
python ml/train_lora_sft.py --train-file ml/data/sample_train.jsonl --dry-run
python ml/merge_and_export.py --adapter-dir ml/outputs/skillproof-qwen3-4b-lora
```
