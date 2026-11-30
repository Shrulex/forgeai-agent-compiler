"""CLI and pipeline acceptance checks using the committed inventory corpus."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from cli import build_parser, main

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
INVENTORY_CORPUS = REPOSITORY_ROOT / "examples" / "demo_inventory"


def test_compile_parser_exposes_unattended_and_offline_modes() -> None:
    args = build_parser().parse_args(
        [
            "compile",
            "--brief",
            "Build a stock assistant from this inventory.",
            "--docs",
            str(INVENTORY_CORPUS),
            "--auto-answer",
            "--max-iterations",
            "2",
        ]
    )

    assert args.command == "compile"
    assert args.auto_answer is True
    assert args.max_iterations == 2
    assert args.compile_only is False


def test_cli_compile_only_writes_versioned_audit_artifacts(tmp_path: Path) -> None:
    output_dir = tmp_path / "inventory-run"
    database_path = tmp_path / "forgeai.sqlite3"
    output = StringIO()

    exit_code = main(
        [
            "compile",
            "--brief",
            "Build an inventory assistant that answers stock and price questions.",
            "--docs",
            str(INVENTORY_CORPUS),
            "--output",
            str(output_dir),
            "--db",
            str(database_path),
            "--compile-only",
            "--auto-answer",
            "--no-dense",
        ],
        output=output,
    )

    assert exit_code == 0, output.getvalue()
    assert "Status: compiled_only" in output.getvalue()
    assert "NOT MEASURED" in output.getvalue()
    for artifact in (
        "ingestion_manifest.json",
        "corpus_profile.json",
        "requirements.json",
        "coverage_matrix.json",
        "eval_set.json",
        "agent_v0.json",
        "final_report.md",
        "pipeline_summary.json",
    ):
        assert (output_dir / artifact).is_file(), artifact

    requirements = json.loads((output_dir / "requirements.json").read_text(encoding="utf-8"))
    suite = json.loads((output_dir / "eval_set.json").read_text(encoding="utf-8"))
    agent = json.loads((output_dir / "agent_v0.json").read_text(encoding="utf-8"))
    summary = json.loads((output_dir / "pipeline_summary.json").read_text(encoding="utf-8"))

    assert "coverage_matrix" in requirements
    assert len(suite["cases"]) == 24
    assert suite["category_counts"] == {
        "multi_doc_synthesis": 4,
        "near_miss_refusal": 6,
        "single_doc_factual": 10,
        "tool_triggering": 4,
    }
    assert agent["eval_case_count"] == 24
    assert agent["compiled_after_evaluation"] is True
    assert {item["name"] for item in agent["enabled_tools"]} == {
        "csv_lookup",
        "calculator",
    }
    assert summary["evaluated"] is False
    assert summary["best_pass_rate"] is None


def test_compile_only_rejects_empty_brief_without_creating_quality_claim(
    tmp_path: Path,
) -> None:
    output = StringIO()
    exit_code = main(
        [
            "compile",
            "--brief",
            "   ",
            "--docs",
            str(INVENTORY_CORPUS),
            "--output",
            str(tmp_path / "invalid"),
            "--compile-only",
        ],
        output=output,
    )

    assert exit_code == 1
    assert "brief must not be empty" in output.getvalue()


def test_cli_compiles_unseen_demo_three_without_provider_credentials(tmp_path: Path) -> None:
    output_dir = tmp_path / "unseen-parking-run"
    database_path = tmp_path / "unseen.sqlite3"
    output = StringIO()
    unseen_docs = REPOSITORY_ROOT / "demos" / "demo_3_unseen" / "docs"

    exit_code = main(
        [
            "compile",
            "--brief",
            (
                "Build a municipal parking assistant that answers questions about permits, "
                "fees, loading limits and appeal procedures."
            ),
            "--docs",
            str(unseen_docs),
            "--output",
            str(output_dir),
            "--db",
            str(database_path),
            "--compile-only",
            "--auto-answer",
            "--no-dense",
        ],
        output=output,
    )

    assert exit_code == 0, output.getvalue()
    summary = json.loads((output_dir / "pipeline_summary.json").read_text(encoding="utf-8"))
    suite = json.loads((output_dir / "eval_set.json").read_text(encoding="utf-8"))
    assert summary["evaluated"] is False
    assert summary["evaluation_cases"] == 24
    assert suite["category_counts"] == {
        "multi_doc_synthesis": 6,
        "near_miss_refusal": 6,
        "single_doc_factual": 12,
    }
