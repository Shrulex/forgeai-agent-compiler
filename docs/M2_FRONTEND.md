# M2 — Profiler, Intake and Groundability

This milestone implements the compiler front-end described in the ForgeAI engineering plan.

## Modules

- `src/profiler.py`: deterministic folder scan built on the M1 ingestion result; records file types, word/page/row/chunk counts, Markdown/PDF headings, CSV schemas, numeric density and TF-IDF terms. It recommends row-level handling for numeric CSVs, 180-token hybrid chunks for policy-like corpora, and 512-token overlapping chunks for narrative corpora.
- `src/intake.py`: accepts a brief and compact corpus profile, asks no more than five profile-grounded questions, accepts supplied answers, and emits a Pydantic-validated `IntakeRequirements` object. Optional LLM questions are schema-validated; malformed LLM output falls back to deterministic questions. `auto_answer=True` skips LLM calls.
- `src/groundability.py`: maps requested scope/topics to document IDs and tool schemas, flags unmatched requests, and provides a helper to append those requests to the refusal boundary.

## Important boundary

M2 does not yet compile an agent or generate evaluation cases. The profiler uses deterministic TF-IDF and lexical evidence; lexical overlap is a conservative first-pass coverage signal, not semantic proof. Later evaluation and judging milestones must validate answer-level entailment.

## Run tests

```bash
pytest -q tests/unit/test_m2_frontend.py
ruff check src/profiler.py src/intake.py src/groundability.py tests/unit/test_m2_frontend.py
ruff format --check src/profiler.py src/intake.py src/groundability.py tests/unit/test_m2_frontend.py
```
