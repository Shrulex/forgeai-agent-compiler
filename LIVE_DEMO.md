# ForgeAI Live Demo

The live ForgeAI application is hosted on Render.

## Launch

**[🚀 Open ForgeAI Agent Compiler](https://forgeai-agent-compiler-bj0a.onrender.com)**

Render service dashboard: [forgeai-agent-compiler-bj0a](https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g)

Windows users can download and double-click [`LIVE_DEMO.url`](LIVE_DEMO.url) to open the deployed application directly.

## Suggested demonstration

1. Open **Factory Compiler**.
2. In **Corpus source**, select **Demo 1 — HR policies**.
3. Profile the corpus, confirm the suggested requirements, and run the groundability guard.
4. Generate the locked 24-case evaluation set and compile the AgentSpec.
5. Repeat with **Demo 2 — Procurement** to show inventory CSV ingestion and the csv_lookup/calculator tools.
6. Repeat with **Demo 3 — Unseen municipal domain** to show that the compiler is reusable across domains.
7. Open **Evaluation and Diff Audit** to inspect provider-backed scorecards and optimizer artifacts when available.

The demo corpora are synthetic. The compile-to-AgentSpec journey can be explored without model credentials. Live model questions and model-backed evaluation require the Groq credential to be configured in the Render service environment.

## Important operating note

This is a portfolio demonstration deployment on Render's Free plan. The first request after an idle period may take longer. Uploaded documents, temporary workspaces, and local SQLite run history are not durable storage on this setup. Do not upload confidential, employee, customer, or production documents.

For implementation details, see [README.md](README.md), [M7 demo guide](docs/M7_DEMOS.md), [M8 deployment guide](docs/M8_DEPLOYMENT.md), and the [first-person project report](docs/PROJECT_REPORT.md).
