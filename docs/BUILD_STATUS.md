# ForgeAI Build Status

This file is the source of truth for milestone completion. Status changes only after evidence is verified.

## Milestone tracker

| Milestone | Status | Required exit evidence |
|---|---|---|
| M0 — Repository, CI and LLM gateway | Ready for review | Python 3.12 clean install, Ruff format/lint, and all 10 pytest checks pass on commit `dc283129` |
| M1 — Ingestion, SQLite and RAG | Not started | Parser, DB, vector and retrieval tests |
| M2 — Profiler, intake and groundability | Not started | Corpus-aware intake (maximum five questions), coverage matrix and unsupported-capability tests |
| M3 — Evaluation generator and agent compiler | Not started | At least 20 document-grounded cases generated before agent definition; schema/tool-hygiene tests |
| M4 — Generic runtime and CLI | Not started | A generated definition loads and runs through the generic CLI |
| M5 — Hybrid judge and optimizer | Not started | Deterministic/semantic checks, classified failures, prompt diffs, three-iteration maximum and regression guard |
| M6 — Streamlit workbench | Not started | AppTest and Playwright E2E tests |
| M7 — Demonstrations | Not started | Two required complete demo artifacts plus a separate third-domain generalisation run |
| M8 — Hosting | Not started | Live health, demo, fresh-upload and boundary smoke tests |

## M0 scope

- [x] Repository created with public visibility and MIT license.
- [x] Existing default branch and files inspected before edits.
- [x] Work isolated on m0-foundation; main remains unchanged.
- [x] Python 3.12 selected.
- [x] Secret-safe environment template and ignore rules.
- [x] CI workflow added for formatting, lint and pytest.
- [x] Provider-neutral HTTP gateway added for Ollama, Groq and OpenRouter.
- [x] Unit tests written for rate-limit retry, fallback, non-retryable auth failure, usage accounting and pacing.
- [x] CI workflow observed passing on GitHub (run 46291528767).
- [x] Dependency installation verified on a clean Python 3.12 runner.
- [ ] M0 changes reviewed and merged to main.

## Known M0 implementation notes

- Provider calls use the OpenAI-compatible chat-completions interface over HTTPX.
- Groq pacing uses a conservative 8,000-token/minute bucket plus a 7.5-second minimum spacing by default. Actual organization limits may be lower; adjust environment settings to the account's current limits.
- OpenRouter fallback is optional. Free-tier request ceilings can be too low for a full evaluation loop; do not treat it as unlimited.
- The M0 gateway expects text-only assistant responses. Tool execution and structured response contracts belong to later milestones.
- Dependency ranges are bounded in the initial manifest. Exact lockfile generation and clean-install verification remain M0 exit criteria.

## Milestone closeout protocol

1. Run relevant unit and integration tests locally.
2. Push changes to the milestone branch.
3. Inspect the corresponding GitHub Actions result.
4. Fix every reproducible failure and rerun.
5. Verify artifacts and acceptance evidence.
6. Merge only after the milestone exit criteria are met.
