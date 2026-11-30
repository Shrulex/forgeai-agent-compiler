# M6 Streamlit Workbench

Run the four-tab product with:

    streamlit run app.py

## Four-tab workflow

1. **Factory Compiler:** upload one or more PDF, CSV, TXT or Markdown files; profile the corpus; answer up to five corpus-specific intake questions; choose tools; inspect requirement evidence; generate the 24-case evaluation suite before compiling; compile and download an AgentSpec; query it; and run the hybrid judge plus up to three optimizer rounds.
2. **Evaluation & Diff Audit:** inspect the best pass rate, deterministic pass rate, iteration records, Pareto frontier, and download iteration_logs.json, agent_best.json, and final_report.md.
3. **Generic Chat Runner:** load the active compiled specification and corpus through the same generic runtime; inspect citations, tool results and retrieved chunk IDs for each answer.
4. **System Diagnostics:** inspect the selected provider/model, whether a provider credential is present (never its value), the strict tool registry, active project state and recent SQLite runs.

The UI persists corpus metadata, optimizer case results, iteration diffs and chat turns to SQLite. Set FORGEAI_DB_PATH to choose a database file. On ephemeral hosts such as Streamlit Community Cloud, the local SQLite file may be reset when the app restarts; download reports you need to retain.

## Safety and resource boundaries

Uploads are stored in a temporary per-project directory. Client path components are removed, duplicate filenames receive collision-free suffixes, and reset/new-project actions remove only the app's own temporary directory. Derived requirements, evaluation sets, agent specs and reports are invalidated when their source corpus changes.

LLM-backed prompt synthesis, runtime, judging and optimization require provider configuration. The gateway reads environment variables, local .env settings, and Streamlit Community Cloud secrets. Credential values are never shown in Diagnostics. Dense retrieval is optional; FastEmbed is cached as a Streamlit resource to avoid reloading the ONNX embedding model on each rerun. BM25-only mode is useful for small-memory hosting.

## Acceptance checks

    pytest -q tests/unit/test_app_workbench_acceptance.py
    pytest -q tests/e2e/test_streamlit_workbench.py

AppTest checks the initial unauthenticated page and upload safety. Playwright runs a real headless Chromium session, checks all four tabs, uploads multiple documents, profiles, confirms intake, runs groundability, generates 24 cases, compiles an agent and checks a 390-pixel viewport for horizontal overflow. These tests do not call an external model provider.
