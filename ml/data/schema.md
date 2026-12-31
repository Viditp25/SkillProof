# SkillProof SFT & Evaluation JSONL Schema

Each line in `train.jsonl` or `eval.jsonl` is a standalone JSON object.
**Rule:** Never fabricate real experiment scores. Example files (`sample_train.jsonl`, `sample_eval.jsonl`) are strictly schema demonstrations.

## SFT Training Row (`sample_train.jsonl`)
```json
{
  "id": "ex-001",
  "repo_id": "owner/repo",
  "file_path": "db.py",
  "start_line": 21,
  "end_line": 27,
  "category": "planted_bug",
  "skill_name": "SQLAlchemy sessions",
  "code_hash": "sha256-of-normalized-ast",
  "is_injection_test": false,
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "{\"explanation_score\": 1, ...}"}
  ]
}
```

## Pilot Evaluation Row (`sample_eval.jsonl`)
```json
{
  "id": "eval-001",
  "repo_id": "owner/repo",
  "file_path": "db.py",
  "file_line_count": 30,
  "start_line": 21,
  "end_line": 27,
  "category": "planted_bug",
  "skill_name": "SQLAlchemy sessions",
  "code_snippet": "def get_session(): ...",
  "question_text": "...",
  "student_answer": "...",
  "human_grade_a": 2,
  "human_grade_b": 2,
  "agreed_grade": 2,
  "agreed_verdict": "SUPPORTED",
  "is_casual_correct": false,
  "is_bug_confirmed_valid_a": true,
  "is_bug_confirmed_valid_b": true,
  "is_injection_test": false,
  "defect_description": "..."
}
```
