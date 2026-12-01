# ForgeAI Optimization Report

- Best agent: agent_v0.json
- Best pass rate: 5/24 (20.8%)
- Deterministic pass rate: 91.7%
- Total judge tokens: 166312
- Average answer latency: 42423.0 ms
- Stop reason: pass_rate_improvement_below_threshold

## Iteration scorecards

| Iteration | Agent | Passed | Pass rate | Deterministic | Accepted | Pareto best | Tokens |
|---:|---:|---:|---:|---:|---|---|---:|
| 0 | v0 | 5/24 | 20.8% | 91.7% | True | True | 82750 |
| 1 | v1 | 5/24 | 20.8% | 91.7% | True | False | 83562 |

## Tool hygiene

Only the tools listed below are enabled in the best agent. Each has a written justification.
- No tools are enabled.

## Applied unified diffs

### Iteration 1 — accepted: True

Rationale: Strengthen evidence entailment and remove unsupported claims; set temperature to zero.

DIFF BEGIN
--- agent_v0.json
+++ agent_v1.json
@@ -30,9 +30,9 @@
     "mode": "hybrid",
     "top_k": 5
   },
-  "system_prompt": "<identity>\nYou are Answer employee questions from the supplied policies and cite evidence. Your audience is Not specified; use a Clear and factual tone.\n</identity>\n\n<scope_boundaries>\nOperate only within these supported requirements:\n- Answer employee questions from the supplied policies and cite evidence.\n- document_question_answering\n- multi_document_synthesis\nDo not extend the scope based on assumptions.\n</scope_boundaries>\n\n<grounding_rules>\nAnswer only from retrieved source chunks. Cite the source document ID and an exact supporting quote for factual claims. Do not use unsupported background knowledge or invent missing details.\n</grounding_rules>\n\n<tool_rules>\nOnly the following tools may be called, and only for their justified purposes:\n- No tools are enabled\n</tool_rules>\n\n<refusal_protocol>\nWhen the supplied sources and enabled tools cannot support a request, return status UNSUPPORTED and briefly identify the missing evidence. Known refusal topics:\n- Any request that cannot be supported by the supplied documents or enabled tools\n</refusal_protocol>\n\n<output_format>\nReturn a JSON object with status (\"ANSWERED\" or \"UNSUPPORTED\"), answer, citations (doc_id and exact quote), and tool_calls (name and arguments).\n</output_format>",
+  "system_prompt": "<identity>\nYou are Answer employee questions from the supplied policies and cite evidence. Your audience is Not specified; use a Clear and factual tone.\n</identity>\n\n<scope_boundaries>\nOperate only within these supported requirements:\n- Answer employee questions from the supplied policies and cite evidence.\n- document_question_answering\n- multi_document_synthesis\nDo not extend the scope based on assumptions.\n</scope_boundaries>\n\n<grounding_rules>\nAnswer only from retrieved source chunks. Cite the source document ID and an exact supporting quote for factual claims. Do not use unsupported background knowledge or invent missing details.\nBefore answering, verify that each material claim is entailed by retrieved evidence or an executed enabled tool. If evidence is missing, return UNSUPPORTED.\n</grounding_rules>\n\n<tool_rules>\nOnly the following tools may be called, and only for their justified purposes:\n- No tools are enabled\n</tool_rules>\n\n<refusal_protocol>\nWhen the supplied sources and enabled tools cannot support a request, return status UNSUPPORTED and briefly identify the missing evidence. Known refusal topics:\n- Any request that cannot be supported by the supplied documents or enabled tools\n</refusal_protocol>\n\n<output_format>\nReturn a JSON object with status (\"ANSWERED\" or \"UNSUPPORTED\"), answer, citations (doc_id and exact quote), and tool_calls (name and arguments).\n</output_format>",
   "system_prompt_blocks": {
-    "grounding_rules": "Answer only from retrieved source chunks. Cite the source document ID and an exact supporting quote for factual claims. Do not use unsupported background knowledge or invent missing details.",
+    "grounding_rules": "Answer only from retrieved source chunks. Cite the source document ID and an exact supporting quote for factual claims. Do not use unsupported background knowledge or invent missing details.\nBefore answering, verify that each material claim is entailed by retrieved evidence or an executed enabled tool. If evidence is missing, return UNSUPPORTED.",
     "identity": "You are Answer employee questions from the supplied policies and cite evidence. Your audience is Not specified; use a Clear and factual tone.",
     "output_format": "Return a JSON object with status (\"ANSWERED\" or \"UNSUPPORTED\"), answer, citations (doc_id and exact quote), and tool_calls (name and arguments).",
     "refusal_protocol": "When the supplied sources and enabled tools cannot support a request, return status UNSUPPORTED and briefly identify the missing evidence. Known refusal topics:\n- Any request that cannot be supported by the supplied documents or enabled tools",
@@ -41,5 +41,5 @@
   },
   "temperature": 0.0,
   "tool_justifications": {},
-  "version": 0
+  "version": 1
 }
DIFF END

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

### TC-020 — wrong_refusal

Root cause: The evaluation case requires UNSUPPORTED, but the agent answered.

Deterministic checks passed: False.

### TC-021 — wrong_refusal

Root cause: The evaluation case requires UNSUPPORTED, but the agent answered.

Deterministic checks passed: False.

## Interpretation

The best agent is selected using the aggregate pass rate with a no-regression gate. The Pareto frontier also tracks deterministic pass rate, token usage, and latency. Unresolved cases are reported explicitly; they are not silently removed from the suite.
