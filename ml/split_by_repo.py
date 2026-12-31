"""Repo-level anti-leak train/held-out split with AST/hash fork deduplication.

Default split follows the SkillProof pilot design: 15 train repos / 5 held-out repos.
"""

import argparse
import ast
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path


def normalized_ast_hash(code: str) -> str:
    """Compute a whitespace/comment-invariant AST dump hash for template dedup."""
    try:
        tree = ast.parse(code)
        payload = ast.dump(tree, annotate_fields=True, include_attributes=False)
    except SyntaxError:
        payload = " ".join(code.split())
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def split_dataset(
    input_path: Path,
    train_out: Path,
    eval_out: Path,
    held_out_repos: int = 5,
    seed: int = 42,
) -> dict[str, int]:
    rows = load_jsonl(input_path)

    # Deduplicate identical code snippets across forks/templates
    seen_hashes: set[str] = set()
    deduped: list[dict] = []
    duplicates_removed = 0
    for row in rows:
        code_sig = row.get("code_hash") or normalized_ast_hash(
            str(row.get("code_snippet", json.dumps(row.get("messages", ""))))
        )
        if code_sig in seen_hashes:
            duplicates_removed += 1
            continue
        seen_hashes.add(code_sig)
        deduped.append(row)

    by_repo: dict[str, list[dict]] = defaultdict(list)
    for row in deduped:
        by_repo[str(row.get("repo_id", "unknown"))].append(row)

    repo_ids = sorted(by_repo.keys())
    rng = random.Random(seed)
    rng.shuffle(repo_ids)

    n_eval = min(held_out_repos, max(1, len(repo_ids) // 4)) if len(repo_ids) > 1 else 0
    eval_repo_set = set(repo_ids[:n_eval])

    train_rows: list[dict] = []
    eval_rows: list[dict] = []
    for rid, r_rows in by_repo.items():
        if rid in eval_repo_set:
            eval_rows.extend(r_rows)
        else:
            train_rows.extend(r_rows)

    write_jsonl(train_out, train_rows)
    write_jsonl(eval_out, eval_rows)

    return {
        "input_rows": len(rows),
        "duplicates_removed": duplicates_removed,
        "total_repos": len(repo_ids),
        "train_repos": len(repo_ids) - len(eval_repo_set),
        "eval_repos": len(eval_repo_set),
        "train_rows": len(train_rows),
        "eval_rows": len(eval_rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Repo-level anti-leak dataset splitter")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--train-out", type=Path, default=Path("ml/data/train.jsonl"))
    parser.add_argument("--eval-out", type=Path, default=Path("ml/data/eval.jsonl"))
    parser.add_argument("--held-out-repos", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    stats = split_dataset(
        input_path=args.input,
        train_out=args.train_out,
        eval_out=args.eval_out,
        held_out_repos=args.held_out_repos,
        seed=args.seed,
    )
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
