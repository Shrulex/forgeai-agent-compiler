# M8 Deployment

The repository includes container configuration for a managed Docker web service.

## Render deployment

1. Connect this GitHub repository to Render and select the included `render.yaml` blueprint.
2. Review the Docker build and service configuration.
3. Add LLM provider credentials as host-managed secret environment variables. Do not place secrets in source files or logs.
4. Deploy, then verify `/_stcore/health`, open the UI, and test with a small synthetic corpus.
5. Account for cold starts and embedding-model downloads. Dense retrieval is optional; local BM25-only mode is lighter.

## Run locally in Docker

```bash
docker build -t forgeai-agent-compiler .
docker run --rm -p 10000:10000 --env-file .env forgeai-agent-compiler
```

This is deployment-ready configuration, not proof of a live deployment. A hosted URL must be verified after deployment from the hosting provider account.
