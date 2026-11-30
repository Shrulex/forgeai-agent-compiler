# M8 Deployment

The primary hosted target is Streamlit Community Cloud, matching the lightweight Streamlit product architecture. Render remains available as an alternative through the committed render.yaml blueprint and Dockerfile.

## Streamlit Community Cloud

1. Push the repository to GitHub and create a Streamlit Community Cloud app.
2. Select repository Shrulex/forgeai-agent-compiler, branch main, and entry point app.py.
3. Select Python 3.12 if the deployment UI exposes a runtime selector.
4. Add provider settings in the app's Secrets panel. Example TOML:

       PROVIDER = "groq"
       GROQ_API_KEY = "..."
       GROQ_MODEL = "openai/gpt-oss-20b"
       LLM_FALLBACK_PROVIDER = "openrouter"
       OPENROUTER_API_KEY = "..."
       OPENROUTER_MODEL = "openrouter/free"

   The application gateway reads these values through st.secrets; environment variables and a local .env file take precedence. Never commit or paste secret values into logs, issues, or source.
5. Deploy and verify the public root URL, the app's upload controls, all four tabs, a small corpus compile, a grounded chat response, an unsupported/refusal response, and the 24-case artifact download.
6. Test a fresh upload after a restart. Streamlit Community Cloud local disk is ephemeral; download the output artifacts that must be retained. Dense retrieval is optional and the ONNX model resource is cached between reruns.

## Render alternative

Connect the repository to Render and select render.yaml. Add LLM provider keys as secret environment variables. Verify /_stcore/health and run the same fresh-upload smoke test. The Docker image runs the Streamlit process as a non-root user.

## Local container verification

    docker build -t forgeai-agent-compiler .
    docker run --rm -p 10000:10000 --env-file .env forgeai-agent-compiler

## Hosted CI smoke test

After the public Community Cloud app is live, add a GitHub repository variable named `FORGEAI_HOSTED_URL` containing its base URL (for example `https://your-app-name.streamlit.app`). The CI workflow then reruns the same Playwright path against the hosted app: health check, four tabs, two-file upload, profile, intake, groundability, 24-case generation and agent compilation. Do not set this variable to a local URL or an unverified endpoint.

## Verification boundary

The repository contains deployment configuration and CI builds the production image. Configuration alone is not a live deployment. No public URL, hosted fresh-upload result or hosted model response should be marked complete until an authorized hosting account is used and the URL is independently checked.
