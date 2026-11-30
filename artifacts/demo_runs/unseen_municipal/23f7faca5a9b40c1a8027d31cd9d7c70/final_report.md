# ForgeAI Optimization Report

- Best agent: agent_v0.json
- Best pass rate: 6/24 (25.0%)
- Deterministic pass rate: 79.2%
- Total judge tokens: 77429
- Average answer latency: 24560.7 ms
- Stop reason: token_budget_reached

## Iteration scorecards

| Iteration | Agent | Passed | Pass rate | Deterministic | Accepted | Pareto best | Tokens |
|---:|---:|---:|---:|---:|---|---|---:|
| 0 | v0 | 6/24 | 25.0% | 79.2% | True | True | 77429 |

## Tool hygiene

Only the tools listed below are enabled in the best agent. Each has a written justification.
- No tools are enabled.

## Applied unified diffs

No prompt or retrieval patches were applied.
## Remaining unresolved test cases

### TC-001 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-002 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-003 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-004 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-005 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-006 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-007 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-008 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-009 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-010 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-011 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-012 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-013 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-014 — hallucination

Root cause: One or more atomic expected facts were not entailed.

Deterministic checks passed: True.

### TC-015 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-016 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-017 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

### TC-018 — wrong_refusal

Root cause: The case is answerable, but the agent refused it.

Deterministic checks passed: False.

## Interpretation

The best agent is selected using the aggregate pass rate with a no-regression gate. The Pareto frontier also tracks deterministic pass rate, token usage, and latency. Unresolved cases are reported explicitly; they are not silently removed from the suite.
