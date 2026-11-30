"""Tests for upload isolation and the Streamlit workbench smoke path."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.workbench import (
    allocate_upload_path,
    cleanup_workbench_directory,
    safe_upload_name,
)


def test_upload_name_discards_path_components() -> None:
    assert safe_upload_name("../../policy.pdf") == "policy.pdf"
    assert safe_upload_name("folder\\secret.csv") == "secret.csv"
    assert safe_upload_name("notes.md") == "notes.md"


def test_upload_name_rejects_empty_or_special_names() -> None:
    for name in ("", ".", "..", "/", "\\\\"):
        with pytest.raises(ValueError):
            safe_upload_name(name)


def test_upload_destinations_do_not_overwrite_duplicate_names(tmp_path: Path) -> None:
    first = allocate_upload_path(tmp_path, "../../policy.pdf")
    first.write_text("first", encoding="utf-8")

    second = allocate_upload_path(tmp_path, "policy.pdf")

    assert first.name == "policy.pdf"
    assert second.name == "policy_1.pdf"
    assert first.parent == second.parent == tmp_path.resolve()
    assert first.read_text(encoding="utf-8") == "first"


def test_streamlit_workbench_renders_without_provider_credentials() -> None:
    repository_root = Path(__file__).resolve().parents[2]
    app = AppTest.from_file(str(repository_root / "app.py")).run()

    assert not app.exception
    assert app.title[0].value == "ForgeAI Agent Compiler"
    assert any("Upload one or more supported documents" in item.value for item in app.info)



def test_cleanup_removes_only_direct_workbench_temp_directories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.workbench.tempfile.gettempdir", lambda: str(tmp_path))
    project_root = tmp_path / "forgeai-workbench-test"
    project_root.mkdir()
    (project_root / "corpus.txt").write_text("temporary corpus", encoding="utf-8")

    assert cleanup_workbench_directory(project_root) is True
    assert not project_root.exists()

    unrelated_root = tmp_path / "unrelated"
    unrelated_root.mkdir()
    assert cleanup_workbench_directory(unrelated_root) is False
    assert unrelated_root.is_dir()
