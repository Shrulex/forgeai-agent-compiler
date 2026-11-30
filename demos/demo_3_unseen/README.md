# Demo 3 — Unseen-domain generalization

**Domain:** fictional municipal parking permits and curbside operations.

The two source documents are synthetic and are intentionally unrelated to the policy and inventory examples. They must be treated as test fixtures, not real law or municipal advice.

Run a deterministic unattended compiler pass without provider credentials:

    python cli.py compile --brief "Build a municipal parking assistant that answers questions about permits, fees, loading limits and appeal procedures." --docs demos/demo_3_unseen/docs --output demos/demo_3_unseen/artifacts --db data/demo_3_unseen.sqlite3 --auto-answer --compile-only --no-dense

This verifies ingestion, zero-LLM profiling, unattended intake, groundability, a locked 24-case evaluation suite and declarative agent compilation. Compile-only mode deliberately does not claim a judge score. A full provider-backed judge/optimizer run requires a configured local Ollama or hosted inference key.
