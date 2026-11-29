"""Database tests for run integrity, score aggregation, diffs, and chat logs."""

from __future__ import annotations

import sqlite3

import pytest

from src.db import Database


def test_run_foreign_keys_and_exact_iteration_aggregates(tmp_path) -> None:
    with Database(tmp_path / "forgeai-test.db") as database:
        run_id = database.create_run("synthetic", "Evaluate test fixtures", run_id="run-001")

        iter_zero = [
            {
                "case_id": f"case-{index:02d}",
                "passed": index < 18,
                "failure_type": None if index < 18 else "retrieval_miss",
                "latency_ms": 12.5,
                "details": {"expected": "fact"},
            }
            for index in range(24)
        ]
        iter_one = [
            {
                "case_id": f"case-{index:02d}",
                "passed": index < 20,
                "failure_type": None if index < 20 else "hallucination",
            }
            for index in range(24)
        ]
        assert database.add_test_results(run_id, 0, iter_zero) == 24
        assert database.add_test_results(run_id, 1, iter_one) == 24
        database.add_iteration_diff(
            run_id,
            1,
            "grounding",
            "--- v0\n+++ v1\n-tight rule\n+cite source",
            rationale="Correct two unsupported answers",
            accepted=True,
            score_before=0.75,
            score_after=0.833333,
        )
        database.update_run(
            run_id,
            status="evaluated",
            best_score=20 / 24,
            best_version="agent_v1",
            total_tokens=850,
        )

        summaries = database.get_iteration_summary(run_id)
        assert summaries == [
            {
                "iter_num": 0,
                "test_count": 24,
                "passed_count": 18,
                "failed_count": 6,
                "pass_rate": 0.75,
                "failure_counts": {"retrieval_miss": 6},
            },
            {
                "iter_num": 1,
                "test_count": 24,
                "passed_count": 20,
                "failed_count": 4,
                "pass_rate": 20 / 24,
                "failure_counts": {"hallucination": 4},
            },
        ]
        assert database.get_run(run_id)["best_version"] == "agent_v1"
        assert len(database.get_iteration_diffs(run_id)) == 1

        with pytest.raises(sqlite3.IntegrityError):
            database.add_test_result("missing-run", 0, "orphan", False)


def test_chat_and_document_records_are_persisted(tmp_path) -> None:
    with Database(tmp_path / "forgeai-test.db") as database:
        run_id = database.create_run("demo", "sample brief")
        database.add_chat_log(
            run_id,
            "agent_v0",
            "What is the rule?",
            {"status": "ANSWERED", "answer": "See policy."},
            latency_ms=4.2,
        )
        database.add_document(
            run_id,
            {
                "doc_id": "doc-1",
                "source_path": "policies/leave.pdf",
                "file_name": "leave.pdf",
                "file_type": "pdf",
                "status": "extracted",
                "page_count": 3,
                "row_count": 0,
                "chunk_count": 5,
                "columns": {},
                "warnings": [],
            },
        )

        logs = database.get_chat_logs(run_id)
        assert logs[0]["response"] == {"answer": "See policy.", "status": "ANSWERED"}
        assert database.get_document_summary(run_id) == {
            "document_count": 1,
            "page_count": 3,
            "row_count": 0,
            "chunk_count": 5,
        }


def test_duplicate_case_for_same_iteration_is_rejected() -> None:
    with Database(":memory:") as database:
        run_id = database.create_run("unit-test")
        database.add_test_result(run_id, 0, "case-1", True)
        with pytest.raises(sqlite3.IntegrityError):
            database.add_test_result(run_id, 0, "case-1", False)
