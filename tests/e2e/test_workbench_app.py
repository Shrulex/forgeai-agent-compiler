"""Streamlit AppTest smoke tests for the M6 workbench."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[2] / "app.py"


def test_workbench_renders_without_uploads_or_provider_credentials() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()

    assert not app.exception
    assert any(element.value == "ForgeAI Agent Compiler" for element in app.title)
    assert len(app.file_uploader) == 1


def test_reset_control_is_safe_before_a_project_exists() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()

    app.button[0].click().run()

    assert not app.exception
    assert any(element.value == "ForgeAI Agent Compiler" for element in app.title)
