# M8 Deployment and Live Demonstration

ForgeAI is a Streamlit workbench. The repository now supports two deployment routes and a real-browser smoke test for the Render route. A deployment is only considered complete after the public URL responds and the hosted upload-to-compile journey passes.

## Recommended first deployment: Streamlit Community Cloud

For a first public project demonstration, Community Cloud is the shortest path because it deploys the Streamlit app directly from GitHub and does not require a separate Docker service.

1. Open https://share.streamlit.io/ and sign in with the GitHub account that has repository admin access.
2. Create an app using repository `Shrulex/forgeai-agent-compiler`, branch `main`, and entry point `app.py`.
3. Select Python 3.12 in Advanced settings.
4. Paste the contents of `.streamlit/secrets.toml.example` into the app's Secrets panel, replacing the placeholder with your own provider key. Start with one provider; you do not need to configure a fallback.
5. Deploy and copy the generated `https://<your-app>.streamlit.app` URL.

The app's LLM checkbox is off by default. That lets a visitor explore the bundled synthetic corpora, profile them, run intake and groundability, generate a locked 24-case set and compile an agent without using model credits. Turn on the provider checkbox only when a live runtime answer or hybrid evaluation is needed.

### Built-in demonstration corpora

The Factory Compiler tab includes a **Corpus source** selector:

- **Demo 1 — HR policies:** three policy Markdown files and the synthetic employee-handbook PDF.
- **Demo 2 — Procurement:** inventory CSV plus supplier quote and terms PDFs; this demo is designed to exercise the CSV lookup and calculator tools.
- **Demo 3 — Unseen municipal domain:** two synthetic parking/curbside Markdown sources.

Selecting a built-in demo copies its committed source files into an isolated temporary project directory and fills a suggested brief. A visitor can therefore try the live site without first downloading or manually uploading the sample files. The original multi-file upload route remains available.

### Verify Community Cloud

Use each built-in demo once. At minimum verify the four tabs, corpus profile, intake, evidence coverage, the 24-case evaluation set, agent compilation and artifact downloads. With provider credentials configured, also test one grounded answer and one unsupported question. Restart the app and repeat a fresh project; local SQLite and uploaded files on hosted free tiers are not durable storage.

After the app is healthy, add a GitHub repository variable `FORGEAI_HOSTED_URL` containing its exact public base URL. Main CI will then run the Playwright browser flow against the live app on future runs.

## Alternative: Render Docker deployment

The repository includes `render.yaml`, a non-root Docker image and `.github/workflows/deploy-render.yml`.

1. Create a Render web service from the repository blueprint and confirm it uses the Docker runtime.
2. Add Render environment secrets for `PROVIDER` and the selected provider key (for example `GROQ_API_KEY` and optionally `GROQ_MODEL`). Do not put credentials in `render.yaml`.
3. Add GitHub repository Actions secrets `RENDER_API_KEY` and `RENDER_SERVICE_ID`.
4. Open **Actions → ForgeAI Render Deploy → Run workflow** on `main`.
5. The workflow triggers the deployment, waits for Render to report `live`, checks `/_stcore/health`, then runs the same Playwright browser test against the returned service URL. The deploy is not marked successful unless the hosted upload-to-compile journey also passes.

The committed blueprint currently uses Render's Free plan, which is appropriate for a portfolio demonstration but not a continuously available production service. Free web services spin down after 15 minutes without traffic, can take about a minute to wake, and use an ephemeral filesystem. That means local SQLite history and uploaded temporary files can disappear after a restart, spin-down or redeploy. For a scheduled presentation, open the app ahead of time; for durable run history use an external database or a paid persistent storage option.

## Provider-backed M7 evaluations

The separate workflow **Actions → ForgeAI Provider-Backed Demo Evaluations → Run workflow** evaluates the same prepared 24-case suites through the generic runtime, hybrid judge and bounded critic-optimizer. Configure one GitHub repository secret, `GROQ_API_KEY` or `OPENROUTER_API_KEY`, and set repository variable `FORGEAI_PROVIDER` to the matching provider. Choose `all_required` to run HR, procurement and unseen municipal, or run one domain first to validate provider access and token usage.

The workflow records versioned agent specs, baseline/best scorecards, optimizer iteration logs, the final report, provider/token/latency metadata and SQLite iteration summaries/diffs under `artifacts/demo_runs/`. No model-quality result is claimed until the workflow completes with real credentials.

## Local container verification

```bash
docker build -t forgeai-agent-compiler .
docker run --rm -p 10000:10000 --env-file .env forgeai-agent-compiler
```

The image runs as a non-root user. The Docker build context excludes local environment secrets, Streamlit secrets, local databases, caches and generated artifacts.

## Verification boundary

Repository code and CI are deploy-ready, but repository changes alone cannot create an app inside a Streamlit or Render account. The public URL, hosting secrets and provider credentials must be configured by an account owner. Once deployed, the browser smoke test establishes that the live site—not just the local CI server—can accept a corpus and compile an agent.
