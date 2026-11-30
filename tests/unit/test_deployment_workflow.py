"""Static safety checks for the manual Render deployment workflow."""

from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_render_deploy_requires_owner_managed_secrets_and_health_check() -> None:
    workflow = (REPOSITORY_ROOT / ".github" / "workflows" / "deploy-render.yml").read_text(
        encoding="utf-8"
    )

    assert "workflow_dispatch:" in workflow
    assert "${{ secrets.RENDER_API_KEY }}" in workflow
    assert "${{ secrets.RENDER_SERVICE_ID }}" in workflow
    assert "/_stcore/health" in workflow
    assert "refs/heads/main" in workflow
    assert 'base_url = "https://api.render.com/v1"' in workflow
    assert 'f"{base_url}/services/{service_id}/deploys"' in workflow
    assert "api_key =" in workflow
    assert '"commitId": os.environ["COMMIT_SHA"]' in workflow
    assert '"clearCache":' in workflow
    assert '"deployMode":' not in workflow
    assert "deploys?limit=20" in workflow
    assert 'entry.get("deploy", {})' in workflow
    render_blueprint = (REPOSITORY_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "autoDeployTrigger: off" in render_blueprint
