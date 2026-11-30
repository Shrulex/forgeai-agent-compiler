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
| M7 — Demonstrations | Preparation implemented; optimized acceptance pending | Baseline scorecards exist: HR 9/24 (37.5%, 72,638 tokens), procurement 5/24 (20.8%, 60,978 tokens), municipal 6/24 (25%, 77,429 tokens). All three baseline runs stopped before optimization because the 32k token budget was too small. PR #34 fixed the LLM usage-property crash and raised the budget. The next run hit Groq HTTP 429 after the three baselines had consumed 211,045 tokens, exceeding the published 200k/day Free quota. PR #35 improves fact extraction, refusal-topic generation, mandatory tool rules, and manual one-demo-at-a-time quota-safe runs. |
| M8 — Hosting | Render deployment, hosted browser acceptance, Docker build, and non-root container smoke test passed; hosted inference credential still needs confirmation | Main CI #46365834594 passed formatting, lint, unit/integration and local browser tests, the hosted Playwright journey, deterministic demo preparation, production Docker build, and non-root container smoke test. Render's latest deploy `dep-dc6hc75g1s2s73cio3s0` for commit `a8cb1f1` reached `live`. The service has PROVIDER, GROQ_BASE_URL, GROQ_MODEL, GROQ_TPM=6000, and GROQ_MIN_INTERVAL_SECONDS=12 configured. The Render-specific GROQ_API_KEY still needs confirmation for live inference in the hosted workbench. |

## Automated acceptance matrix

Main CI runs Ruff formatting and lint, unit and integration tests, Streamlit AppTest, Chromium/Playwright browser acceptance, four deterministic demo preparations (three required domains plus logistics), and a production Docker build.

The hosted test waits for /_stcore/health, opens the public app, checks all four tabs, uploads a CSV and text file, profiles the corpus, confirms requirements, runs groundability, generates 24 cases, compiles an AgentSpec, and checks a narrow viewport.

## Provider-backed M7 evaluations

The workflow is [ForgeAI Provider-Backed Demo Evaluations](https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml).

Required configuration:

- GitHub Actions secret: GROQ_API_KEY or OPENROUTER_API_KEY.
- Repository variable: FORGEAI_PROVIDER=groq or openrouter.
- Optional model variables default to openai/gpt-oss-20b for Groq and openrouter/free for OpenRouter.

The workflow runs the locked 24-case suite for the selected demo, evaluates the baseline, applies the requested bounded optimizer rounds, enforces regression protection, and uploads/commits refreshed suites under artifacts/demo_preparation/ and artifacts/demo_runs/. It supports manual dispatch and a daily scheduled run; on Groq Free, it selects one unfinished required demo per day with one optimizer round.

The workflow does not run on every code push. It defaults to the HR Policy demo and one optimizer round for manual runs, and schedules one unfinished required domain per day at 00:15 UTC. It stops scheduled model work once all three completed manifests exist. The all_required option needs a higher-quota account. M7 is not complete until all three required demo reports exist and each run has runtime_status: completed.

An earlier 404 caused by an empty model environment value was fixed in PR #32. The later baseline runs generated scorecards but stopped at token_budget_reached, and the report writer was corrected in PR #34. A subsequent rerun received HTTP 429 after the three baseline reports totalled 211,045 tokens, above Groq Free's published 200,000-token/day allowance for GPT-OSS 20B. PR #35 adds conservative pacing, explicit quota diagnostics, and evaluation-case/tool-prompt corrections. M7 remains open until one optimized run per domain completes.

## Hosting and runtime configuration

Render service:

- URL: https://forgeai-agent-compiler-bj0a.onrender.com
- Dashboard: https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g
- Service ID: srv-dc6fultg1s2s73ce2k2g
- Health path: /_stcore/health
- Plan: Free; filesystem and SQLite history are ephemeral.

Render currently has PROVIDER, GROQ_BASE_URL, GROQ_MODEL, GROQ_TPM, and GROQ_MIN_INTERVAL_SECONDS configured. Add GROQ_API_KEY as a Render secret before expecting live inference inside the hosted app. Do not copy or expose the GitHub Actions secret in repository files; GitHub and Render maintain separate secret stores. GitHub Actions secrets and Render service secrets are separate stores.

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
