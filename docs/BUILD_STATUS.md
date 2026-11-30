# ForgeAI Build Status

This file records repository implementation and the evidence currently available. "Code merged" is not the same as "externally deployed" or "live model benchmark completed".

## Milestone tracker

| Milestone | Status on current branch | Evidence / remaining boundary |
|---|---|---|
| M0 — Repository, CI and LLM gateway | Complete | Merged foundation; provider gateway, retry/fallback and secret-hygiene tests |
| M1 — Ingestion, database, hybrid retrieval and tools | Complete | Parser/database/tool/retrieval coverage; local Qdrant and BM25 implementation |
| M2 — Profiler, intake and groundability | Complete | Deterministic corpus profile, five-question ceiling, evidence coverage and unsupported-scope tests |
| M3 — Evaluation generation and agent compiler | Complete | Test-first, versioned 24-case suites; declarative agent JSON and tool-binding tests |
| M4 — Generic runtime and CLI | Complete | Generic AgentSpec runtime, evidence citations, scoped tool execution and CLI tests |
| M5 — Hybrid judge, critic-optimizer and reporter | Complete; CI verified | Deterministic + atomic-fact judge, five failure classes, up to three rounds, regression guard, Pareto tracking and three artifacts |
| M6 — Streamlit workbench | Implemented; acceptance tests added | Full UI path now includes runtime, judge, optimizer and downloads; AppTest + Playwright smoke tests are part of CI |
| M7 — Synthetic cross-domain demonstrations | Fixtures + compiler acceptance implemented | Policy and inventory corpora are checked through 24-case generation and agent compilation; live provider-backed answer quality remains unmeasured |
| M8 — Hosting | Container/Render configuration implemented | Docker build is validated in CI; a public Render deployment and hosted smoke tests require access to the hosting account and remain unverified |

## Verification record

- M0–M4 implementation and prior milestone evidence are recorded in the original sections below.
- M5 CI correction PR #23 was merged to `main` at `15632da80309670981fbfe7129d09d416694fd06`.
- CI run [46337810106](https://github.com/Shrulex/forgeai-agent-compiler/actions/runs/46337810106) passed on that merge commit: Ruff formatting, Ruff lint, and `pytest -q` (**69 passed**).
- The acceptance-closeout branch adds AppTest and Playwright workbench smoke coverage, automated policy/inventory compiler checks, collision-safe uploads, and a full UI path through M5 evaluation/optimization. The new commit is not counted as CI-verified until its own workflow run passes.

## M5 implementation checks

- [x] Deterministic response schema, status, retrieval, citation, exact tool-name/count/argument checks.
- [x] Binary entailment checks for each atomic expected fact, with presentation order swapped.
- [x] Failure classification: retrieval_miss, hallucination, wrong_refusal, tool_misuse and format_defect.
- [x] Critic targets one retrieval setting or one prompt block.
- [x] Maximum three candidate optimization rounds, unified JSON diffs, token budget and fixed EvalSet.
- [x] Aggregate pass-rate regression gate and Pareto frontier.
- [x] Early stop on full pass, token budget or improvement below 2%.
- [x] iteration_logs.json, agent_best.json and final_report.md generation.
- [x] M5 unit tests and the 69-test Python 3.12 CI run passed.

## M6 acceptance scope

- [x] Profile, requirements intake, groundability and pre-compilation evaluation generation in Streamlit.
- [x] Generic runtime query flow.
- [x] Hybrid judge and bounded optimizer workflow exposed in the UI.
- [x] Download of iteration log, best agent and final report.
- [x] Upload path sanitization and duplicate-name isolation.
- [ ] Provider-backed end-to-end UI run using a real configured model; credentials are not stored in the repository.

## M7 acceptance scope

- [x] Policy and inventory demo corpora committed.
- [x] Test path verifies each corpus through ingestion, profiling, intake, groundability, 24-case evaluation generation and agent compilation.
- [ ] Live model answers, semantic judge scores and optimizer reports from a real provider run; do not treat synthetic test fixtures as benchmark results.

## M8 acceptance scope

- [x] Dockerfile, .dockerignore and Render blueprint are committed.
- [x] CI builds the production Docker image.
- [ ] Public service deployment, live health verification, fresh-upload smoke test and boundary test; requires an authorized hosting account.

## Known implementation boundaries

- Ingestion does not perform OCR. Scanned/image-only PDFs are explicitly flagged.
- Profiler lexical TF-IDF and lexical groundability are conservative first-pass signals, not proof of semantic entailment.
- M3 expected facts and evidence IDs are created in Python; optional models only propose question wording.
- M4 runtime treats retrieved document text as untrusted data and validates citations deterministically.
- M5's LLM judge is applied only after deterministic checks pass; both order-swapped fact judgements must agree YES. Without a judge provider, its fallback is exact normalized-text matching.
- FastEmbed uses the CPU ONNX model BAAI/bge-small-en-v1.5; no PyTorch dependency is included.

## Historical M0–M4 evidence

M0–M4 were merged and validated in the prior PRs and workflow runs described in their milestone PR histories. Their detailed historical checklists remain in the original milestone documentation: `docs/M2_FRONTEND.md`, `docs/M3_EVALUATION_AND_COMPILER.md`, and `docs/M4_RUNTIME_AND_CLI.md`.
