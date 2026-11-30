# ForgeAI Acceptance Test Matrix

This matrix maps the assignment's end-to-end expectations to committed automated checks. "Local automated" means covered by the Python/Streamlit CI workflow. A hosted check is conditional on an actual deployment URL and cannot pass merely because deployment configuration exists.

| ID | Acceptance check | Executable evidence | State |
|---|---|---|---|
| A01 | Reject empty or path-traversal upload names | `test_upload_name_rejects_empty_or_special_names` | Local automated |
| A02 | Strip client path components and preserve a safe basename | `test_upload_name_discards_path_components` | Local automated |
| A03 | Allocate collision-free names without overwriting an existing upload | `test_upload_destinations_do_not_overwrite_duplicate_names` | Local automated |
| A04 | Temporary cleanup is confined to ForgeAI-owned temp folders | `test_cleanup_removes_only_direct_workbench_temp_directories` | Local automated |
| A05 | Workbench starts without provider credentials | `test_streamlit_workbench_renders_without_provider_credentials` | Local automated |
| A06 | Profile numeric tabular data and recommend the applicable tools | `test_profiler_detects_numeric_csv_and_recommends_row_tools` | Local automated |
| A07 | Profile narrative policy documents with the appropriate chunk strategy | `test_profiler_uses_short_chunks_for_policy_only_corpus` | Local automated |
| A08 | Ask no more than five corpus-aware intake questions | `test_intake_asks_at_most_five_corpus_grounded_questions` | Local automated |
| A09 | Reject blank agent briefs | `test_intake_rejects_empty_brief` and CLI negative case | Local automated |
| A10 | Respect a descriptive-only answer by disabling calculator access | `test_intake_respects_descriptive_only_table_scope` | Local automated |
| A11 | Respect a single-document answer by disabling cross-document synthesis | `test_intake_can_disable_cross_document_synthesis` | Local automated |
| A12 | Produce a requirements record and evidence-coverage matrix | `test_cli_compile_only_writes_versioned_audit_artifacts` | Local automated |
| A13 | Flag unsupported claims and add refusal boundaries | `test_groundability_flags_external_metric_and_updates_refusal_scope` | Local automated |
| A14 | Do not enable tools that the user did not request | `test_groundability_does_not_enable_unrequested_tools` | Local automated |
| A15 | Lock a 24-case suite before compiling the agent | `test_eval_generator_emits_24_stratified_cases_before_agent` | Local automated |
| A16 | Use the complete 10/4/6/4 stratification when multi-document evidence and tools exist | `test_demo_corpus_generates_evalset_before_compilation` for Demo 2 and CLI artifact test | Local automated |
| A17 | Fail closed when the corpus has insufficient factual evidence | `test_eval_generator_fails_closed_when_corpus_has_no_factual_sentences` | Local automated |
| A18 | Compile a declarative agent and bind only justified tools | `test_agent_compiler_binds_only_justified_requested_tools` | Local automated |
| A19 | Reject an evaluation set smaller than the required suite | `test_compiler_rejects_eval_set_with_fewer_than_24_cases` | Local automated |
| A20 | Retrieve numeric clauses across a larger corpus | `test_fifty_chunks_use_fastembed_and_retrieve_exact_numeric_clause` | Local automated |
| A21 | Answer only with valid retrieved evidence and citations | `test_runtime_accepts_exact_retrieved_quote` | Local automated |
| A22 | Reject fabricated citations and disabled tools | `test_runtime_rejects_fabricated_citation`, `test_runtime_rejects_tool_not_enabled_for_agent` | Local automated |
| A23 | Enforce CSV tool path confinement and calculator safety | `test_runtime_confines_csv_tool_to_documents_root`, calculator/CSV tool tests | Local automated |
| A24 | De-bias fact judging with order-swapped atomic checks | `test_hybrid_judge_swaps_each_atomic_fact_order_and_requires_both_yes` | Local automated |
| A25 | Detect refusal, retrieval, citation, format and tool failures | Hybrid judge classification and tool argument tests | Local automated |
| A26 | Limit optimization to three rounds and reject regression | `test_optimizer_never_exceeds_three_candidate_rounds`, `test_optimizer_rejects_aggregate_pass_rate_regression` | Local automated |
| A27 | Persist diffs, scores, chat turns and honest final artifacts | Optimizer SQLite, DB, CLI artifact and reporter tests | Local automated |
| A28 | Run all tabs and compile a fresh multi-file corpus in a browser; optionally repeat against hosted URL | `tests/e2e/test_streamlit_workbench.py` (local CI); rerun with `FORGEAI_HOSTED_URL` configured for hosted smoke | Local automated; hosted check pending |

## Three demo acceptance contracts

- **Demo 1 — HR policies:** policy Markdown sources plus a synthetic employee-handbook PDF. CI verifies PDF extraction and the 24-case test-first compilation path.
- **Demo 2 — procurement:** inventory CSV plus synthetic supplier quote and supplier terms PDFs. CI verifies PDF/CSV extraction, justified `csv_lookup` and `calculator`, and the 10 single-document / 4 multi-document / 6 refusal / 4 tool-triggering split.
- **Demo 3 — unseen domain:** a synthetic municipal parking/curbside corpus unrelated to HR or procurement. CI verifies ingestion through declarative agent compilation on this third corpus.

All demo data is synthetic. Offline compile-only runs generate and preserve the evaluation suite and agent artifacts, but do not measure model answer quality. A full provider-backed judge/optimizer run requires a configured inference provider.

## External acceptance still requiring account access

- Deploy the app to Streamlit Community Cloud, register its public URL as repository variable `FORGEAI_HOSTED_URL`, and confirm the optional hosted Playwright test succeeds.
- Configure provider credentials in Streamlit Secrets and execute the full baseline judge/optimizer demonstration on each required domain. Retain the resulting `iteration_logs.json`, `agent_best.json`, and `final_report.md` from those runs.

The local CI workflow cannot fabricate a public URL or provider scores. These two external checks remain explicitly separate from code and local acceptance.
