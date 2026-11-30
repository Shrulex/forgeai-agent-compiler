# M7 Demonstrations

Three synthetic corpora now exercise two required domains and a third unrelated domain.

- **Demo 1 — employee policies:** three policy documents in examples/demo_policy/. Brief: Build a policy assistant that answers employee questions from the supplied policies.
- **Demo 2 — parts inventory:** a structured inventory table in examples/demo_inventory/inventory.csv. Brief: Build an inventory assistant that answers stock and price questions from the provided table and performs supported calculations.
- **Demo 3 — unseen municipal domain:** fictional parking permit and curbside operations documents in demos/demo_3_unseen/docs/. Brief: Build a municipal parking assistant that answers questions about permits, fees, loading limits and appeal procedures.

The Demo 3 documents are synthetic and intentionally unrelated to the first two corpora. They are not real ordinances or legal advice.

## Automated acceptance

Run:

    pytest -q tests/integration/test_demo_corpora.py
    pytest -q tests/integration/test_cli_pipeline.py

The corpus tests perform ingestion, zero-LLM profiling, deterministic intake, groundability analysis, source-anchored evaluation generation and agent compilation. They verify the evaluation set is exactly 24 cases and persisted before the agent spec. The CLI test runs the unattended compile-only path against both the inventory and unseen parking domains and checks the saved audit artifacts.

| Demo | Single-document | Multi-document | Refusal traps | Tool cases |
|---|---:|---:|---:|---:|
| Employee policies | 12 | 6 | 6 | 0 |
| Parts inventory | 14 | 0 | 6 | 4 |
| Unseen parking | 12 | 6 | 6 | 0 |

## Full provider-backed demonstration

A compile-only run proves generic corpus processing and agent synthesis, not answer quality. To run the full baseline judge, up to three critic-optimizer rounds and final reporter, configure Ollama or a hosted provider and execute:

    python cli.py compile --brief "Build a municipal parking assistant that answers questions about permits, fees, loading limits and appeal procedures." --docs demos/demo_3_unseen/docs --output demos/demo_3_unseen/artifacts --db data/demo_3_unseen.sqlite3 --auto-answer --max-iterations 3 --no-dense

Use the same CLI with the other two corpus paths and their corresponding briefs. A provider-backed pass rate, optimizer log and final report are a live run result and must not be inferred from deterministic CI tests.
