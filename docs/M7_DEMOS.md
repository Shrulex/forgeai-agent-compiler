# M7 Demonstrations

ForgeAI keeps synthetic demo sources separate from the generic compiler. It includes the two required assignment domains, a third unseen domain and an additional logistics regression fixture.

## Demo 1 — HR policies

Source corpus: `examples/demo_policy/` (leave, expense and security policies, plus a synthetic employee-handbook PDF). The locked evaluation suite targets 12 single-document cases, 6 multi-document cases and 6 near-miss refusal cases.

Run ID: `policy`.

## Demo 2 — Procurement

Source corpus: `examples/demo_inventory/` (inventory CSV, synthetic supplier quote PDF and supplier terms PDF). The agent must justify `csv_lookup` and `calculator`. The locked evaluation suite must contain exactly 10 single-document, 4 multi-document, 6 refusal and 4 tool-triggering cases.

Run ID: `inventory`.

## Demo 3 — Unseen-domain generalization

Source corpus: `demos/demo_3_unseen/docs/`, describing a fictional Harborlight City parking/curbside program. The sources are synthetic and not real ordinances or legal advice. The evaluation suite targets 12 single-document, 6 multi-document and 6 refusal cases.

Run ID: `unseen_municipal`.

## Additional logistics fixture

The existing `examples/demo_logistics/` corpus remains available as a non-required regression fixture. Its run ID is `logistics`.

## Prepare auditable compile-only artifacts

```bash
python -m scripts.prepare_demos --output artifacts/demo_preparation
```

Each bundle includes a portable profile, requirements, intake questions, groundability report, test-first 24-case evaluation JSON, `agent_v0.json` and manifest. Compile-only preparation does not execute or score agent responses.

CI uploads and commits these deterministic bundles after its quality, browser and Docker checks pass.

## Run provider-backed judge and optimizer

Configure a provider first. Locally, set `PROVIDER=groq` with `GROQ_API_KEY`, or `PROVIDER=openrouter` with `OPENROUTER_API_KEY`, then run:

```bash
python -m scripts.run_demo --demo policy --max-iterations 3 --no-dense
python -m scripts.run_demo --demo inventory --max-iterations 3 --no-dense
python -m scripts.run_demo --demo unseen_municipal --max-iterations 3 --no-dense
```

Or use **Actions → ForgeAI Provider-Backed Demo Evaluations → Run workflow**. The `all_required` selection executes all three required domains. The workflow supports zero to three optimizer rounds and retains all evaluated agent versions, rejected candidates, scorecards, full iteration logs, final report, provider usage and SQLite diffs under `artifacts/demo_runs/`.

Only real provider-backed runs may be reported as answer-quality results. No compile-only preparation artifact is a benchmark score.


## Try the demo directly in the deployed workbench

The Factory Compiler tab includes a **Corpus source** selector for the HR policies, procurement and unseen municipal corpora. Selecting one loads the committed synthetic sources and a suggested brief into a fresh temporary project. This gives a reviewer a zero-download route to the three demonstrations; manual multi-file uploads remain supported.

For scored demonstrations, run **Actions → ForgeAI Provider-Backed Demo Evaluations** with a configured Groq or OpenRouter repository secret. Compile-only artifacts are preparation evidence, not answer-quality scores.
