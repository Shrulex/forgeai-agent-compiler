# ForgeAI — Autonomous Agent Compiler

ForgeAI is a domain-agnostic agent compiler for the OceanAI Jr. GenAI Engineer assignment. It takes a short user brief and an arbitrary folder of documents, profiles the corpus, interviews the requester, checks whether requested capabilities are supportable, generates tests, compiles a declarative RAG/tool agent, evaluates it, and reports what passed and what remains unresolved.

The product is the **factory that builds and tests agents**, not a domain-specific chatbot.

## Project status

The compiler has a deterministic nine-stage orchestration path, a four-tab Streamlit workbench, a generic CLI, hybrid evaluation/optimization, SQLite run persistence and three synthetic demo domains. CI builds compile-only artifacts; a manual workflow runs provider-backed judge/optimizer demonstrations when real credentials are configured. See `docs/BUILD_STATUS.md` for verification boundaries.

## Architecture

The compiler is orchestrated by deterministic Python state transitions. Language models assist with language-understanding and synthesis, but they do not own the workflow or decide whether unsupported capabilities are safe to claim.

1. Corpus Profiler — inspect file formats, document structure, table/CSV schemas, and lexical signals before prompting a model.
2. Intake Interviewer — ask at most five corpus-aware clarification questions and write structured requirements.
3. Groundability Guard — map requested capabilities to document evidence or registered tool schemas; unsupported requests become explicit refusal boundaries.
4. Evaluation Generator — synthesize at least 20 test cases from the documents before agent generation. The engineering target is 24 stratified cases.
5. Agent Generator — compile a versioned definition with modular prompt blocks, retrieval settings, justified tools, and a strict output contract.
6. Generic Runtime — execute any valid agent definition using hybrid retrieval and only its declared tools.
7. Hybrid Judge — deterministic contract, refusal, citation, and tool checks plus atomic-fact semantic evaluation.
8. Critic–Optimizer — classify failures, patch only the relevant prompt/config section, and reject regressions. Maximum three optimization iterations.
9. Reporter — preserve the best agent, scorecards, diffs, usage telemetry, and an honest final report.

## Repository layout

    .github/workflows/ci.yml
    docs/
    prompts/
    src/
    tests/
    tool_registry/
    demos/
    .env.example
    .python-version
    pyproject.toml
    requirements.txt
    requirements-dev.txt

The generic engine and tools remain separate from demo datasets. Demo source corpora are committed; generated artifacts are produced under the selected run directory and must be committed or retained separately when a provider-backed run is completed. Local secrets, virtual environments and scratch databases are not committed.

## Requirements

- Python 3.12
- Git
- An inference provider:
  - Ollama for local, unattended development and evaluation.
  - Groq for hosted OpenAI-compatible inference.
  - OpenRouter as an explicitly configured fallback where appropriate.

Provider availability, model identifiers, and free-tier quotas can change. Verify the provider's current account limits before long evaluation runs.

## Local setup

### 1. Clone and create a virtual environment

    git clone https://github.com/Shrulex/forgeai-agent-compiler.git
    cd forgeai-agent-compiler
    python3.12 -m venv .venv

Activate on Windows PowerShell:

    .\.venv\Scripts\Activate.ps1

Activate on macOS or Linux:

    source .venv/bin/activate

### 2. Install dependencies

    python -m pip install --upgrade pip
    pip install -r requirements.txt -r requirements-dev.txt

### 3. Configure the provider

Copy .env.example to .env and set only the provider values you intend to use. The gateway loads this file with python-dotenv. Never commit .env, API keys, or Streamlit secrets.

For local Ollama, run:

    ollama pull qwen3:8b

The gateway uses Ollama's OpenAI-compatible endpoint at http://localhost:11434/v1 by default.

For hosted inference, set PROVIDER=groq and populate GROQ_API_KEY. An optional LLM_FALLBACK_PROVIDER=openrouter uses OPENROUTER_API_KEY when configured. Provider quotas are organization/account-specific; the gateway paces Groq requests conservatively and honors Retry-After on rate-limit responses.

### 4. Run the checks

    pytest -q
    ruff check .
    ruff format --check .


## Run a full compiler project

Compile a demo without network or model credentials (this generates the locked tests and AgentSpec but explicitly skips quality scoring):

    python cli.py compile --brief "Build a municipal parking assistant that answers questions about permits, fees, loading limits and appeal procedures." --docs demos/demo_3_unseen/docs --output runs/demo_3_unseen --db data/forgeai.db --auto-answer --compile-only --no-dense

Run the full lifecycle with a configured inference provider. This evaluates the baseline, performs at most three critic-optimizer rounds, and writes the iteration log, best agent and final report:

    python cli.py compile --brief "Build a municipal parking assistant that answers questions about permits, fees, loading limits and appeal procedures." --docs demos/demo_3_unseen/docs --output runs/demo_3_unseen --db data/forgeai.db --auto-answer --max-iterations 3 --no-dense

Chat with any compiled agent:

    python cli.py chat --agent runs/demo_3_unseen/agent_best.json --docs demos/demo_3_unseen/docs --db data/forgeai.db

Launch the four-tab workbench:

    streamlit run app.py

The compile-only path is suitable for offline CI and must not be presented as a model-quality evaluation. A full run needs a working Ollama service or configured Groq/OpenRouter credentials.

## Current M0 gateway API

    from src.llm_client import LLMClient, LLMConfig

    config = LLMConfig.from_env()
    with LLMClient(config) as llm:
        result = llm.generate(
            messages=[
                {"role": "system", "content": "Answer only from supplied evidence."},
                {"role": "user", "content": "Summarize the provided policy."},
            ]
        )
        print(result.content)
        print(result.provider, result.model, result.total_tokens)

The client supports Ollama, Groq, and OpenRouter through their OpenAI-compatible chat-completions interface. It includes retry handling, optional provider fallback, token-aware Groq pacing, and aggregate usage counters. It does not silently fall back on authentication or malformed-request errors.

## Milestones

| Milestone | Scope | Exit evidence |
|---|---|---|
| M0 | Repository, CI, provider gateway | CI green; retry/fallback/secret-hygiene tests |
| M1 | Ingestion, SQLite, hybrid retrieval, tools | Parser, DB, vector and retrieval tests |
| M2 | Profiler, intake, groundability | Corpus-aware intake and evidence-coverage tests |
| M3 | Evaluation synthesis and agent compiler | Valid generated evaluation set and agent spec |
| M4 | Generic runtime and CLI | Any valid agent definition can be loaded and run |
| M5 | Hybrid judge, optimizer and reporter | Failure classification, prompt diffs and regression tests |
| M6 | Streamlit workbench | AppTest and browser E2E tests |
| M7 | HR and procurement demos plus third-domain generalization | Three required source corpora plus logistics regression fixture; CI prepares auditable compile-only artifact bundles; provider-backed scores remain external |
| M8 | Public hosting | Streamlit Community Cloud/Render configuration and optional hosted smoke test; public URL requires external deployment |

See the original OceanAI assignment for the mandatory acceptance criteria. Engineering enhancements never replace those nine requirements.


## Deployment and demonstrations

- [M7 demonstration guide](docs/M7_DEMOS.md)
- [M8 deployment and live demonstration runbook](docs/M8_DEPLOYMENT.md)
- [Current milestone and verification status](docs/BUILD_STATUS.md)
