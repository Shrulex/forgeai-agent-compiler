# ForgeAI Build Status

This file is the source of truth for milestone completion. Status changes only after evidence is verified.

## Milestone tracker

| Milestone | Status | Required exit evidence |
|---|---|---|
| M0 — Repository, CI and LLM gateway | Complete (merged) | Merged to main; Python 3.12 clean install, Ruff format/lint, and 10 pytest checks passed |
| M1 — Ingestion, database, hybrid retrieval and tools | Complete (merged) | Python 3.12 CI green; 31 parser, DB, tool and FastEmbed/Qdrant retrieval tests passed |
| M2 — Profiler, intake and groundability | Not started | Corpus-aware intake (maximum five questions), coverage matrix and unsupported-capability tests |
| M3 — Evaluation generator and agent compiler | Not started | At least 20 document-grounded cases generated before agent definition; schema/tool-hygiene tests |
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
- [x] SQLite schema for runs, test results, iteration diffs, chats and document counts.
- [x] Hybrid Qdrant + FastEmbed CPU vectors and BM25 RRF retrieval.
- [x] Four isolated tools: CSV lookup, safe calculator, Open-Meteo weather and current date.
- [x] 31 parser, database, tool and retrieval tests passed in GitHub Actions run 46293223895.
- [x] M1 PR #3 merged to main.

## Known implementation boundaries

- Ingestion does not perform OCR. Scanned/image-only PDFs are explicitly flagged so ForgeAI does not invent their contents.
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
