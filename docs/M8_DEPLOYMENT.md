# M8 Deployment

ForgeAI supports two hosting paths: Streamlit Community Cloud for the managed Streamlit workbench, and Render for the committed Docker deployment workflow. Neither is considered live until a real public URL is deployed and smoke-tested.

## Streamlit Community Cloud

1. Create a Streamlit Community Cloud app for repository `Shrulex/forgeai-agent-compiler`, branch `main`, entry point `app.py`.
2. Select Python 3.12 if a runtime selector is available.
3. Add provider settings in the app's Secrets panel. Example TOML:

       PROVIDER = "groq"
       GROQ_API_KEY = "..."
       GROQ_MODEL = "openai/gpt-oss-20b"
       LLM_FALLBACK_PROVIDER = "openrouter"
       OPENROUTER_API_KEY = "..."
       OPENROUTER_MODEL = "openrouter/free"

   The LLM gateway reads Streamlit secrets. Environment variables and local `.env` values take precedence. Never commit or paste secret values into logs, issues, or source.
4. Deploy and verify all four tabs, a two-file upload, a corpus profile, groundability, a 24-case evaluation download, compilation, a grounded chat answer and an unsupported/refusal response.
5. Restart the app and verify a fresh upload. Local disk on ephemeral hosts may be reset; download artifacts that must be retained.

## Render deployment

The repository includes `render.yaml`, a non-root Docker image, and `.github/workflows/deploy-render.yml`.

For automatic GitHub Actions deployment:

1. Create the Render web service from the repository's Dockerfile/blueprint.
2. Add repository Actions secrets `RENDER_API_KEY` and `RENDER_SERVICE_ID`.
3. Run the **Deploy ForgeAI to Render** workflow manually from the Actions tab.
4. Verify the deployment's `/_stcore/health` endpoint and run the same browser upload-to-compile smoke test.

Provider keys belong in Render's secret environment variables, not in the repository or workflow file. The workflow should deploy only after the service has been created and its ID confirmed.

## Local container verification

    docker build -t forgeai-agent-compiler .
    docker run --rm -p 10000:10000 --env-file .env forgeai-agent-compiler

The image runs as a non-root user. The Docker build context excludes environment secrets, Streamlit secrets, local databases, caches, and generated run/artifact folders.

## Hosted CI smoke test

After deploying a public app, add a repository variable named `FORGEAI_HOSTED_URL` with the verified app base URL (for example, `https://your-app-name.streamlit.app`). The CI workflow then runs the same Playwright flow against the hosted app: health check, four tabs, two-file upload, profile, intake, groundability, 24-case generation and agent compilation. Do not set this variable to a local or unverified endpoint.

## Verification boundary

The repository contains both hosting configurations and CI builds the production container. That does not prove a public deployment exists. No hosted URL, fresh-upload result, or provider-backed model response is claimed until the deployment is performed using an authorized hosting account and independently verified.
