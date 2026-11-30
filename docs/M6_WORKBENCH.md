# M6 Streamlit Workbench

Run the guided UI with:

```bash
streamlit run app.py
```

The workbench wraps the existing pipeline: corpus profiling, deterministic requirements intake, groundability, evaluation generation, agent compilation and query runtime. Uploads are written to a temporary per-project folder. LLM features use the provider settings configured for ForgeAI; without credentials, the deterministic intake/profile/guard and compiler fallbacks remain available. Dense retrieval can be enabled from the UI and downloads the embedding model on first use. Do not upload sensitive documents to a provider unless you have permission and reviewed your provider configuration.
