# M8 Deployment

The repository includes container configuration for a managed Docker web service and a manual Render deployment workflow.

## Render service setup

1. Connect this GitHub repository to Render and create/sync the included `render.yaml` blueprint.
2. Confirm the service is a Docker web service on the `main` branch and that its health-check path is `/_stcore/health`.
3. In GitHub repository Settings → Secrets and variables → Actions, add:
   - `RENDER_API_KEY`: a Render API key with permission to deploy this service.
   - `RENDER_SERVICE_ID`: the Render service ID for this repository's web service.
4. Add LLM provider credentials separately in Render as secret environment variables only if provider-backed answer generation and optimization are needed. Do not commit provider keys or Render API keys.
5. Open GitHub Actions → **ForgeAI Render Deploy** → Run workflow. Select the `main` branch and choose whether to clear the build cache.
6. The workflow triggers a deploy for the selected Git commit, waits for Render status `live`, retrieves the service URL, and checks `/_stcore/health`.

The workflow deliberately fails with a clear message when the two Render repository secrets are absent. A configured service and credentials are required; repository code cannot create access to an external Render account by itself.

## Run locally in Docker

```bash
docker build -t forgeai-agent-compiler .
docker run --rm -p 10000:10000 --env-file .env forgeai-agent-compiler
```

The CI pipeline builds the production image on every validated change. This is separate from evidence of a public deployment: the latter is recorded only after the manual workflow succeeds and the health check passes.
