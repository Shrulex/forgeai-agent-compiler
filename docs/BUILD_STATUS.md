# ForgeAI Build Status

This tracker distinguishes implemented code, automated checks, provider-backed quality evidence and live hosting.

## Milestone tracker

| Milestone | Implementation | Evidence / external gate |
|---|---|---|
| M0 — Repository and LLM gateway | Implemented | Provider selection, retries, pacing, fallback and token-usage tests are in CI. |
| M1 — Ingestion, storage, retrieval and tools | Implemented | Markdown, text, PDF and CSV ingestion; SQLite; hybrid retrieval; safe CSV lookup and calculator allow-list are covered by unit/integration tests. |
| M2 — Profiler, intake and groundability | Implemented | Corpus-specific profiling, a five-question ceiling, structured requirements, evidence coverage and unsupported-scope tests are present. |
| M3 — Evaluation generator and compiler | Implemented | 24-case suite generated before agent synthesis; procurement distribution is 10 single-document / 4 multi-document / 6 refusal / 4 tool-triggering. |
| M4 — Generic runtime and CLI | Implemented | Agent-spec runtime plus `compile` and `chat` commands; compile-only and provider-backed paths. |
| M5 — Hybrid judge, optimizer and reporter | Implemented | Deterministic and semantic checks, atomic-fact judging, targeted prompt patches, regression guard and maximum three optimizer rounds. |
| M6 — Streamlit workbench | Implemented | Four-tab workbench, safe multi-file upload, run/chat persistence, evaluation review, AppTest and Playwright browser flow. |
| M7 — Demos | Preparation implemented; live quality evidence pending | HR/policy, procurement/inventory and unseen municipal corpora, plus logistics regression fixture. CI prepares locked test sets and compile-only artifacts. Manual provider workflow executes full judge/optimizer when real provider secrets are configured. |
| M8 — Hosting | Deployment path implemented; live hosting pending | Docker, Render deployment workflow and Streamlit secrets docs. No public deployment URL has been verified. |

## Automated acceptance

The test matrix is in `docs/ACCEPTANCE_TEST_MATRIX.md`. Main CI runs Ruff format/lint, Python unit and integration tests, Streamlit AppTest, Chromium/Playwright, all four offline demo preparations and a production Docker build. It optionally repeats the browser test against `FORGEAI_HOSTED_URL` when configured.

Compile-only bundles under `artifacts/demo_preparation/` contain portable profiles, intake questions, requirements, groundability, the immutable 24-case suite, AgentSpec and manifest. They explicitly set runtime scoring to `not_run` and must not be described as quality scores.

## Provider-backed demonstrations

Use **Actions → ForgeAI Provider-Backed Demo Evaluations → Run workflow**. Configure repository secret `GROQ_API_KEY` or `OPENROUTER_API_KEY`. Set repository variable `FORGEAI_PROVIDER` to `groq` or `openrouter`; optional model and fallback variables are listed in `.env.example`.

Choose `all_required` to execute HR/policy, procurement/inventory and unseen municipal corpora, or select one demo. The optional logistics fixture can also be evaluated separately. Each run evaluates the immutable 24-case set, applies at most three optimization rounds, enforces the regression guard, and records versioned `agent_vN.json` files, iteration logs, best agent, final report, scorecards, token/latency metadata and SQLite iteration summaries/diffs. The workflow uploads evidence and commits it under `artifacts/demo_runs/`.

No provider-backed scores or improvements are claimed until this workflow has been run with real credentials and completed successfully.

## Hosting verification still requires an external account

The Render deploy workflow requires repository secrets `RENDER_API_KEY` and `RENDER_SERVICE_ID`; Streamlit Community Cloud requires creating the app and configuring secrets. Set `FORGEAI_HOSTED_URL` only after verifying the public app URL so CI can run the hosted browser smoke test.

No public URL or live deployment is claimed by the repository configuration alone.
