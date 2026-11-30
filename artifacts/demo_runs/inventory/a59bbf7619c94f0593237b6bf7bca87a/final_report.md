# ForgeAI Optimization Report

- Best agent: agent_v0.json
- Best pass rate: 5/24 (20.8%)
- Deterministic pass rate: 45.8%
- Total judge tokens: 60978
- Average answer latency: 21659.5 ms
- Stop reason: token_budget_reached

## Iteration scorecards

| Iteration | Agent | Passed | Pass rate | Deterministic | Accepted | Pareto best | Tokens |
|---:|---:|---:|---:|---:|---|---|---:|
| 0 | v0 | 5/24 | 20.8% | 45.8% | True | True | 60978 |

## Tool hygiene

Only the tools listed below are enabled in the best agent. Each has a written justification.
- csv_lookup — Requested to support these groundable requirements: Answer supported stock and price questions from the inventory table., tabular_lookup, CSV lookup.
- calculator — Requested to support these groundable requirements: numeric_analysis, numeric calculations.

## Applied unified diffs

No prompt or retrieval patches were applied.
## Remaining unresolved test cases

### TC-001 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-002 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-003 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-004 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-005 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-006 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-007 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-008 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-009 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-010 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-011 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-012 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-013 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-014 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-017 — wrong_refusal

Root cause: The evaluation case requires UNSUPPORTED, but the agent answered.

Deterministic checks passed: False.

### TC-021 — tool_misuse

Root cause: Expected exactly one 'csv_lookup' tool execution; received [].

Deterministic checks passed: False.

### TC-022 — tool_misuse

Root cause: Expected exactly one 'csv_lookup' tool execution; received [].

Deterministic checks passed: False.

### TC-023 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-024 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

## Interpretation

The best agent is selected using the aggregate pass rate with a no-regression gate. The Pareto frontier also tracks deterministic pass rate, token usage, and latency. Unresolved cases are reported explicitly; they are not silently removed from the suite.
