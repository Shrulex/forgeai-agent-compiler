# M8 — Render Deployment and Live Demonstration

ForgeAI is deployed as a Dockerized Streamlit web service on Render.

- **Live application:** https://forgeai-agent-compiler-bj0a.onrender.com
- **Render service dashboard:** https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g
- **Git repository:** https://github.com/Shrulex/forgeai-agent-compiler
- **Branch:** main
- **Runtime:** Docker / Python 3.12 / Streamlit
- **Health endpoint:** /_stcore/health
- **Plan:** Render Free

The service was created from the repository Blueprint. Render reported the initial Docker build and deploy as successful and the service as live. A subsequent environment-configuration deploy also reached live.

## Runtime configuration

| Key | Configuration |
|---|---|
| PROVIDER | groq |
| GROQ_BASE_URL | https://api.groq.com/openai/v1 |
| GROQ_MODEL | openai/gpt-oss-20b |
| GROQ_TPM | 6000 |
| GROQ_MIN_INTERVAL_SECONDS | 12 |
| GROQ_API_KEY | Must be stored as a secret in Render Environment settings |

The Groq key in GitHub Actions is separate from Render's environment. Adding a GitHub repository secret does **not** copy it into the Render service. Open the [Render Environment page](https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g), add GROQ_API_KEY as a secret, and save/deploy the change. Never put the key in render.yaml, README files, source code, or chat.

The currently configured model identifier appears in the [Groq supported-model catalogue](https://console.groq.com/docs/models). Model availability and account limits can change, so verify the provider catalogue if a request returns a model error.

## Workbench experience

The hosted app supports the full compile-only journey without model credentials:

1. Open **Factory Compiler**.
2. Select a built-in demo corpus or upload supported files.
3. Profile the corpus.
4. Confirm the structured requirements.
5. Run the groundability guard.
6. Generate the locked 24-case evaluation set.
7. Compile the agent specification.
8. Download the evaluation JSON or AgentSpec.

With the Groq key configured, enable provider use to ask runtime questions and run live evaluation/optimization. Provider calls consume the account's available quota. The Render service is configured with conservative Groq pacing (6,000 tokens/minute and a 12-second minimum interval).

## Hosted browser acceptance

The GitHub Actions CI workflow runs tests/e2e/test_streamlit_workbench.py against the Render URL. The test waits for the hosted Streamlit health endpoint, opens the public workbench in Chromium, checks the app heading and four tabs, uploads a CSV and text file, exercises profiling, requirements, groundability, 24-case generation, compilation, and checks a narrow mobile viewport.

The hosted check is a release gate: a deployment that cannot pass this browser journey must not be described as fully accepted. The current main CI run [#46365834594](https://github.com/Shrulex/forgeai-agent-compiler/actions/runs/46365834594) passed formatting, lint, unit/integration tests, hosted health and browser acceptance, deterministic preparation, production Docker build, and the non-root container smoke test.

## Deployment operations

The service is connected to the Git repository, but automatic deploys are disabled so releases can be explicitly controlled. A deployment can be triggered from the Render dashboard or through the Render API/MCP after confirming the target service and commit.

The repository also contains .github/workflows/deploy-render.yml for deployments that use a Render API key and service ID stored as GitHub Actions secrets. The current service was created and initially deployed through the connected Render account; the separate workflow is optional.

## Persistence and production boundaries

The current Render plan is Free and uses the container filesystem. Treat uploaded documents, temporary workspaces, and local SQLite history as ephemeral across restarts, redeploys, and instance replacement. This is appropriate for a public portfolio demonstration with synthetic data, not a durable multi-user production system.

Before handling sensitive or operational data, add persistent external storage/database, define retention and backup policies, add authentication/authorization, and load-test the deployment. Do not upload real employee policies, contracts, customer records, or confidential files.

## Verification record

Use these live sources rather than relying on this document alone:

- [Render service status and deploy history](https://dashboard.render.com/web/srv-dc6fultg1s2s73ce2k2g)
- [Main CI history](https://github.com/Shrulex/forgeai-agent-compiler/actions)
- [Hosted acceptance workflow code](../.github/workflows/ci.yml)
- [Provider-backed M7 evaluation history](https://github.com/Shrulex/forgeai-agent-compiler/actions/workflows/run-demo-evaluations.yml)

The deployment is considered complete only after the service is live, the hosted health check succeeds, the real-browser upload-to-compile test passes, and provider-backed demos complete with valid scorecards.
