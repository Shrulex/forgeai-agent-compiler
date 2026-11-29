# M3 — TDD Evaluation Generator and Agent Compiler

M3 implements the test-first synthesis stage and declarative agent-definition compiler.

## Evaluation generation

`src/eval_gen.py` generates exactly 24 evaluation cases before an agent specification can be compiled and can write the versioned `eval_set.json` artifact to disk. The standard stratification is:

- 10 single-document factual questions
- 4 multi-document synthesis questions
- 6 near-miss unsupported/refusal traps
- 4 tool-triggering questions when M2 has justified tools

When no tools are justified, the four tool slots are redistributed to factual and multi-document cases. If the corpus cannot support the required factual pairs, generation fails closed instead of creating unsupported ground truth.

Expected facts are copied from extracted source sentences; tool cases derive their expected facts from structured CSV rows. Near-miss traps contain no answer sources or positive facts and require `UNSUPPORTED`.

The optional LLM call writes questions only. Python retains ownership of evidence IDs and expected facts, verifies all candidate IDs and topic/evidence overlap, and falls back to deterministic questions if the response is invalid or unavailable.

## Agent definition

`src/generator.py` compiles `agent_v0.json` from the M2 requirements, corpus profile, coverage matrix and locked evaluation set. The prompt is divided into six XML-style blocks:

1. `identity`
2. `scope_boundaries`
3. `grounding_rules`
4. `tool_rules`
5. `refusal_protocol`
6. `output_format`

Only tools both requested by intake and supported by the M2 coverage matrix are bound. Every bound tool has a written justification. Retrieval settings come from the deterministic profiler.

## Prompt templates and tests

- `prompts/eval_gen/1/generate.md`
- `prompts/agent_gen/1/generate.md`
- `tests/unit/test_m3_compiler.py`

Run:

```bash
pytest -q tests/unit/test_m3_compiler.py
ruff check src/eval_gen.py src/generator.py tests/unit/test_m3_compiler.py
ruff format --check src/eval_gen.py src/generator.py tests/unit/test_m3_compiler.py
```

M3 does not yet execute generated agents. Generic runtime and CLI execution belong to M4.
