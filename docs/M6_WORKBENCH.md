# M6 Streamlit Workbench

Run the complete guided workbench with:

```bash
streamlit run app.py
```

The workbench exposes the full compiler lifecycle:

1. Upload and profile a corpus.
2. Conduct a corpus-aware requirements interview (maximum five generated clarification questions), choose the requested tools, and add explicit answer/refusal topics. A descriptive-only table answer removes calculator access; a negative cross-document answer removes multi-document synthesis from the compiled scope.
3. Run requirement-to-evidence groundability checks.
4. Generate and download the locked 24-case evaluation set before agent compilation.
5. Compile and download a declarative agent specification.
6. Query the compiled agent through the generic runtime.
7. Run the same evaluation suite against the baseline and up to three optimizer candidates; download `iteration_logs.json`, `agent_best.json`, and `final_report.md`.

Uploads are written to a temporary per-project directory. Duplicate filenames receive a unique suffix, and client-supplied path components are discarded. Resetting or profiling a new corpus clears derived state and removes only the previous ForgeAI temporary directory, so old documents and derived artifacts are not retained or reused.

LLM-backed compilation, runtime, judging and optimization require a configured provider. Enable the provider checkbox only after configuring `.env` or host-managed secrets. Dense retrieval is optional and downloads its embedding model on first use. Do not upload sensitive documents to a provider unless you have permission and reviewed your provider configuration.

## Acceptance checks

```bash
pytest -q tests/unit/test_app_workbench_acceptance.py
pytest -q tests/e2e/test_streamlit_workbench.py
```

The unit smoke test uses Streamlit AppTest. The browser test starts the app, checks the health endpoint, and verifies the initial upload/brief controls using headless Chromium. These tests do not call an external model provider.
