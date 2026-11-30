# ForgeAI Optimization Report

- Best agent: agent_v0.json
- Best pass rate: 9/24 (37.5%)
- Deterministic pass rate: 83.3%
- Total judge tokens: 72638
- Average answer latency: 25206.4 ms
- Stop reason: token_budget_reached

## Iteration scorecards

| Iteration | Agent | Passed | Pass rate | Deterministic | Accepted | Pareto best | Tokens |
|---:|---:|---:|---:|---:|---|---|---:|
| 0 | v0 | 9/24 | 37.5% | 83.3% | True | True | 72638 |

## Tool hygiene

Only the tools listed below are enabled in the best agent. Each has a written justification.
- No tools are enabled.

## Applied unified diffs

No prompt or retrieval patches were applied.
## Remaining unresolved test cases

### TC-002 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-004 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-005 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-006 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-007 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-008 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-009 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-010 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-012 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-013 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-014 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-015 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-016 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-017 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-018 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

## Interpretation

The best agent is selected using the aggregate pass rate with a no-regression gate. The Pareto frontier also tracks deterministic pass rate, token usage, and latency. Unresolved cases are reported explicitly; they are not silently removed from the suite.
