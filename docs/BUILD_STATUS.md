# ForgeAI Build and Release Status

This tracker separates implementation, automated test evidence, live provider evaluation, and hosting verification. A feature being present in source code does not by itself mean its live acceptance gate has passed.

## Milestone tracker

| Milestone | Implementation | Current verification |
|---|---|---|
| M0 — Foundation and LLM gateway | Implemented | Provider selection, retry handling, optional fallback, pacing, usage telemetry, and configuration tests run in CI. Empty model environment variables now fall back to the provider default. |
| M1 — Ingestion, storage, retrieval and tools | Implemented | Markdown, text, PDF, CSV, SQLite, hybrid retrieval, allow-listed CSV lookup, and calculator coverage in unit/integration tests. |
| M2 — Profiler, intake and groundability | Implemented | Corpus-aware profiling, five-question ceiling, structured requirements, evidence coverage, and unsupported-scope tests. |
| M3 — Evaluation generator and compiler | Implemented | Locked 24-case suites are generated before AgentSpec compilation; procurement has a dedicated tool-triggering distribution. |
| M4 — Generic runtime and CLI | Implemented | Generic AgentSpec runtime, citation validation, allow-listed tool execution, and compile/chat CLI commands. |
| M5 — Hybrid judge, optimizer, reporter | Implemented | Deterministic and semantic judging, targeted prompt/config patches, bounded three-round optimizer, regression protection, scorecards, and audit output. |
| M6 — Streamlit workbench | Implemented | Four-tab workbench, built-in corpus selector, manual multi-file upload, AppTest, and Playwright browser acceptance. |
| M7 — Demonstrations | Preparation implemented; live scores require successful provider-backed runs | Three 24-case suites are reproducibly prepared. The first provider run failed because the workflow passed an empty Groq model ID. PR #32 fixed blank-model fallback and passed CI; automatic retry is wired to relevant pushes on main. |
| M8 — Hosting | Render service created and reports live | Render Docker build/deploy reached live. Hosted health and browser acceptance run in main CI. The Render service still needs its own GROQ_API_KEY secret for live model calls. |

## Automated acceptance matrix

Main CI runs Ruff formatting and lint, unit and integration tests, Streamlit AppTest, Chromium/Playwright browser acceptance, four deterministic demo preparations (three required domains plus logistics), and a production Docker build.

The hosted test waits for /_stcore/health, opens the public app, checks all four tabs, uploads a CSV and text file, profiles the corpus, confirms requirements, runs groundability, generates 24 cases, compiles an AgentSpec, and checks a narrow viewport.

## Provider-backed M7 evaluations

The workflow is [ForgeAI Provider-Backed Demo Evaluations](https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml).

Required configuration:

- GitHub Actions secret: GROQ_API_KEY or OPENROUTER_API_KEY.
- Repository variable: FORGEAI_PROVIDER=groq or openrouter.
- Optional model variables default to openai/gpt-oss-20b for Groq and openrouter/free for OpenRouter.

The workflow runs the locked 24-case suites, evaluates each baseline, applies at most three optimizer rounds, enforces regression protection, and uploads/commits scorecards and audit files under artifacts/demo_runs/.

The workflow runs manually and automatically after relevant pushes to main. It is not complete until all three required demo reports exist and each run has runtime_status: completed.

The previous run is retained as failure evidence: all three demo attempts returned Groq HTTP 404 because the model environment value was present but empty. The root fix treats empty environment values as unset, and the workflow now supplies explicit model defaults. The automatic retry is the evidence gate for closing M7.

## Hosting and runtime configuration

Render service:

- URL: https://forgeai-agent-compiler-bj0a.onrender.com
- Dashboard: https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g
- Service ID: srv-dc6fultg1s2s73ce2k2g
- Health path: /_stcore/health
- Plan: Free; filesystem and SQLite history are ephemeral.

Render currently has PROVIDER, GROQ_BASE_URL, and GROQ_MODEL configured. Add GROQ_API_KEY as a Render secret before expecting live inference inside the hosted app. GitHub Actions secrets and Render service secrets are separate stores.

## Release verification links

- [Main CI runs](https://github.com/Shrulex/forgeai-agent-compiler/actions)
- [Provider-backed M7 runs](https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml)
- [Render dashboard](https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g)
- [Live demo](https://forgeai-agent-compiler-bj0a.onrender.com)
- [Live demo launch file](../LIVE_DEMO.md)

## Completion criteria

M7 is closed only after the three required provider-backed evaluations finish, their scorecards and final reports are retained, and their failures are reviewed.

M8 is closed only after Render reports the service live, the public health endpoint responds, the hosted Playwright journey succeeds, and the app's provider configuration is verified without exposing secrets.

A compile-only manifest, a successful Docker build, or a queued deployment is not sufficient evidence for either milestone.
