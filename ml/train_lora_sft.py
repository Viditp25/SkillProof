"""Model-agnostic LoRA / QLoRA SFT training script (PEFT + TRL, Adaption-compatible).

Works with any causal LM passed via --model <hf-repo-or-local-path>
(e.g., Qwen3, Qwen2.5, Llama-3, Gemma-3, Mistral, Phi, DeepSeek).

Usage:
    python ml/train_lora_sft.py \
        --model Qwen/Qwen3-4B \
        --train-file ml/data/sft_train.jsonl \
        --output-dir ml/outputs/skillproof-lora \
        --log-out ml/results/qlora_train_log.json \
        --use-4bit
"""

import argparse
import inspect
import json
import os
import time
from pathlib import Path

# Avoid Windows hf_xet / symlink stalls before importing huggingface_hub/transformers
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_ENABLE_HF_TRANSFER", "0")

PREFERRED_LORA_MODULES = [
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Model-agnostic QLoRA SFT trainer for SkillProof")
    parser.add_argument("--model", default="Qwen/Qwen3-4B", help="HF repo ID or local path")
    parser.add_argument("--train-file", type=Path, default=Path("ml/data/sft_train.jsonl"))
    parser.add_argument("--output-dir", type=Path, default=Path("ml/outputs/skillproof-lora"))
    parser.add_argument("--log-out", type=Path, default=Path("ml/results/qlora_train_log.json"))
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=16)
    parser.add_argument("--max-seq-len", type=int, default=1536)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--use-4bit", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Validate dataset schema only")
    return parser.parse_args()


def detect_target_modules(model) -> list[str] | str:
    """Detect standard attention/MLP projection layers, falling back to PEFT 'all-linear'."""
    linear_names: set[str] = set()
    for name, module in model.named_modules():
        cls_name = module.__class__.__name__
        if "Linear" in cls_name:
            leaf = name.split(".")[-1]
            if leaf != "lm_head":
                linear_names.add(leaf)
    matched = [m for m in PREFERRED_LORA_MODULES if m in linear_names]
    if matched:
        return matched
    return "all-linear"


def format_chat_messages(tokenizer, messages: list[dict[str, str]]) -> str:
    """Apply tokenizer chat_template when available, else use a clean role-tagged fallback."""
    if getattr(tokenizer, "chat_template", None):
        try:
            return tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=False
            )
        except Exception:
            pass
    parts: list[str] = []
    for msg in messages:
        role = msg.get("role", "user").upper()
        content = msg.get("content", "")
        parts.append(f"### {role}\n{content}\n")
    eos = getattr(tokenizer, "eos_token", "") or ""
    return "\n".join(parts) + eos


def main() -> None:
    args = parse_args()
    rows = [
        json.loads(line)
        for line in args.train_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    print(f"Loaded {len(rows)} training examples from {args.train_file}")
    if args.dry_run:
        assert all("messages" in r and isinstance(r["messages"], list) for r in rows)
        print("Dry-run schema validation passed.")
        return

    import torch
    from datasets import Dataset
    from peft import LoraConfig, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    print(f"Model: {args.model}")
    print(f"CUDA available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")
        torch.cuda.reset_peak_memory_stats()

    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        if tokenizer.eos_token is not None:
            tokenizer.pad_token = tokenizer.eos_token
        else:
            tokenizer.add_special_tokens({"pad_token": "[PAD]"})

    quant_config = None
    if args.use_4bit:
        quant_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )

    load_kwargs = {
        "quantization_config": quant_config,
        "device_map": "auto",
        "trust_remote_code": True,
    }
    sig_params = inspect.signature(AutoModelForCausalLM.from_pretrained).parameters
    if "dtype" in sig_params:
        load_kwargs["dtype"] = torch.bfloat16
    else:
        load_kwargs["torch_dtype"] = torch.bfloat16

    model = AutoModelForCausalLM.from_pretrained(args.model, **load_kwargs)
    model.config.use_cache = False
    if args.use_4bit:
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)

    target_modules = detect_target_modules(model)
    print(f"Detected LoRA target_modules: {target_modules}")

    lora_config = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=target_modules,
    )

    dataset = Dataset.from_list(
        [{"text": format_chat_messages(tokenizer, r["messages"])} for r in rows]
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    sft_params = inspect.signature(SFTConfig.__init__).parameters
    sft_kwargs = {
        "output_dir": str(args.output_dir),
        "num_train_epochs": args.epochs,
        "per_device_train_batch_size": args.batch_size,
        "gradient_accumulation_steps": args.grad_accum,
        "learning_rate": args.lr,
        "bf16": True,
        "logging_steps": 5,
        "save_strategy": "epoch",
        "dataset_text_field": "text",
        "gradient_checkpointing": True,
        "gradient_checkpointing_kwargs": {"use_reentrant": False},
        "optim": "paged_adamw_8bit" if args.use_4bit else "adamw_torch",
        "report_to": "none",
    }
    if "max_length" in sft_params:
        sft_kwargs["max_length"] = args.max_seq_len
    elif "max_seq_length" in sft_params:
        sft_kwargs["max_seq_length"] = args.max_seq_len

    sft_config = SFTConfig(**sft_kwargs)

    trainer_params = inspect.signature(SFTTrainer.__init__).parameters
    trainer_kwargs = {
        "model": model,
        "args": sft_config,
        "train_dataset": dataset,
        "peft_config": lora_config,
    }
    if "processing_class" in trainer_params:
        trainer_kwargs["processing_class"] = tokenizer
    else:
        trainer_kwargs["tokenizer"] = tokenizer

    trainer = SFTTrainer(**trainer_kwargs)
    t0 = time.perf_counter()
    trainer.train()
    train_sec = round(time.perf_counter() - t0, 1)

    peak_vram_mb = (
        round(torch.cuda.max_memory_allocated() / (1024**2), 1)
        if torch.cuda.is_available()
        else 0.0
    )

    trainer.save_model(str(args.output_dir))
    tokenizer.save_pretrained(str(args.output_dir))

    log_history = trainer.state.log_history
    losses = [float(x["loss"]) for x in log_history if "loss" in x]
    summary = {
        "model": args.model,
        "target_modules": target_modules,
        "train_file": str(args.train_file),
        "n_examples": len(rows),
        "epochs": args.epochs,
        "lr": args.lr,
        "batch_size": args.batch_size,
        "grad_accum": args.grad_accum,
        "max_seq_len": args.max_seq_len,
        "use_4bit": args.use_4bit,
        "train_time_sec": train_sec,
        "peak_vram_mb": peak_vram_mb,
        "start_loss": losses[0] if losses else None,
        "final_loss": losses[-1] if losses else None,
        "adapter_dir": str(args.output_dir),
        "log_history": log_history,
    }
    args.log_out.parent.mkdir(parents=True, exist_ok=True)
    args.log_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (args.output_dir / "training_log.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print("\n=== QLORA TRAINING COMPLETE ===")
    print(json.dumps({k: v for k, v in summary.items() if k != "log_history"}, indent=2))


if __name__ == "__main__":
    main()
