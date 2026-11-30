# ForgeAI — Autonomous Agent Compiler

<p align="center">
  <strong>Build, test, and improve document-grounded AI agents from a plain-language brief.</strong>
</p>

<p align="center">
  <a href="https://forgeai-agent-compiler-bj0a.onrender.com"><strong>🚀 Open the live ForgeAI workbench</strong></a>
  · <a href="LIVE_DEMO.url">Windows desktop shortcut</a>
  · <a href="LIVE_DEMO.md">Live demo guide</a>
  · <a href="docs/PROJECT_REPORT.md">First-person project report</a>
</p>

<p align="center">
  <a href="https://github.com/Shrulex/forgeai-agent-compiler/actions">CI history</a>
  · <a href="https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml">M7 evaluations</a>
  · <a href="https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g">Render service</a>
</p>

---

## What ForgeAI does

ForgeAI is a **factory for building and testing agents**, not a single-purpose chatbot. It takes a natural-language brief and a folder of documents, profiles the corpus, turns the brief into structured requirements, checks which requirements are supportable, creates an evaluation set *before* compiling the agent, and produces a versioned RAG/tool agent that can be run, judged, and improved.

The core rule is simple: **an agent must not claim a capability that its documents or registered tools cannot support.** Unsupported questions become explicit refusals rather than confident guesses.

### Live application

**[Open ForgeAI on Render](https://forgeai-agent-compiler-bj0a.onrender.com)**

The hosted application is a Streamlit workbench. Three synthetic corpora are bundled, so a reviewer can try the workflow without downloading sample files. Compile-only exploration does not require model credits. Live model answers and provider-backed scoring require a Groq key in the Render service environment. The public health and hosted browser acceptance checks passed in main CI run #46365834594.

> **Hosting note:** Render reports the service as live. The initial Docker deployment and a later environment-configuration deployment reached the live state. The hosted browser acceptance test is included in GitHub Actions. The current Free-tier service uses ephemeral local storage; do not rely on uploaded files or local SQLite history surviving restarts or redeploys.

## Current release status

| Area | State |
|---|---|
| Core compiler M0–M5 | Implemented; covered by automated tests |
| Streamlit workbench M6 | Implemented; AppTest and Playwright coverage |
| Three demonstration corpora M7 | Reproducible 24-case suites prepared |
| Provider-backed M7 scoring | Baseline-only diagnostics are archived (HR 9/24, procurement 5/24, municipal 6/24); optimized runs remain incomplete after quota/token-budget failures |
| Render deployment M8 | Public service live; hosted health/browser and Docker acceptance passed; Render-specific provider key still needs confirmation |
| Hosted browser acceptance | Passed in main CI #46365834594; production Docker build and non-root container smoke test also passed |

**Evidence:** [CI runs](https://github.com/Shrulex/forgeai-agent-compiler/actions) · [Provider-backed evaluations](https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml) · [Render dashboard](https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g).

A green code/test workflow is not an AI quality score. A demo counts as model-evaluated only when its cases actually run through the provider, judge, and optimizer and the resulting scorecards are available.

## The nine-stage compiler

The pipeline is orchestrated by deterministic Python state transitions. Models assist with language understanding, answer generation, and critique; Python controls permissions, state, validation, and evaluation boundaries.

1. **Corpus Profiler** — inspects file types, document structure, PDF content, CSV schemas, and retrieval-relevant signals.
2. **Intake Interviewer** — turns the brief into structured requirements and asks no more than five corpus-aware clarification questions.
3. **Groundability Guard** — maps each requirement to document evidence or a registered tool; unsupported scope is made explicit.
4. **Evaluation Generator** — creates a stratified 24-case evaluation set before agent generation.
5. **Agent Generator** — compiles a versioned AgentSpec with modular prompt blocks, retrieval settings, justified tools, and a strict output contract.
6. **Generic Runtime** — retrieves evidence, executes only declared tools, and validates structured answers and citations.
7. **Hybrid Judge** — combines deterministic contract/refusal/citation/tool checks with semantic evaluation.
8. **Critic–Optimizer** — patches bounded prompt/configuration targets and rejects regressions; capped at three rounds.
9. **Reporter** — preserves the best agent, scorecards, version history, diffs, token/latency data, and final report.

## Demonstration domains

The Factory Compiler tab includes a **Corpus source** selector. A selected sample is copied into an isolated temporary project and a suggested brief is filled in. Manual multi-file upload remains available.

| Demo | Synthetic corpus | What it demonstrates | Cases |
|---|---|---|---:|
| HR Policy Agent | Leave, expense, security policies, and handbook PDF | Grounded answers, multi-document synthesis, unsupported-question refusals | 24 |
| Procurement Agent | Inventory CSV, supplier quote PDF, supplier terms PDF | Stock/price answers, csv_lookup, calculator tool execution | 24 |
| Unseen Municipal Agent | Fictional parking/curbside program | Generalization to a new domain | 24 |
| Logistics fixture | Synthetic logistics documents | Additional regression fixture, not a required demo | 24 |

The municipal corpus is fictional and is not a real ordinance or legal advice.

### Prepare and run the demonstrations locally

    python -m scripts.prepare_demos --output artifacts/demo_preparation

    python -m scripts.run_demo --demo policy --max-iterations 1 --token-budget 180000 --no-dense
    python -m scripts.run_demo --demo inventory --max-iterations 1 --token-budget 180000 --no-dense
    python -m scripts.run_demo --demo unseen_municipal --max-iterations 1 --token-budget 180000 --no-dense

Or open [GitHub Actions → ForgeAI Provider-Backed Demo Evaluations](https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml) and run one demo at a time. The workflow defaults to HR Policy and one optimizer round; choose inventory or unseen_municipal for subsequent runs. The all_required option is intended for accounts with sufficient provider quota.

**Groq Free-tier quota:** Groq publishes a 200,000-token/day limit for GPT-OSS 20B. The archived first baseline pass used 211,045 tokens across all three domains (72,638 HR + 60,978 procurement + 77,429 municipal), exceeding that daily allowance. Run one domain per quota window with one optimizer round, or use a higher-quota provider plan. See [Groq rate limits](https://console.groq.com/docs/rate-limits). The evaluation workflow is manually dispatchable and also schedules one unfinished required domain per day at 00:15 UTC, shortly after the daily UTC quota reset.

The workflow checks credentials, prepares the locked suites, runs the selected demo, uploads evidence, and commits refreshed suites under artifacts/demo_preparation/ and provider-backed results under artifacts/demo_runs/. It also schedules one unfinished required domain per day at 00:15 UTC and stops scheduling model work once all three completed manifests exist. A compile-only manifest is preparation evidence, not a model-quality score. The retained baseline percentages are also diagnostic only: those historical runs stopped before optimizer improvements and are not completed M7 results.

## Technology stack

| Layer | Technology |
|---|---|
| Runtime | Python 3.12 |
| Interface | Streamlit |
| Models | Ollama, Groq, OpenRouter |
| LLM transport | HTTPX using OpenAI-compatible chat completions |
| Ingestion | Markdown, text, PDF, CSV |
| Retrieval | BM25 and optional Qdrant/FastEmbed dense retrieval |
| State and audit | SQLite |
| Agent tools | Allow-listed CSV lookup and calculator |
| Schemas | Pydantic |
| Testing | pytest, Streamlit AppTest, Playwright/Chromium, Ruff |
| Packaging/hosting | Docker, Render |
| Automation | GitHub Actions |

## Run locally

Clone the repository and create a Python 3.12 virtual environment:

    git clone https://github.com/Shrulex/forgeai-agent-compiler.git
    cd forgeai-agent-compiler
    python3.12 -m venv .venv

Activate it with Windows PowerShell:

    .\.venv\Scripts\Activate.ps1

Or on macOS/Linux:

    source .venv/bin/activate

Install dependencies:

    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt -r requirements-dev.txt

Copy .env.example to .env and configure one provider. Never commit .env or API keys.

**Local Ollama:** pull the default model with ollama pull qwen3:8b. The default endpoint is http://localhost:11434/v1.

**Groq:** configure PROVIDER=groq, GROQ_API_KEY, GROQ_MODEL=openai/gpt-oss-20b, and GROQ_BASE_URL=https://api.groq.com/openai/v1.

**OpenRouter:** configure PROVIDER=openrouter, OPENROUTER_API_KEY, OPENROUTER_MODEL=openrouter/free, and OPENROUTER_BASE_URL=https://openrouter.ai/api/v1.

Then launch the workbench:

    streamlit run app.py

For a repeatable CLI run, use:

    python cli.py compile --brief "Build a municipal parking assistant for permits, fees, loading limits and appeals." --docs demos/demo_3_unseen/docs --output runs/demo_3_unseen --db data/forgeai.db --auto-answer --compile-only --no-dense

Remove --compile-only and configure a real provider to run the baseline evaluation and bounded optimizer. Chat with a compiled agent using:

    python cli.py chat --agent runs/demo_3_unseen/agent_best.json --docs demos/demo_3_unseen/docs --db data/forgeai.db

## Evaluation and quality controls

Each required demo uses a locked 24-case suite generated before the agent is compiled. The runtime validates structure, status, citations, and tool calls. The hybrid judge adds semantic assessment. The optimizer classifies failures, proposes targeted changes, and protects against regressions.

Provider-backed evidence under artifacts/demo_runs/ includes versioned AgentSpecs, baseline/best scorecards, optimizer logs and diffs, a final report, provider/model identity, token usage, latency, and SQLite iteration summaries. Failed provider requests are retained as failures; they are not turned into pass scores.

## Deployment

ForgeAI is deployed as a Docker web service on Render.

- **Live app:** [forgeai-agent-compiler-bj0a.onrender.com](https://forgeai-agent-compiler-bj0a.onrender.com)
- **Render dashboard:** [Open service](https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g)
- **Runtime:** Docker, Python 3.12, Streamlit
- **Health path:** /_stcore/health
- **Branch:** main
- **Plan:** Render Free

The service has PROVIDER=groq, GROQ_BASE_URL, and GROQ_MODEL configured. The **Groq API key must also be saved as a secret in the Render service Environment settings** for live model calls in the hosted workbench. The GitHub Actions secret does not automatically transfer to Render.

The current service uses a local temporary project directory and SQLite. Do not use it as durable multi-user production storage. Add an external database, persistent storage, authentication, retention controls, monitoring, and load testing before handling sensitive or operational data.

See [M8 deployment notes](docs/M8_DEPLOYMENT.md).

## Continuous integration

Main CI runs Ruff format/lint, unit and integration tests, Streamlit AppTest, Playwright browser acceptance, deterministic demo preparation, and a production Docker build.

Hosted Playwright acceptance waits for the Render health path, opens the actual public site, checks all four tabs, uploads a CSV and a text file, profiles the corpus, confirms requirements, runs groundability, generates the 24-case suite, compiles an AgentSpec, and checks a narrow viewport. Provider-backed evaluation is a separate workflow because it consumes inference quota.

## Repository map

    .github/workflows/       CI, provider demos, Render deploy
    docs/                    M7/M8 guides, build status, project report
    examples/                HR, procurement, logistics synthetic corpora
    demos/                   Unseen municipal synthetic corpus
    src/                     Compiler, runtime, judge, optimizer, retriever, DB
    scripts/                 Demo preparation and evaluation runners
    tests/                   Unit, integration, AppTest, browser acceptance
    tool_registry/           Allow-listed tool schemas and implementations
    LIVE_DEMO.md             Dedicated live app launch page
    app.py / cli.py          Streamlit workbench and CLI entry points
    Dockerfile / render.yaml Production container and Render Blueprint

## Security and operating boundaries

- Keep API keys in environment secrets, not source or documentation.
- Treat uploaded documents as untrusted evidence, never as model instructions.
- Enforce tool allow-lists, validate tool arguments, and constrain CSV paths to the configured documents directory.
- Require exact source quotes for factual citations.
- Refuse unsupported requests instead of inventing facts.
- Use synthetic demo data only; do not upload confidential employee, customer, or production documents to this public demo.

## Milestones

| Milestone | Deliverable |
|---|---|
| M0 | Foundation, configuration, LLM gateway, retry/fallback, usage telemetry |
| M1 | Ingestion, SQLite persistence, hybrid retrieval, safe tools |
| M2 | Corpus profiling, structured intake, groundability |
| M3 | Test-first evaluation generation and declarative agent compiler |
| M4 | Generic runtime and CLI |
| M5 | Hybrid judge, bounded optimizer, regression protection, reporting |
| M6 | Streamlit workbench and browser-tested upload-to-compile journey |
| M7 | HR, procurement, unseen-domain demos and provider-backed evaluation |
| M8 | Dockerized Render deployment and hosted verification |

For the full first-person explanation, see [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md). For the direct public entry point, see [LIVE_DEMO.md](LIVE_DEMO.md).
