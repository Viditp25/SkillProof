"""Merge a trained LoRA adapter into Qwen3-4B safetensors and print GGUF/Ollama commands."""

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge LoRA adapter into base model")
    parser.add_argument("--base-model", default="Qwen/Qwen3-4B")
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("ml/outputs/skillproof-qwen3-4b-merged"))
    args = parser.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(args.base_model, trust_remote_code=True)
    base_model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        torch_dtype=torch.bfloat16,
        device_map="cpu",
        trust_remote_code=True,
    )
    merged = PeftModel.from_pretrained(base_model, str(args.adapter_dir)).merge_and_unload()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(str(args.output_dir), safe_serialization=True)
    tokenizer.save_pretrained(str(args.output_dir))

    print("\nMerge complete. Next steps for Local Mode (Ollama):")
    print(
        f"1. python llama.cpp/convert_hf_to_gguf.py {args.output_dir} "
        "--outfile ml/outputs/skillproof-qwen3-4b.f16.gguf"
    )
    print(
        "2. llama.cpp/build/bin/llama-quantize "
        "ml/outputs/skillproof-qwen3-4b.f16.gguf "
        "ml/outputs/skillproof-qwen3-4b-q4_k_m.gguf Q4_K_M"
    )
    print("3. cp ml/Modelfile.template ml/outputs/Modelfile")
    print("4. ollama create skillproof-qwen3-4b -f ml/outputs/Modelfile")


if __name__ == "__main__":
    main()
