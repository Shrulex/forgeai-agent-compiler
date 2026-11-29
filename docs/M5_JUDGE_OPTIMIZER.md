# M5 — Hybrid Judge, Critic-Optimizer and Final Reporter

M5 adds the evaluation and bounded self-healing layer required by the ForgeAI engineering plan.

## Hybrid judge

src/judge.py evaluates each response in two layers:

1. Deterministic checks validate the AgentResponse contract, expected ANSWERED/UNSUPPORTED status, exact tool name, count, and expected argument-dictionary comparison, source-document and retrieved-chunk linkage, and citation overlap with retrieved text (RapidFuzz token-set ratio, default threshold 80).
2. For answerable cases that pass deterministic checks, each atomic expected fact receives two binary entailment judgements. The answer/fact order is swapped between the two calls; a fact passes only when both say YES. Unsupported cases are verified without an LLM call.

Failure categories are restricted to retrieval_miss, hallucination, wrong_refusal, tool_misuse, and format_defect.

## Critic-optimizer

src/optimizer.py runs baseline Iteration 0 and up to three candidate rounds against the same locked EvalSet. It maps the most frequent failure category to exactly one retrieval field or one XML prompt block. Hallucination patches also set temperature to zero. The optional LLM critic proposes one short rule for the predetermined target; invalid output falls back to a deterministic rule.

Each candidate produces a unified JSON diff. A candidate is rejected if its aggregate pass rate falls below the best prior score. The Pareto frontier tracks pass rate, deterministic pass rate, token usage (including critic calls) and average latency. The loop stops early when all tests pass, the token budget is reached, or pass-rate improvement is below 2%.

Evaluation records and diffs can be persisted in the existing SQLite test_results and iteration_diffs tables.

## Final reporter

src/reporter.py writes:
- iteration_logs.json — Iteration 0 through Iteration 3 scorecards, failures, diffs and frontier.
- agent_best.json — the selected best specification.
- final_report.md — tool hygiene, token/latency totals, applied diffs and a root-cause entry for each unresolved case.

## Run

    pytest -q tests/unit/test_judge_optimizer.py
    ruff check src/judge.py src/optimizer.py src/reporter.py tests/unit/test_judge_optimizer.py
    ruff format --check src/judge.py src/optimizer.py src/reporter.py tests/unit/test_judge_optimizer.py
