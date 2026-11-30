"""M2 profiler, intake and groundability acceptance tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.groundability import apply_groundability, check_groundability
from src.ingest import ingest_folder
from src.intake import conduct_intake
from src.profiler import profile_folder


def test_profiler_detects_numeric_csv_and_recommends_row_tools(tmp_path: Path) -> None:
    (tmp_path / "inventory.csv").write_text(
        "part_id,quantity,unit_price\nA-1,12,19.5\nB-2,3,125.0\n",
        encoding="utf-8",
    )
    (tmp_path / "policy.md").write_text(
        "# Inventory Policy\nReserve stock policy limits are defined here.",
        encoding="utf-8",
    )
    profile = profile_folder(tmp_path)
    assert profile.file_count == 2
    assert profile.chunking.strategy == "row"
    assert profile.recommended_tools == ["csv_lookup", "calculator"]
    assert "tabular_lookup" in profile.available_capabilities
    assert profile.documents[0].columns or profile.documents[1].columns
    assert profile.top_terms


def test_profiler_uses_short_chunks_for_policy_only_corpus(tmp_path: Path) -> None:
    (tmp_path / "policy.txt").write_text(
        ("Policy procedure compliance clause eligibility " * 30), encoding="utf-8"
    )
    profile = profile_folder(tmp_path)
    assert profile.chunking.strategy == "short_policy"
    assert profile.chunking.chunk_size == 180
    assert profile.chunking.overlap == 27


def test_intake_asks_at_most_five_corpus_grounded_questions(tmp_path: Path) -> None:
    (tmp_path / "one.csv").write_text("id,quantity\nA,2\n", encoding="utf-8")
    (tmp_path / "two.txt").write_text("Inventory records are maintained.", encoding="utf-8")
    profile = profile_folder(tmp_path)
    plan = conduct_intake("Build an inventory assistant.", profile)
    assert 0 <= len(plan.questions) <= 5
    assert all(question.reason for question in plan.questions)
    assert plan.requirements.brief == "Build an inventory assistant."
    assert plan.requirements.requested_tools == ["csv_lookup", "calculator"]


def test_groundability_flags_external_metric_and_updates_refusal_scope(tmp_path: Path) -> None:
    (tmp_path / "hr.txt").write_text(
        "Employee leave policy allows annual leave with manager approval.",
        encoding="utf-8",
    )
    ingestion = ingest_folder(tmp_path)
    profile = profile_folder(tmp_path, ingestion=ingestion)
    from src.intake import IntakeRequirements

    requirements = IntakeRequirements(
        brief="Answer employee leave questions and provide live stock prices.",
        agent_role="HR policy assistant",
        must_answer_topics=["annual leave policy"],
        supported_scope=["employee leave", "live stock prices"],
    )
    report = check_groundability(requirements, profile, ingestion)
    assert any("stock prices" in item for item in report.flagged_unsupported)
    assert any(entry.status == "unsupported" for entry in report.coverage_matrix)
    updated = apply_groundability(requirements, report)
    assert any("stock prices" in item for item in updated.must_refuse_topics)
    assert any(entry.status == "supported" for entry in report.coverage_matrix)


def test_groundability_does_not_enable_unrequested_tools(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("A static note about leave policy.", encoding="utf-8")
    ingestion = ingest_folder(tmp_path)
    profile = profile_folder(tmp_path, ingestion=ingestion)
    from src.intake import IntakeRequirements

    requirements = IntakeRequirements(
        brief="Answer leave questions.",
        agent_role="Policy assistant",
        supported_scope=["weather forecast"],
        requested_tools=[],
    )
    report = check_groundability(requirements, profile, ingestion)
    assert report.coverage_matrix[0].status == "unsupported"
    assert report.coverage_matrix[0].supporting_tools == []


def test_intake_rejects_empty_brief(tmp_path: Path) -> None:
    profile = profile_folder(tmp_path)
    with pytest.raises(ValueError, match="brief"):
        conduct_intake("  ", profile)



def test_intake_respects_descriptive_only_table_scope(tmp_path: Path) -> None:
    (tmp_path / "inventory.csv").write_text(
        "part_id,quantity,unit_price\\nA-1,12,19.5\\nB-2,3,125.0\\n",
        encoding="utf-8",
    )
    profile = profile_folder(tmp_path)
    plan = conduct_intake(
        "Build an inventory assistant.",
        profile,
        answers={"tabular_scope": "Descriptive lookup only; no calculations."},
    )

    assert plan.requirements.requested_tools == ["csv_lookup"]


def test_intake_can_disable_cross_document_synthesis(tmp_path: Path) -> None:
    (tmp_path / "first.txt").write_text(
        "Leave policy requires manager approval.", encoding="utf-8"
    )
    (tmp_path / "second.txt").write_text(
        "Expense policy requires receipts for expenses.", encoding="utf-8"
    )
    profile = profile_folder(tmp_path)
    plan = conduct_intake(
        "Build an employee policy assistant.",
        profile,
        answers={"cross_document": "No, keep documents separate."},
    )

    assert "multi_document_synthesis" not in plan.requirements.supported_scope
