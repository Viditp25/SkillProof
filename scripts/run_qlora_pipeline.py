"""Self-healing, model-agnostic QLoRA training + evaluation pipeline for SkillProof.

Stages:
1. Resilient HF download with byte-growth watchdog, max_workers=1, and exponential backoff
   (skips automatically when --model is a local directory).
2. Auto-resilient 4-bit QLoRA training calling ml/train_lora_sft.py with automatic
   CUDA OOM fallback (--max-seq-len: requested -> 1024 -> 768).
3. Automatic held-out apples-to-apples evaluation calling ml/eval_lora.py
   (unless --skip-eval is passed).

Usage:
    python scripts/run_qlora_pipeline.py --model Qwen/Qwen3-4B
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"


def load_hf_token_from_env_or_dotenv() -> str | None:
    """Read HF_TOKEN from environment or repo .env without ever printing its value."""
    token = os.environ.get("HF_TOKEN", "").strip()
    if token:
        return token
    if ENV_FILE.exists():
        for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("HF_TOKEN="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                if val:
                    return val
    return None


def make_hf_env() -> dict[str, str]:
    """Build hardened HF environment preventing Windows hf_xet hangs."""
    env = dict(os.environ)
    env["HF_HUB_DISABLE_XET"] = "1"
    env["HF_HUB_ENABLE_HF_TRANSFER"] = "0"
    env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    env["HF_HUB_DOWNLOAD_TIMEOUT"] = "60"
    env["HF_HUB_ETAG_TIMEOUT"] = "30"
    token = load_hf_token_from_env_or_dotenv()
    if token:
        env["HF_TOKEN"] = token
    return env


def hf_cache_dir_for_repo(repo_id: str) -> Path:
    hf_home = os.environ.get("HF_HOME")
    hub = Path(hf_home) / "hub" if hf_home else Path.home() / ".cache" / "huggingface" / "hub"
    return hub / f"models--{repo_id.replace('/', '--')}"


def dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                continue
    return total


def print_fallback_instructions(model_id: str) -> None:
    print("\n" + "=" * 68)
    print("DOWNLOAD BLOCKED — UNBLOCK OPTIONS (NEVER HANGING SILENTLY)")
    print("=" * 68)
    print(f"Could not finish downloading '{model_id}' after retries.")
    print("1. Set a Hugging Face token (free read token) and re-run:")
    print('   $env:HF_TOKEN = "hf_your_token_here"')
    print(f"   python scripts/run_qlora_pipeline.py --model {model_id}")
    print("   (Or add HF_TOKEN=... to .env — never committed to Git.)")
    print("2. Fast cloud GPU fallback (~10 min total):")
    print("   Upload ml/train_qwen3_4b_qlora.ipynb to Google Colab (T4/L4) or Kaggle.")
    print("=" * 68 + "\n")


def resilient_download(
    model_id: str,
    env: dict[str, str],
    stale_timeout_sec: int = 120,
    max_retries: int = 5,
    poll_interval_sec: int = 15,
) -> str:
    """Download HF repo with live byte-growth watchdog and exponential backoff.

    Returns resolved local snapshot directory path.
    """
    local_candidate = Path(model_id)
    if local_candidate.exists() and local_candidate.is_dir():
        print(f"[download] Using local model directory: {local_candidate}")
        return str(local_candidate.resolve())

    cache_dir = hf_cache_dir_for_repo(model_id)
    has_token = "HF_TOKEN" in env
    print(f"[download] Model: {model_id} | HF_TOKEN configured: {has_token}")

    download_code = (
        "import inspect, os, sys\n"
        "from huggingface_hub import snapshot_download\n"
        "repo = sys.argv[1]\n"
        "kw = {'max_workers': 1}\n"
        "params = inspect.signature(snapshot_download).parameters\n"
        "if 'resume_download' in params:\n"
        "    kw['resume_download'] = True\n"
        "tok = os.environ.get('HF_TOKEN')\n"
        "if tok and 'token' in params:\n"
        "    kw['token'] = tok\n"
        "path = snapshot_download(repo, **kw)\n"
        "print('RESOLVED_PATH=' + str(path), flush=True)\n"
    )

    for attempt in range(1, max_retries + 1):
        print(f"\n[download] Attempt {attempt}/{max_retries}...")
        last_bytes = dir_size_bytes(cache_dir)
        last_growth_t = time.monotonic()
        start_t = last_growth_t

        proc = subprocess.Popen(
            [sys.executable, "-c", download_code, model_id],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        stalled = False
        while proc.poll() is None:
            time.sleep(poll_interval_sec)
            if proc.poll() is not None:
                break
            cur_bytes = dir_size_bytes(cache_dir)
            now = time.monotonic()
            delta = cur_bytes - last_bytes
            elapsed = max(0.001, now - start_t)
            gb = cur_bytes / (1024**3)
            speed_mb_s = (delta / (1024**2)) / poll_interval_sec
            print(
                f"  [watchdog] cache={gb:.2f} GB | Δ={delta/(1024**2):.1f} MB "
                f"| speed={speed_mb_s:.2f} MB/s | elapsed={int(elapsed)}s",
                flush=True,
            )
            if delta > 0:
                last_bytes = cur_bytes
                last_growth_t = now
            elif (now - last_growth_t) >= stale_timeout_sec:
                print(
                    f"  [watchdog] STALLED: no byte growth for {stale_timeout_sec}s. "
                    "Terminating attempt cleanly."
                )
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                stalled = True
                break

        out_text = proc.stdout.read() if proc.stdout else ""
        if not stalled and proc.returncode == 0:
            for line in out_text.splitlines():
                if line.startswith("RESOLVED_PATH="):
                    resolved = line.split("=", 1)[1].strip()
                    print(f"[download] Complete: {resolved}")
                    return resolved
            print("[download] Complete (resolved path from cache).")
            return model_id

        if out_text.strip():
            tail = "\n".join(out_text.splitlines()[-10:])
            print(f"[download] Attempt {attempt} output tail:\n{tail}")

        if attempt < max_retries:
            backoff = min(60, 5 * (2 ** (attempt - 1)))
            print(f"[download] Retrying in {backoff}s...")
            time.sleep(backoff)

    print_fallback_instructions(model_id)
    sys.exit(2)


def is_oom_error(output: str) -> bool:
    low = output.lower()
    return "out of memory" in low or "cuda out of memory" in low


def build_seq_len_schedule(requested: int) -> list[int]:
    schedule = [requested]
    for fallback in (1024, 768):
        if fallback < requested and fallback not in schedule:
            schedule.append(fallback)
    return schedule


def run_training_with_oom_retry(
    args: argparse.Namespace,
    resolved_model: str,
    env: dict[str, str],
) -> int:
    """Run ml/train_lora_sft.py with automatic CUDA OOM sequence-length fallback."""
    seq_schedule = build_seq_len_schedule(args.max_seq_len)
    retry_count = 0

    for idx, seq_len in enumerate(seq_schedule):
        cmd = [
            sys.executable,
            str(ROOT / "ml" / "train_lora_sft.py"),
            "--model",
            resolved_model,
            "--train-file",
            str(args.train_file),
            "--output-dir",
            str(args.output_dir),
            "--log-out",
            str(args.log_out),
            "--epochs",
            str(args.epochs),
            "--lr",
            str(args.lr),
            "--batch-size",
            str(args.batch_size),
            "--grad-accum",
            str(args.grad_accum),
            "--max-seq-len",
            str(seq_len),
        ]
        if args.use_4bit:
            cmd.append("--use-4bit")

        print(f"\n[train] Running (max_seq_len={seq_len}, attempt={idx + 1}/{len(seq_schedule)})...")
        proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        captured: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line, end="", flush=True)
            captured.append(line)
        proc.wait()

        if proc.returncode == 0:
            # Record retry_count cleanly in log JSON
            if args.log_out.exists():
                try:
                    data = json.loads(args.log_out.read_text(encoding="utf-8"))
                    data["retry_count"] = retry_count
                    data["resolved_model"] = resolved_model
                    args.log_out.write_text(json.dumps(data, indent=2), encoding="utf-8")
                except Exception:
                    pass
            return retry_count

        combined = "".join(captured)
        if is_oom_error(combined) and idx < len(seq_schedule) - 1:
            retry_count += 1
            print(
                f"\n[train] CUDA OOM detected at max_seq_len={seq_len}. "
                f"Retrying with max_seq_len={seq_schedule[idx + 1]}..."
            )
            continue

        print(f"\n[train] FAILED with exit code {proc.returncode}.")
        sys.exit(proc.returncode)

    sys.exit(1)


def run_evaluation(args: argparse.Namespace, resolved_model: str, env: dict[str, str]) -> None:
    """Run held-out evaluation via ml/eval_lora.py."""
    cmd = [
        sys.executable,
        str(ROOT / "ml" / "eval_lora.py"),
        "--base-model",
        resolved_model,
        "--adapter-dir",
        str(args.output_dir),
        "--eval-file",
        str(args.eval_file),
        "--out-json",
        str(ROOT / "ml" / "results" / "round2_pilot_eval_sft.json"),
        "--out-md",
        str(ROOT / "ml" / "results" / "round2_pilot_eval_sft.md"),
    ]
    print("\n[eval] Running held-out evaluation against", args.eval_file)
    res = subprocess.run(cmd, env=env)
    if res.returncode != 0:
        print(f"[eval] Evaluation failed with exit code {res.returncode}.")
        sys.exit(res.returncode)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Self-healing one-command QLoRA download -> train -> eval pipeline."
    )
    parser.add_argument("--model", default="Qwen/Qwen3-4B", help="HF repo ID or local model directory")
    parser.add_argument("--train-file", type=Path, default=Path("ml/data/sft_train.jsonl"))
    parser.add_argument("--eval-file", type=Path, default=Path("ml/data/round2_pilot_eval.jsonl"))
    parser.add_argument("--output-dir", type=Path, default=Path("ml/outputs/skillproof-lora"))
    parser.add_argument("--log-out", type=Path, default=Path("ml/results/qlora_train_log.json"))
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=16)
    parser.add_argument("--max-seq-len", type=int, default=1536)
    parser.add_argument("--use-4bit", action="store_true", default=True)
    parser.add_argument("--no-4bit", action="store_false", dest="use_4bit")
    parser.add_argument("--skip-eval", action="store_true")
    parser.add_argument("--stale-timeout-sec", type=int, default=120)
    parser.add_argument("--max-retries", type=int, default=5)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    env = make_hf_env()

    resolved_model = resilient_download(
        model_id=args.model,
        env=env,
        stale_timeout_sec=args.stale_timeout_sec,
        max_retries=args.max_retries,
    )
    retries = run_training_with_oom_retry(args, resolved_model, env)
    print(f"\n[pipeline] Training finished cleanly (OOM retries: {retries}).")

    if not args.skip_eval:
        run_evaluation(args, resolved_model, env)
    else:
        print("[pipeline] Skipping evaluation (--skip-eval).")

    print("\n[pipeline] Done.")


if __name__ == "__main__":
    main()
