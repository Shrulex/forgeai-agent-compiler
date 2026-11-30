# ForgeAI — Autonomous Agent Compiler

ForgeAI is a domain-agnostic agent compiler for the OceanAI Jr. GenAI Engineer assignment. It takes a short user brief and an arbitrary folder of documents, profiles the corpus, interviews the requester, checks whether requested capabilities are supportable, generates tests, compiles a declarative RAG/tool agent, evaluates it, and reports what passed and what remains unresolved.

The product is the **factory that builds and tests agents**, not a domain-specific chatbot.

## Project status

The core compiler milestones M0–M5 are implemented and merged. The Streamlit workbench exposes compilation, runtime, hybrid evaluation, bounded optimization and report downloads; automated acceptance tests cover the two synthetic demo corpora. See **docs/BUILD_STATUS.md** for the exact verification boundary. A public host deployment and live provider-backed demo scores are not claimed until those external steps are performed.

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

The generic engine and tools remain separate from demo datasets and run evidence. Generated demo artifacts are committed; local secrets, virtual environments, and scratch databases are not.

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
| M7 | Two required demos plus third-domain generalization | Full, schema-valid artifacts committed for all runs |
| M8 | Public hosting | Hosted smoke and fresh-upload tests |

See the original OceanAI assignment for the mandatory acceptance criteria. Engineering enhancements never replace those nine requirements.
