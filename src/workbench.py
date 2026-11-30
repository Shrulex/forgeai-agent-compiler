"""Small helpers shared by the M6 workbench and its tests."""

from pathlib import Path


def safe_upload_name(name: str) -> str:
    """Discard directory components from an uploaded filename."""
    return Path(name.replace("\\", "/")).name
