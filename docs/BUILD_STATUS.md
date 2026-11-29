# ForgeAI Build Status

This file is the source of truth for milestone completion. Status changes only after evidence is verified.

## Milestone tracker

| Milestone | Status | Required exit evidence |
|---|---|---|
| M0 — Repository, CI and LLM gateway | Complete (merged) | Merged to main; Python 3.12 clean install, Ruff format/lint, 10 pytest checks |
| M1 — Ingestion, database, hybrid retrieval and tools | Complete (merged) | Merged to main; Python 3.12 CI, 31 parser/database/tool/retrieval tests |
| M2 — Profiler, intake and groundability | Complete (merged) | Merged to main; Python 3.12 CI, 37 tests including M2 tests |
| M3 — Evaluation generation and agent compiler | Complete (merged) | PR #11 merged; 45 tests with Ruff format/lint in CI run 46301925449 |
| M4 — Generic runtime and CLI | Complete (merged) | PR #12 merged; post-merge Python 3.12 CI green in run 46303637611 |
| M5 — Hybrid judge, critic-optimizer and reporter | In progress | Deterministic + semantic judge, five failure classes, position-swapped atomic facts, max-three targeted patch rounds, regression/Pareto protection and three report artifacts |
| M6 — Streamlit workbench | Not started | AppTest and Playwright E2E tests |
| M7 — Demonstrations | Not started | Two complete required demo artifacts plus separate third-domain generalisation run |
| M8 — Hosting | Not started | Live health, demo, fresh-upload and boundary smoke tests |

## M0 verification

- [x] Python 3.12 dependency installation passed on GitHub Actions.
- [x] Ruff formatting and lint passed.
- [x] 10 M0 unit/hygiene tests passed.
- [x] M0 PR #2 merged to main.

## M1 verification

- [x] PDF/CSV/TXT/Markdown ingestion and empty/scanned-PDF handling.
- [x] SQLite schema for runs, documents, evaluation results, diffs and chats.
- [x] Qdrant + FastEmbed CPU vectors and BM25 hybrid retrieval.
- [x] Four isolated tools: CSV lookup, safe calculator, Open-Meteo weather and current date.
- [x] 31 tests passed in GitHub Actions run 46293223895.
- [x] M1 PR #3 merged to main.

## M2 verification

- [x] Deterministic corpus profiler with file statistics, headings, CSV schemas, numeric density and TF-IDF terms.
- [x] Corpus-aware intake with no more than five targeted questions and validated requirements.
- [x] Groundability matrix maps requested scope to document evidence or explicitly requested tools.
- [x] Unsupported requirements are flagged and added to refusal scope.
- [x] Full Python 3.12 suite: 37 tests passed with Ruff format/lint in run 46298036323.
- [x] M2 merged to main through PR #5 and follow-ups #6/#7.

## M3 verification

- [x] Test-first 24-case evaluation generator.
- [x] Standard mix: 10 single-document, 4 multi-document, 6 near-miss refusal, 4 scoped tool cases.
- [x] CSV-only corpora supported with row-aware source-grounded questions.
- [x] Versioned evaluation JSON persistence and declarative agent JSON persistence.
- [x] Six-section system prompt, profiler-derived retrieval settings, output contract and justified tool bindings.
- [x] HR tool-binding boundary tested.
- [x] 45 tests passed with Ruff formatting/lint in PR #11 CI run 46301925449.
- [x] PR #11 merged to main.

## M4 verification

- [x] Generic runtime loads M3 AgentSpec objects and JSON artifacts.
- [x] Runtime retrieves evidence and requires exact retrieved-source quote citations.
- [x] Tool allow-list, argument schema checks and CSV documents-root confinement.
- [x] One tool execution/final-answer cycle; further tool calls rejected.
- [x] One-shot and interactive CLI chat implemented.
- [x] Three-turn CLI regression test verifies response/citation/latency persistence in SQLite.
- [x] Single-document BM25 regression test added; matching tokens remain eligible even when BM25 IDF scores are negative.
- [x] PR #12 merged; post-merge CI run 46303637611 passed formatting, lint and pytest.

## M5 validation

- [ ] Deterministic response-schema, status, retrieval, citation, exact tool-name/count/argument checks.
- [ ] Binary entailment checks for each atomic expected fact, with presentation order swapped.
- [ ] Failure classification: retrieval_miss, hallucination, wrong_refusal, tool_misuse and format_defect.
- [ ] Critic maps failure classes to one retrieval setting or one XML prompt block.
- [ ] Maximum three candidate optimization rounds, unified JSON diffs, critic-token budgeting and fixed EvalSet across all rounds.
- [ ] Aggregate pass-rate regression guard and Pareto frontier.
- [ ] Early stop for full pass, token budget or improvement below 2%.
- [ ] iteration_logs.json, agent_best.json and final_report.md include scorecards, costs, diffs and unresolved-case root causes.
- [ ] Current Python 3.12 CI passes format, lint and all tests.

## Known implementation boundaries

- Ingestion does not perform OCR. Scanned/image-only PDFs are explicitly flagged.
- Profiler lexical TF-IDF and lexical groundability are conservative first-pass signals, not proof of semantic entailment.
- M3 expected facts and evidence IDs are created in Python; optional models only propose question wording.
- M4 runtime treats retrieved document text as untrusted data and validates citations deterministically.
- M5's LLM judge is advisory only after deterministic checks pass; both order-swapped fact judgements must agree YES.
- FastEmbed uses the CPU ONNX model BAAI/bge-small-en-v1.5; no PyTorch dependency is included.

## Milestone closeout protocol

1. Run relevant unit and integration tests locally.
2. Push changes to the milestone branch.
3. Inspect the corresponding GitHub Actions result.
4. Fix every reproducible failure and rerun.
5. Verify artifacts and acceptance evidence.
6. Merge only after the milestone exit criteria are met.
