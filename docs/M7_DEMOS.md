# M7 Demonstrations

Three synthetic corpora exercise domain portability:

- **Policy:** three policy documents in `examples/demo_policy/`.
- **Inventory:** a structured stock CSV in `examples/demo_inventory/`. The CSV-only corpus is intentional so the compiler exercises the one-document, table-lookup and calculator path.
- **Logistics:** dispatch and fleet-safety guides in `examples/demo_logistics/` (third-domain generalisation corpus).

## Prepare compiler artifacts

Run the deterministic preparation pipeline from the repository root:

```bash
python -m scripts.prepare_demos --output artifacts/demo_preparation
```

For each corpus, the command writes a corpus profile, intake questions, requirements, groundability matrix, exactly 24 source-grounded evaluation cases and an `agent_v0.json` specification. It does not call an inference provider. The manifest therefore marks `evaluation_runtime_status` as `not_run`; these files are compiler-preparation evidence, not measured answer quality or optimization results.

## Guided workbench walkthrough

1. Run `streamlit run app.py`.
2. Upload one example corpus at a time.
3. Enter the corresponding brief from `scripts/prepare_demos.py` and profile the corpus.
4. Confirm requirements, review evidence coverage, generate the evaluation set and compile the agent.
5. Configure a supported LLM provider before attempting runtime questions or semantic judging.
6. Ask a grounded and a near-miss unsupported question; inspect the response status, citations and tool output.
7. Repeat with the other corpora and fresh requirements. Do not reuse one agent specification across domains.

A true end-to-end runtime/optimizer demonstration still requires provider credentials and saved response/judge artifacts. Do not describe preparation-only outputs as runtime evaluation results.
