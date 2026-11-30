"""Unit checks for safe demo-runner preconditions and scorecard structure."""

import json
from types import SimpleNamespace

import pytest

from scripts.prepare_demos import prepare_demo
from scripts.run_demo import (
    build_scorecard,
    load_demo_inputs,
    persist_agent_version,
    snapshot_llm_usage,
)


def test_demo_runner_rejects_unknown_domain(tmp_path) -> None:
    with pytest.raises(ValueError, match="Unknown demo"):
        load_demo_inputs("made-up", tmp_path)


def test_demo_runner_requires_prepared_immutable_artifacts(tmp_path) -> None:
    with pytest.raises(FileNotFoundError, match="scripts\\.prepare_demos first"):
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


def test_snapshot_llm_usage_reads_the_gateway_usage_property() -> None:
    client = SimpleNamespace(
        usage={
            "requests": 4,
            "prompt_tokens": 120,
            "completion_tokens": 80,
            "total_tokens": 200,
        }
    )

    assert snapshot_llm_usage(client) == {
        "requests": 4,
        "prompt_tokens": 120,
        "completion_tokens": 80,
        "total_tokens": 200,
    }


def test_persist_agent_version_writes_valid_versioned_json(tmp_path) -> None:
    agent = SimpleNamespace(
        version=3,
        to_json=lambda indent=2: '{"version": 3}',
    )

    artifact = persist_agent_version(tmp_path, agent)

    assert artifact.name == "agent_v3.json"
    assert json.loads(artifact.read_text(encoding="utf-8")) == {"version": 3}
    assert artifact.read_text(encoding="utf-8").endswith("\n")


def test_prepared_inventory_bundle_is_consumable_by_runtime_runner(tmp_path) -> None:
    output_root = tmp_path / "prepared"
    manifest = prepare_demo("inventory", output_root)

    loaded_manifest, profile, eval_set, agent_spec, corpus_dir = load_demo_inputs(
        "inventory",
        output_root,
    )

    assert manifest["evaluation_case_count"] == 24
    assert loaded_manifest["source_corpus"] == "examples/demo_inventory"
    assert len(eval_set.cases) == 24
    assert eval_set.category_counts == {
        "single_doc_factual": 10,
        "multi_doc_synthesis": 4,
        "near_miss_refusal": 6,
        "tool_triggering": 4,
    }
    assert {tool.name for tool in agent_spec.enabled_tools} == {"csv_lookup", "calculator"}
    assert profile.chunking.chunk_size > 0
    assert corpus_dir.is_dir()
