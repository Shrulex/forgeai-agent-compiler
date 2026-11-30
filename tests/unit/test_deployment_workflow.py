"""Static safety checks for the manual Render deployment workflow."""

from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def test_render_deploy_requires_owner_managed_secrets_and_health_check() -> None:
    workflow = (REPOSITORY_ROOT / ".github" / "workflows" / "deploy-render.yml").read_text(
        encoding="utf-8"
    )

    assert "workflow_dispatch:" in workflow
    assert "${{ secrets.RENDER_API_KEY }}" in workflow
    assert "${{ secrets.RENDER_SERVICE_ID }}" in workflow
    assert "/_stcore/health" in workflow
    assert "refs/heads/main" in workflow
    assert "api.render.com/v1/services/" in workflow
    assert "api_key =" in workflow
    assert '"commitId": os.environ["COMMIT_SHA"]' in workflow
    assert '"clearCache":' in workflow
    assert '"deployMode":' not in workflow
