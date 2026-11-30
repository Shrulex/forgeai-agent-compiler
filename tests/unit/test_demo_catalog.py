"""Tests for the built-in workbench demo catalogue."""

from __future__ import annotations

from src.demo_catalog import BUILTIN_DEMOS, get_builtin_demo_files


def test_builtin_demo_catalog_contains_two_required_domains_and_unseen_domain() -> None:
    assert list(BUILTIN_DEMOS) == [
        "Demo 1 — HR policies",
        "Demo 2 — Procurement",
        "Demo 3 — Unseen municipal domain",
    ]


def test_builtin_hr_demo_includes_markdown_and_employee_handbook_pdf() -> None:
    files = get_builtin_demo_files("Demo 1 — HR policies")
    names = {name for name, _content in files}

    assert "employee_handbook.pdf" in names
    assert any(name.endswith(".md") for name in names)
    assert all(content for _name, content in files)


def test_builtin_procurement_demo_includes_csv_and_two_supplier_pdfs() -> None:
    files = get_builtin_demo_files("Demo 2 — Procurement")
    names = {name for name, _content in files}

    assert "inventory.csv" in names
    assert "supplier_quote.pdf" in names
    assert "supplier_terms.pdf" in names


def test_builtin_unseen_demo_loads_both_municipal_sources() -> None:
    files = get_builtin_demo_files("Demo 3 — Unseen municipal domain")

    assert len(files) == 2
    assert all(name.endswith(".md") for name, _content in files)


def test_builtin_demo_loader_rejects_unknown_selection() -> None:
    try:
        get_builtin_demo_files("User supplied path")
    except ValueError as exc:
        assert "Unknown built-in demo" in str(exc)
    else:
        raise AssertionError("Unknown demo selections must be rejected.")
