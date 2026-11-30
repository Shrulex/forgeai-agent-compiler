# M7 Demonstrations

The repository contains two deterministic synthetic corpora to exercise domain portability:

- **Policy corpus:** three policy documents in `examples/demo_policy/`. Brief: `Build a policy assistant that answers employee questions from the supplied policies.`
- **Inventory corpus:** structured records in `examples/demo_inventory/inventory.csv`. Brief: `Build an inventory assistant that answers stock and price questions from the provided table and performs supported calculations.`

## Automated acceptance

Run:

```bash
pytest -q tests/integration/test_demo_corpora.py
```

For each corpus, the test performs ingestion, profiling, deterministic intake, groundability analysis, source-anchored evaluation generation, and agent compilation. It verifies exactly 24 test cases are written before compilation and that the compiled agent preserves the expected evaluation count and only justified tools.

Expected suite composition:

| Corpus | Single-document | Multi-document | Refusal traps | Tool cases |
|---|---:|---:|---:|---:|
| Policy | 12 | 6 | 6 | 0 |
| Inventory | 14 | 0 | 6 | 4 |

## Live demonstration walkthrough

1. Run `streamlit run app.py`.
2. Upload one example corpus at a time and enter its brief.
3. Review the profile and answer the corpus-specific intake questions.
4. Run groundability and review unsupported scope.
5. Generate and download the 24-case evaluation JSON before compiling.
6. Compile the agent and query it with grounded and unsupported questions.
7. Run hybrid evaluation and up to three optimizer rounds; inspect the final scorecard and download all three report artifacts.
8. Repeat with the other corpus to demonstrate that the factory is not tied to one domain.

The committed corpora and CI acceptance tests are synthetic fixtures, not benchmark results. No live LLM pass rate, provider cost, or model-quality result is claimed by CI. A real run requires configured provider credentials and should preserve the generated evaluation set and reports for review.
