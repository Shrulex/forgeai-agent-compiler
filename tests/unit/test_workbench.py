"""Tests for the M6 workbench helpers."""

from src.workbench import safe_upload_name


def test_upload_name_discards_path_components() -> None:
    assert safe_upload_name("../../policy.pdf") == "policy.pdf"
    assert safe_upload_name("folder\\secret.csv") == "secret.csv"
    assert safe_upload_name("notes.md") == "notes.md"
