# ForgeAI Build Status

This file is the source of truth for milestone completion. Status changes only after evidence is verified.

## Milestone tracker

| Milestone | Status | Required exit evidence |
|---|---|---|
| M0 — Repository, CI and LLM gateway | Complete (merged) | Merged to main; Python 3.12 clean install, Ruff format/lint, and 10 pytest checks passed |
| M1 — Ingestion, database, hybrid retrieval and tools | Complete (merged) | Python 3.12 CI green; 31 parser, DB, tool and FastEmbed/Qdrant retrieval tests passed |
| M2 — Profiler, intake and groundability | Complete (merged) | Python 3.12 CI green; 37 tests passed, including six M2 profiler/intake/guard tests |
| M3 — Evaluation generation and agent compiler | Final clean-base validation in review | 24-case source-grounded suite, JSON artifact output, schema/tool-hygiene tests; CI rerun on PR #11 |
| M4 — Generic runtime and CLI | Not started | A generated definition loads and runs through the generic CLI |
| M5 — Hybrid judge and optimizer | Not started | Deterministic/semantic checks, classified failures, prompt diffs, three-iteration maximum and regression guard |
| M6 — Streamlit workbench | Not started | AppTest and Playwright E2E tests |
| M7 — Demonstrations | Not started | Two required complete demo artifacts plus a separate third-domain generalisation run |
| M8 — Hosting | Not started | Live health, demo, fresh-upload and boundary smoke tests |

## M0 verification

- [x] Public repository and MIT license inspected.
- [x] Python 3.12 dependency installation passed on GitHub Actions.
- [x] Ruff formatting and lint checks passed.
- [x] 10 M0 unit/hygiene tests passed.
- [x] M0 PR #2 merged to main (merge commit `eb4de51`).

## M1 verification

- [x] M1 implementation branch created from the M0 main commit.
- [x] Multi-format PDF/CSV/TXT/Markdown ingestion and empty/scanned-PDF handling.
- [x] SQLite schema for runs, documents, evaluation results, diffs and chats.
- [x] Hybrid Qdrant + FastEmbed CPU vectors and BM25 RRF retrieval.
- [x] Four isolated tools: CSV lookup, safe calculator, Open-Meteo weather and current date.
- [x] 31 parser, database, tool and retrieval tests passed in GitHub Actions run 46293223895.
- [x] M1 PR #3 merged to main.

## M2 verification

- [x] Deterministic corpus profiler built on the M1 ingestion output.
- [x] Profiles file formats, word/page/row/chunk counts, headings, CSV schemas, numeric density and TF-IDF terms.
- [x] Recommends row-level processing for numeric CSVs, compact hybrid chunks for policy-like corpora, and overlapping chunks for narrative corpora.
- [x] Intake accepts a brief and compact profile, asks no more than five targeted questions, and emits a validated requirements object.
- [x] Optional LLM question generation validates the response schema and falls back to deterministic questions on malformed output.
- [x] Groundability matrix maps requested topics to extracted document evidence or explicitly requested registered tools.
- [x] Unsupported requirements are flagged and appended to the refusal boundary.
- [x] Six M2 tests pass; full Python 3.12 suite reports 37 passed in GitHub Actions run 46298036323.
- [x] Ruff format and lint checks passed in the same CI run.
- [x] M2 merged to main through PR #5, with CI follow-up corrections tracked in PR #6 and PR #7.

## M3 implementation and validation

- [x] Test-first evaluation generation implemented before agent-spec compilation.
- [x] Standard 24-case mix: 10 single-document, 4 multi-document, 6 near-miss refusal, and 4 tool-triggering cases when the scoped tools are usable.
- [x] CSV-only corpora supported with record-aware cross-row questions; expected field values are not exposed in the question text.
- [x] Evaluation sets can be written as versioned `eval_set.json` artifacts.
- [x] Declarative `agent_v0` spec contains six prompt blocks, profiler-derived retrieval configuration, output contract and justified tool bindings.
- [x] HR tool-binding test confirms weather and CSV lookup are not attached when not requested/groundable.
- [x] Source hardening branch passed Ruff format, Ruff lint and the full suite: 45 passed in GitHub Actions run 46301732870.
- [ ] Repeat the same validation on a clean branch based on current `main` before merge.

## Known implementation boundaries

- Ingestion does not perform OCR. Scanned/image-only PDFs are explicitly flagged so ForgeAI does not invent their contents.
- The profiler is deterministic and uses lexical TF-IDF terms; lexical overlap is a first-pass evidence signal, not proof of semantic entailment.
- The M3 LLM-assisted question writer only proposes question wording; Python retains expected facts and evidence IDs, validates response shape, and falls back deterministically.
- The Open-Meteo tool calls the public keyless current-conditions endpoint and reports the source/attribution. Network behavior is tested with an injected HTTP client.
- CSV tool paths can be confined to the uploaded document root by the runtime.
- FastEmbed uses the CPU ONNX model `BAAI/bge-small-en-v1.5`; no PyTorch dependency is included.

## Milestone closeout protocol

1. Run relevant unit and integration tests locally.
2. Push changes to the milestone branch.
3. Inspect the corresponding GitHub Actions result.
4. Fix every reproducible failure and rerun.
5. Verify artifacts and acceptance evidence.
6. Merge only after the milestone exit criteria are met.
