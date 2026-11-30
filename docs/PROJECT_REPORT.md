# ForgeAI Agent Compiler — First-Person Project Report

## 1. Project overview

I built ForgeAI as a domain-agnostic agent compiler: a system that turns a natural-language brief and a document corpus into a structured, evidence-grounded AI agent. I did not want to build another fixed chatbot that only answered questions about one dataset. I wanted a reusable factory that could inspect an unfamiliar corpus, discover what the data can support, compile a suitable agent, test its behavior, and improve it without silently expanding its capabilities.

The main design principle I followed is that an agent should only claim what its evidence and registered tools can support. When the corpus does not contain the necessary information, the compiled agent should return an explicit unsupported response instead of making up an answer. I use language models to assist with understanding, synthesis, answer generation, and critique, while deterministic Python components control the pipeline, permissions, schema validation, and evaluation boundaries.

The project is implemented in Python 3.12 with a Streamlit workbench, a command-line interface, an OpenAI-compatible model gateway, hybrid retrieval, SQLite persistence, a hybrid judge, and a bounded critic-optimizer. I also prepared three synthetic demonstration domains so that the same compiler can be demonstrated beyond one narrow use case.

## 2. Problem I set out to solve

A conventional document chatbot often starts with a fixed retrieval flow: ingest files, retrieve chunks, and send them to a model. That pattern does not fully answer the engineering questions that arise when building a reliable agent:

- What capabilities did the user actually request?
- Which capabilities are supported by the supplied documents?
- Which capabilities require a deterministic tool such as a CSV lookup or calculation?
- What should happen when the corpus cannot answer a question?
- How can I test an agent before presenting it as complete?
- How can I change a weak prompt without damaging behavior that already works?
- How can I compare the original agent with improved versions?

I designed ForgeAI to make these decisions explicit and auditable. Rather than treating a model's first answer as proof that the system works, I generate a test suite before agent compilation, execute that suite, record failures, and preserve the best version selected by the regression guard.

## 3. How the system works

The application follows a nine-stage orchestration path. These stages are connected through deterministic Python code and typed data structures.

### 3.1 Corpus profiling

I begin by inspecting the user's source files. The ingestion layer supports Markdown, text, PDF, and CSV inputs. The profiler records information such as file types, document structure, PDF text, table/CSV schema, and retrieval-relevant signals.

This gives the later stages a concrete description of the data instead of asking the model to infer the corpus from an arbitrary collection of files. The resulting corpus profile is saved so that it can be inspected and reused.

### 3.2 Requirement intake

I take the initial brief and turn it into structured requirements. The intake stage can ask a limited number of corpus-aware clarification questions, with a maximum of five questions in the current implementation.

The purpose is to separate what the user actually asked for from what the system merely assumes. These structured requirements become the basis for the evidence check and the eventual agent specification.

### 3.3 Groundability checks

I check whether each requested capability is supportable. A capability may be supported by a document, by a registered tool, or by neither.

For example, a policy question may be grounded in a handbook paragraph. A stock-quantity lookup may require a CSV tool. A request for a policy detail that is absent from all supplied sources must remain unsupported.

I use this stage to establish explicit boundaries. Those boundaries are incorporated into the agent prompt and output contract, so unsupported behavior is not left to a vague instruction to be accurate.

### 3.4 Evaluation generation before compilation

Before generating the agent, I create a locked evaluation suite. The target is 24 cases per demonstration domain. The cases are stratified so that evaluation measures more than straightforward factual retrieval.

The suite includes single-document questions, multi-document synthesis, unsupported or near-miss questions, and tool-triggering cases where the domain requires tools. Procurement has a specific distribution of 10 factual cases, 4 multi-document cases, 6 refusal cases, and 4 tool-triggering cases.

Generating the suite before compiling the agent helps prevent me from writing tests only after seeing how the model behaves. The suite is versioned and reused when comparing agent candidates.

### 3.5 Agent compilation

The compiler creates a declarative, versioned AgentSpec. It contains the agent role, modular prompt sections, retrieval settings, enabled tools and their justifications, output contract, and evaluation-set version/count.

The modular prompt sections separate identity, scope boundaries, grounding rules, tool rules, refusal behavior, and output format. This makes it possible to inspect exactly what was compiled and to patch a specific section later without rewriting the whole agent.

### 3.6 Generic runtime

The runtime is not hard-coded to one of the included demonstrations. It loads an AgentSpec and executes it using the provided corpus, retriever, and LLM gateway.

The runtime retrieves evidence for each question, passes the evidence and permitted tool schemas to the model, and validates the resulting structured response. If a tool call is requested, the runtime checks that the tool is enabled and registered, validates its arguments, and enforces path boundaries for CSV access. It then supplies the tool result to the model for its final answer.

The final response uses explicit statuses such as ANSWERED or UNSUPPORTED. For an answered response, the runtime requires an answer and citations. It verifies that each citation quote appears exactly in the retrieved evidence for the referenced document. A response that violates the output contract or invents a citation is not accepted as a valid grounded answer.

### 3.7 Hybrid judging

After runtime execution, I evaluate responses with a hybrid judge. Deterministic checks inspect response structure, status, citations, refusal behavior, and tool usage. Model-assisted semantic checks assess whether an answer addresses the expected facts.

This separation is important. A fluent answer is not necessarily a correct answer, and a response that looks plausible should not receive credit if it violates the evidence or output contract.

### 3.8 Bounded critic-optimizer

The optimizer starts from a baseline evaluation and can perform at most three improvement rounds. It classifies failures, asks the critic to propose a targeted change, and applies only supported patch targets.

Each candidate is evaluated against the same locked suite. The optimizer retains the best acceptable version and rejects changes that regress important behavior. I record agent versions, scorecards, iteration logs, and diffs so that the final selection can be audited.

### 3.9 Reporting and persistence

ForgeAI uses SQLite for run and iteration records. The reporter writes structured artifacts such as agent specifications, scorecards, iteration summaries, targeted diffs, token/latency metadata, and a final Markdown report.

The output is intended to show not only the selected agent, but also why it was selected and what happened during optimization. Failed provider calls are retained as failures rather than being disguised as evaluation scores.

## 4. Demonstration domains

I prepared three synthetic corpora to demonstrate reuse of the same compiler.

### HR Policy Agent

The HR corpus contains synthetic leave, expense, and security policies, including an employee-handbook PDF. I use it to demonstrate grounded policy answers, combining multiple policy sources, and refusing unsupported employee questions.

### Procurement Agent

The procurement corpus contains an inventory CSV, a synthetic supplier quote, and supplier terms. I use this domain to show that the compiler can identify where retrieval alone is insufficient and justify tools such as csv_lookup and calculator for stock, price, and calculation tasks.

### Unseen Municipal Agent

The third domain uses fictional parking and curbside program documents. I included it to demonstrate that the compiler is not tied to the HR or procurement examples. The sources are synthetic and should not be represented as real local ordinances or legal advice.

An additional logistics corpus is retained as a non-required regression fixture.

## 5. User interfaces and ways to run the project

I provide two ways to use the compiler.

The Streamlit workbench exposes the workflow through four tabs. The Factory Compiler tab supports built-in demo selection and manual uploads, profiling, requirement confirmation, groundability, evaluation generation, agent compilation, runtime questions, and optimization. The Evaluation and Diff Audit tab exposes scorecards and optimizer artifacts. The other tabs provide a generic chat runner and system diagnostics.

I also provide a CLI for repeatable and scriptable runs. It supports compile-only mode for offline preparation and a provider-backed path for executing the runtime, judge, and optimizer. This lets me run the system interactively during a demonstration and reproducibly in automation.

## 6. LLM gateway and provider handling

I use a provider-neutral gateway so that the compiler does not depend on a single model vendor. The gateway supports local Ollama, Groq, and OpenRouter through OpenAI-compatible chat completions.

The gateway handles provider selection, timeouts, retries for retryable failures, optional fallback, Groq request pacing, and token-usage accounting. It does not silently conceal authentication errors or malformed requests. Provider secrets are read from the runtime environment or supported Streamlit secrets; they are not committed to the repository.

I use explicit model identifiers and defaults. A release test exposed a case where an empty environment variable was treated as a model name. I corrected the configuration lookup so that an empty value behaves as unset, added a regression test, and updated the GitHub Actions workflow to supply explicit fallback model identifiers.

## 7. Testing and engineering controls

I use several kinds of tests rather than relying on a single end-to-end happy path:

- Unit tests cover configuration, provider routing, retry behavior, ingestion, schemas, retrieval, tools, and individual compiler stages.
- Integration tests exercise persistence, ingestion/retrieval, judging, optimization, and the generic runtime together.
- Streamlit AppTest checks that the workbench renders and basic controls are safe before a project exists.
- Playwright/Chromium acceptance checks the workbench in a real browser, including file uploads, profiling, requirements, groundability, 24-case generation, compilation, and a narrow viewport.
- CI runs format and lint checks, the test suite, deterministic demo preparation, and a production Docker build.
- Hosted acceptance uses the Render URL so that the public deployment is tested separately from the local CI server.

I distinguish deterministic preparation evidence from model-backed quality evidence. Preparing a 24-case suite and AgentSpec proves that the inputs are ready; it does not prove that the model answered those cases correctly. Only completed provider-backed runs with retained scorecards count as evaluation results.

### 7.1 Current provider-backed evaluation evidence

I retain baseline scorecards for all three required demonstration domains, but I do not present them as completed optimized evaluations. The recorded baselines are HR Policy 9/24 (37.5%, 72,638 tokens), Procurement 5/24 (20.8%, 60,978 tokens), and Unseen Municipal 6/24 (25.0%, 77,429 tokens). The original runs stopped before an optimizer round because the initial token budget was too small; subsequent attempts exposed the Groq Free daily quota limit. I corrected the runner's usage-property handling, increased the evaluation budget, improved the generated factual questions and tool rules, and changed the workflow to process one unfinished domain per quota window. The workflow is scheduled for 00:15 UTC and defaults to one optimizer round. Until each domain has a completed `run_manifest.json`, a baseline scorecard, optimizer history, and final report, I describe M7 as implemented but not fully accepted.

## 8. Deployment

I deployed the Streamlit application to Render using a Docker image built from the repository. The Dockerfile uses Python 3.12, installs runtime dependencies, runs the service as a non-root user, and binds Streamlit to the Render-provided port on 0.0.0.0. The Render service has a health-check path at /_stcore/health.

The live workbench is available at:

**https://forgeai-agent-compiler-bj0a.onrender.com**

Render reported the service's Docker build and deployment as successful and the service as live. The deployment uses the Free plan, so I treat local SQLite history and temporary uploads as ephemeral. This is a portfolio demonstration deployment rather than a promise of persistent production storage or high availability.

The model credential configured for GitHub Actions is not automatically copied into Render. The hosted workbench needs the Groq API key to be set separately as a secret in the Render service environment before model-backed chat and optimization can run there.

## 9. Security, limitations, and responsible use

I treat uploaded documents as untrusted content. The runtime uses an allow-list of tools, validates tool arguments, constrains CSV file paths to the configured documents directory, and checks citations against retrieved evidence. Unsupported requests are returned explicitly instead of being filled with outside assumptions.

The demo documents are synthetic and must not be treated as real company policies, procurement contracts, or municipal regulations. The current Render deployment uses temporary local storage, so it is not suitable for confidential documents or persistent multi-user workloads. A production deployment would need durable storage/database services, authentication and authorization, retention rules, monitoring, and additional performance/security validation.

The quality of provider-backed answers also depends on model availability, model behavior, provider quotas, and network conditions. For that reason, I retain provider metadata and test outputs rather than claiming that a passing software test suite guarantees perfect AI answers.

## 10. What the project demonstrates

Through ForgeAI, I demonstrate more than the ability to connect a model to a vector database. I demonstrate a complete engineering workflow for building agents from changing document collections: structured requirements, evidence coverage, test-first compilation, scoped tool execution, grounded runtime validation, hybrid evaluation, bounded optimization, audit artifacts, a browser-based interface, and hosted deployment.

My main result is a reusable compiler whose behavior can be inspected and tested at each stage. The three demo domains show how the same generic pipeline can be applied to different corpora, while the locked evaluation suites and audit files make it possible to discuss measured behavior and failure cases rather than relying only on a scripted demonstration.

## 11. Live links

- **Live workbench:** https://forgeai-agent-compiler-bj0a.onrender.com
- **Source repository:** https://github.com/Shrulex/forgeai-agent-compiler
- **CI history:** https://github.com/Shrulex/forgeai-agent-compiler/actions
- **M7 evaluation workflow:** https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml
- **Render dashboard:** https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g
