# ForgeAI Build Status

This tracker distinguishes implementation, automated verification, and external acceptance. A code commit or deployment blueprint is not equivalent to a passing test run, a public deployment, or provider-backed model-quality evidence.

## Milestone tracker

| Milestone | Implementation | Verified evidence / remaining gate |
|---|---|---|
| M0 — Repository, CI and LLM gateway | Implemented | Previous main CI run passed provider-gateway unit tests; Streamlit Community Cloud secrets support is added on the current acceptance branch and awaits CI |
| M1 — Ingestion, SQLite, retrieval and tools | Implemented | Unit, DB and retrieval tests exist, including CSV/path confinement, calculator safety and FastEmbed numeric retrieval |
| M2 — Profiler, intake and groundability | Implemented | Five-question ceiling, evidence coverage and scope-boundary tests; new negative intake-scope tests await full CI |
| M3 — Evaluation generator and agent compiler | Implemented | Locked 24-case test set generated before synthesis, evidence-grounded facts, schema/compiler tests; new exact 10/4/6/4 procurement distribution awaits CI |
| M4 — Generic runtime and CLI | Implemented | Runtime and tool allowlist tests exist; new unattended nine-stage compile pipeline, `compile` and `chat` CLI integration tests await full CI |
| M5 — Hybrid judge, critic-optimizer and reporter | Implemented; previously CI-verified | PR #23 merged; run [46337810106](https://github.com/Shrulex/forgeai-agent-compiler/actions/runs/46337810106) passed Ruff and **69 tests** on its merge commit |
| M6 — Streamlit workbench | Implemented; acceptance expanded | Four tabs (Factory, Audit, Generic Chat, Diagnostics), SQLite project/chat persistence, safe upload lifecycle, AppTest and Playwright corpus-to-compile flow; current expanded browser/CI tests await green run |
| M7 — Three cross-domain demonstrations | Source corpora committed; artifact automation added | HR policy sources + PDF, procurement CSV + two supplier PDFs, unseen synthetic municipal corpus; CI prepares compile-only artifact bundles for all three and uploads them for 30 days; current workflow must pass before verification is complete |
| M8 — Hosting | Deployment configuration implemented | Streamlit Community Cloud secrets support, Render/Docker alternative, optional hosted browser test via `FORGEAI_HOSTED_URL`; no live URL or external deployment verified yet |

## Current acceptance branch

The current closeout work is on `acceptance-closeout`. The latest run is [46340834229](https://github.com/Shrulex/forgeai-agent-compiler/actions/runs/46340834229); its result must be checked before merging. Previous closeout CI runs stopped on Ruff errors before executing the expanded suite, and are not evidence of full acceptance.

The repository now contains `docs/ACCEPTANCE_TEST_MATRIX.md`, which maps 28 acceptance checks to named test functions and explicitly marks the hosted smoke check as external/conditional. The closeout PR must not be merged until Ruff, all unit/integration/DB/AppTest/Playwright tests, all three compile-only demo preparations, and the production Docker build pass on the same commit.

## Demo data and expected case mix

| Demo | Source files | Target evaluation categories |
|---|---|---|
| HR policies | Three Markdown policy files + synthetic employee handbook PDF | 12 single-document, 6 multi-document, 6 refusal |
| Procurement | Inventory CSV + synthetic supplier quote PDF + supplier terms PDF | 10 single-document, 4 multi-document, 6 refusal, 4 tool-triggering |
| Unseen municipal domain | Two synthetic Harborlight City parking/curbside Markdown files | 12 single-document, 6 multi-document, 6 refusal |

All examples are synthetic. They are not actual HR policy, supplier offers, municipal regulations, or legal guidance.

## Current remaining external gates

- **Hosted deployment:** requires an authorized Streamlit Community Cloud (or Render) account and public app URL. Set repository variable `FORGEAI_HOSTED_URL` to enable the optional remote Playwright smoke test.
- **Provider-backed quality runs:** require real Ollama/Groq/OpenRouter credentials and a reachable provider. Each required domain needs genuine baseline/judge/optimizer outputs; compile-only artifacts intentionally record no score.
- **Artifact retention:** CI uploads compile-only demo bundles as a 30-day workflow artifact. Long-term demo evidence should be downloaded and retained with the project/release.

## Known implementation boundaries

- Ingestion does not perform OCR; scanned/image-only PDFs are flagged.
- Lexical profiling and groundability are first-pass evidence signals, not proofs of semantic entailment.
- M3 expected facts/evidence IDs are generated deterministically from extracted source sentences; an optional LLM may propose question wording.
- Runtime treats retrieved document text as untrusted and validates citations deterministically.
- The LLM judge runs after deterministic checks pass; order-swapped atomic fact judgements must agree.
- Optimizer is capped at three candidate rounds and applies regression protection; no provider-backed improvement is asserted until a live run produces evidence.
- Dense retrieval uses CPU FastEmbed/ONNX and can be disabled for small-memory hosts.
