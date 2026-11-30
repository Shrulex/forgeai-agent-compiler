"""Unit checks for safe demo-runner preconditions and scorecard structure."""

from types import SimpleNamespace

import pytest

from scripts.prepare_demos import DEMO_CONFIGS
from scripts.run_demo import build_scorecard, load_demo_inputs


def test_demo_runner_rejects_unknown_domain(tmp_path) -> None:
    with pytest.raises(ValueError, match="Unknown demo"):
        load_demo_inputs("made-up", tmp_path)


def test_demo_runner_requires_prepared_immutable_artifacts(tmp_path) -> None:
    with pytest.raises(FileNotFoundError, match="prepare first"):
        load_demo_inputs("policy", tmp_path)


def test_scorecard_contains_baseline_best_and_each_iteration() -> None:
    iteration = SimpleNamespace(
        agent_version=0,
        passed_count=18,
        test_count=24,
        pass_rate=0.75,
        deterministic_pass_rate=0.875,
        failure_counts={"hallucination": 6},
        total_tokens=600,
        average_latency_ms=120.0,
        model_dump=lambda mode="json": {"iteration": 0, "pass_rate": 0.75},
    )
    report = SimpleNamespace(
        test_count=24,
        passed_count=18,
        pass_rate=0.75,
        deterministic_pass_rate=0.875,
        failure_counts={"hallucination": 6},
        total_tokens=600,
        average_latency_ms=120.0,
    )
    result = SimpleNamespace(
        iterations=[iteration],
        best_agent=SimpleNamespace(version=0),
        best_report=report,
        stopped_reason="all_cases_passed",
        total_tokens=600,
    )

    card = build_scorecard(result)
    assert card["test_suite_size"] == 24
    assert card["baseline"]["pass_rate"] == 0.75
    assert card["selected_best"]["pass_rate"] == 0.75
    assert card["iterations"] == [{"iteration": 0, "pass_rate": 0.75}]
    assert card["stopped_reason"] == "all_cases_passed"
