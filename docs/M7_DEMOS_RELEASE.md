# M7 Demonstrations

ForgeAI keeps synthetic demo corpora separate from the generic compiler. The workbench offers one-click loading for the three required domains, while the evaluation runner loads preparation artifacts and scores each 24-case suite through the generic runtime, hybrid judge, and bounded optimizer.

## Required domains

### 1. HR Policy Agent

Source corpus: examples/demo_policy/ — synthetic leave, expense, and security policies, including an employee-handbook PDF.

The locked 24-case suite contains 12 single-document factual cases, 6 multi-document synthesis cases, and 6 near-miss refusal cases.

Run ID: policy.

### 2. Procurement Agent

Source corpus: examples/demo_inventory/ — inventory CSV, synthetic supplier quote PDF, and supplier terms PDF.

The locked suite contains 10 factual cases, 4 multi-document cases, 6 refusal cases, and 4 tool-triggering cases. The agent must justify and use csv_lookup and calculator only where appropriate.

Run ID: inventory.

### 3. Unseen Municipal Agent

Source corpus: demos/demo_3_unseen/docs/ — synthetic documents for the fictional Harborlight City parking/curbside program. These are not real municipal ordinances and are not legal advice.

The locked suite contains 12 factual cases, 6 multi-document synthesis cases, and 6 near-miss refusal cases.

Run ID: unseen_municipal.

## Additional regression fixture

The synthetic logistics corpus in examples/demo_logistics/ remains available as a non-required regression fixture. Its run ID is logistics.

## Workbench demonstration

Open the [live ForgeAI workbench](../LIVE_DEMO.md), go to **Factory Compiler**, and select **Corpus source**:

- Demo 1 — HR policies
- Demo 2 — Procurement
- Demo 3 — Unseen municipal domain

Selecting a built-in sample copies its files into an isolated temporary project and pre-fills a suggested brief. Manual multi-file upload remains supported.

For each demo, present: corpus profile → confirm requirements → groundability → 24-case evaluation set → compiled AgentSpec. With the provider configured, continue with runtime questions and hybrid evaluation/optimization.

## Prepare deterministic compile-only artifacts

    python -m scripts.prepare_demos --output artifacts/demo_preparation

Each bundle includes a portable corpus profile, requirements, intake questions, groundability report, locked 24-case evaluation JSON, agent_v0.json, and a manifest. Preparation does not execute or score answers; manifests explicitly mark runtime evaluation as not_run.

CI uploads the deterministic bundles and commits them under artifacts/demo_preparation/.

## Run real provider-backed evaluations

For Groq, configure:

    PROVIDER=groq
    GROQ_API_KEY=your-key
    GROQ_MODEL=openai/gpt-oss-20b
    GROQ_BASE_URL=https://api.groq.com/openai/v1

For OpenRouter, use PROVIDER=openrouter and OPENROUTER_API_KEY. Then run:

    python -m scripts.run_demo --demo policy --max-iterations 3 --no-dense
    python -m scripts.run_demo --demo inventory --max-iterations 3 --no-dense
    python -m scripts.run_demo --demo unseen_municipal --max-iterations 3 --no-dense

Alternatively, use [GitHub Actions → ForgeAI Provider-Backed Demo Evaluations](https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml). Select all_required and up to three optimizer rounds.

The workflow runs on demand and automatically after relevant changes to runtime, demo source files, scripts, or the workflow itself reach main. It validates provider credentials, prepares the locked suites, executes the selected domains, uploads evidence, and commits generated results under artifacts/demo_runs/.

A completed run should preserve versioned agent specs, baseline/best scorecards, optimizer iteration logs, final reports, provider/model/token/latency metadata, and SQLite iteration summaries/diffs.

## Reporting rules

- A compile-only bundle proves that a corpus can be profiled and an AgentSpec can be prepared. It is not an answer-quality result.
- A provider-backed score is reported only when the run completed and its run_manifest.json and scorecards exist.
- Failed provider calls are retained as failures and must not be converted into pass scores.
- The municipal corpus must always be described as fictional.
