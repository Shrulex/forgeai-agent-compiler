"""M5 hybrid judge, bounded optimizer, SQLite and report acceptance tests."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from src.db import Database
from src.eval_gen import EvalCase
from src.generator import (
    AgentSpec,
    ChunkingConfig,
    OutputContract,
    PromptBlocks,
    RetrieverConfig,
)
from src.ingest import DocumentChunk
from src.judge import (
    HybridJudge,
    JudgeResult,
    JudgeSuiteResult,
)
from src.optimizer import (
    OptimizerConfig,
    apply_targeted_patch,
    build_targeted_patch,
    classify_failures,
    optimize_agent,
)
from src.reporter import write_optimizer_artifacts
from src.runtime import AgentCitation, AgentResponse, ToolExecution


class FakeJudgeLLM:
    def __init__(self, verdicts: list[str]) -> None:
        self.verdicts = list(verdicts)
        self.calls: list[list[dict[str, Any]]] = []

    def generate(self, messages: list[dict[str, Any]], **kwargs: Any) -> Any:
        self.calls.append(messages)
        verdict = self.verdicts.pop(0)
        return SimpleNamespace(
            content=json.dumps({"verdict": verdict, "reason": "fixture"}),
            total_tokens=7,
        )


def _case(
    *,
    expected_status: str = "ANSWERED",
    expected_tool: str | None = None,
    expected_tool_arguments: dict[str, Any] | None = None,
) -> EvalCase:
    if expected_status == "UNSUPPORTED":
        return EvalCase(
            id="TC-REFUSE",
            category="near_miss_refusal",
            question="What is next year's external leave policy update?",
            expected_status="UNSUPPORTED",
        )
    return EvalCase(
        id="TC-FACT",
        category="tool_triggering" if expected_tool else "single_doc_factual",
        question="What does the employee leave policy state?",
        expected_status="ANSWERED",
        expected_sources=["doc-1"],
        expected_facts=[
            "Annual leave requires manager approval.",
            "Employees submit requests through the HR portal.",
        ],
        expected_tool=expected_tool,
        expected_tool_arguments=expected_tool_arguments or {},
        source_chunk_ids=["chunk-1"],
    )


def _response(
    *,
    status: str = "ANSWERED",
    answer: str = (
        "Annual leave requires manager approval. Employees submit requests through the HR portal."
    ),
    quote: str = "Annual leave requires manager approval.",
    doc_id: str = "doc-1",
    retrieved: list[str] | None = None,
    tools: list[dict[str, Any]] | None = None,
) -> AgentResponse:
    return AgentResponse(
        status=status,
        answer=answer,
        citations=[AgentCitation(doc_id=doc_id, quote=quote)] if quote else [],
        tool_results=[
            ToolExecution(
                name=item["name"],
                arguments=item.get("arguments", {}),
                result=item.get("result"),
            )
            for item in (tools or [])
        ],
        retrieved_chunk_ids=retrieved if retrieved is not None else ["chunk-1"],
        latency_ms=12.0,
        provider="fake",
        model="judge-fixture",
        prompt_tokens=4,
        completion_tokens=3,
        total_tokens=7,
    )


def _chunk() -> DocumentChunk:
    return DocumentChunk(
        chunk_id="chunk-1",
        doc_id="doc-1",
        source_path="policy.txt",
        text=(
            "Annual leave requires manager approval. "
            "Employees submit requests through the HR portal."
        ),
        chunk_index=0,
        metadata={"file_type": "txt"},
    )


def _spec() -> AgentSpec:
    blocks = PromptBlocks(
        identity="You are a document-grounded policy assistant.",
        scope_boundaries="Answer only within the supported document scope.",
        grounding_rules="Cite exact evidence for every factual claim.",
        tool_rules="Use only tools enabled by the agent specification.",
        refusal_protocol="Return UNSUPPORTED when evidence is missing.",
        output_format="Return one structured JSON object.",
    )
    return AgentSpec(
        version=0,
        agent_role="Policy assistant",
        system_prompt_blocks=blocks,
        system_prompt=blocks.render_xml(),
        chunking=ChunkingConfig(strategy="narrative", size=512, overlap=76),
        retriever=RetrieverConfig(mode="hybrid", top_k=5),
        enabled_tools=[],
        tool_justifications={},
        output_contract=OutputContract(),
        eval_set_version="1.0",
        eval_case_count=24,
        compiled_after_evaluation=True,
    )


def _report(
    passed: int,
    *,
    total: int = 4,
    failure_type: str = "hallucination",
    tokens: int = 12,
    latency: float = 10.0,
) -> JudgeSuiteResult:
    results = []
    for index in range(total):
        is_passed = index < passed
        results.append(
            JudgeResult(
                case_id=f"TC-{index + 1:03d}",
                passed=is_passed,
                deterministic_passed=is_passed or failure_type == "hallucination",
                failure_type=None if is_passed else failure_type,
                expected_status="ANSWERED",
                actual_status="ANSWERED",
                latency_ms=latency,
                tokens_used=tokens // total,
                details={} if is_passed else {"reason": f"Fixture {failure_type} failure."},
            )
        )
    failed = total - passed
    deterministic_passed = passed + (failed if failure_type == "hallucination" else 0)
    return JudgeSuiteResult(
        case_results=results,
        test_count=total,
        passed_count=passed,
        failed_count=failed,
        pass_rate=passed / total,
        deterministic_passed_count=deterministic_passed,
        deterministic_pass_rate=deterministic_passed / total,
        failure_counts={failure_type: failed} if failed else {},
        total_tokens=tokens,
        average_latency_ms=latency,
    )


def test_hybrid_judge_swaps_each_atomic_fact_order_and_requires_both_yes() -> None:
    llm = FakeJudgeLLM(["YES", "YES", "YES", "YES"])
    result = HybridJudge(llm).judge_case(
        _case(),
        _response(),
        context_chunks=[_chunk()],
    )

    assert result.passed is True
    assert len(result.fact_results) == 2
    assert len(llm.calls) == 4
    first_a = json.loads(llm.calls[0][1]["content"])
    first_b = json.loads(llm.calls[1][1]["content"])
    assert first_a["order"] == "answer_then_claim"
    assert first_b["order"] == "claim_then_answer"
    assert first_a["content"].startswith("CANDIDATE ANSWER:")
    assert first_b["content"].startswith("EXPECTED ATOMIC FACT:")
    assert result.tokens_used == 35


def test_hybrid_judge_marks_fact_failed_when_swapped_orders_disagree() -> None:
    llm = FakeJudgeLLM(["YES", "NO", "YES", "YES"])
    result = HybridJudge(llm).judge_case(
        _case(),
        _response(),
        context_chunks=[_chunk()],
    )

    assert result.passed is False
    assert result.failure_type == "hallucination"
    assert result.fact_results[0].order_a == "YES"
    assert result.fact_results[0].order_b == "NO"


def test_hybrid_judge_verifies_unsupported_without_calling_llm() -> None:
    llm = FakeJudgeLLM([])
    result = HybridJudge(llm).judge_case(
        _case(expected_status="UNSUPPORTED"),
        _response(
            status="UNSUPPORTED",
            answer="The documents do not support this request.",
            quote="",
        ),
    )

    assert result.passed is True
    assert result.deterministic_passed is True
    assert result.failure_type is None
    assert llm.calls == []


def test_hybrid_judge_classifies_wrong_refusal_retrieval_and_format_failures() -> None:
    judge = HybridJudge()
    wrong_refusal = judge.judge_case(
        _case(),
        _response(status="UNSUPPORTED", answer="Not supported.", quote=""),
    )
    retrieval_miss = judge.judge_case(
        _case(),
        _response(retrieved=[]),
        context_chunks=[_chunk()],
    )
    format_defect = judge.judge_case(_case(), {"status": "ANSWERED"})

    assert wrong_refusal.failure_type == "wrong_refusal"
    assert retrieval_miss.failure_type == "retrieval_miss"
    assert format_defect.failure_type == "format_defect"


def test_hybrid_judge_classifies_bad_citation_and_unexpected_tool() -> None:
    judge = HybridJudge()
    bad_citation = judge.judge_case(
        _case(),
        _response(quote="A different policy says automatic approval."),
        context_chunks=[_chunk()],
    )
    unexpected_tool = judge.judge_case(
        _case(),
        _response(tools=[{"name": "calculator", "arguments": {"expression": "2+2"}}]),
        context_chunks=[_chunk()],
    )

    assert bad_citation.failure_type == "hallucination"
    assert unexpected_tool.failure_type == "tool_misuse"


def test_hybrid_judge_checks_expected_tool_execution_name_and_count() -> None:
    case = _case(
        expected_tool="calculator",
        expected_tool_arguments={"expression": "2 + 2"},
    )
    correct = _response(
        tools=[
            {
                "name": "calculator",
                "arguments": {"expression": "2 + 2"},
                "result": 4,
            }
        ]
    )
    incorrect = _response(tools=[{"name": "csv_lookup"}])
    llm = FakeJudgeLLM(["YES", "YES", "YES", "YES"])

    passed = HybridJudge(llm).judge_case(case, correct, context_chunks=[_chunk()])
    failed = HybridJudge().judge_case(case, incorrect, context_chunks=[_chunk()])

    assert passed.passed is True
    assert failed.failure_type == "tool_misuse"


def test_hybrid_judge_rejects_wrong_tool_arguments() -> None:
    case = _case(
        expected_tool="calculator",
        expected_tool_arguments={"expression": "2 + 2"},
    )
    response = _response(
        tools=[
            {
                "name": "calculator",
                "arguments": {"expression": "100 + 100"},
                "result": 200,
            }
        ]
    )

    result = HybridJudge().judge_case(case, response, context_chunks=[_chunk()])

    assert result.passed is False
    assert result.failure_type == "tool_misuse"
    assert "arguments" in result.details["reason"]


def test_failure_classifier_groups_only_failed_test_results() -> None:
    report = _report(2, total=4, failure_type="retrieval_miss")
    grouped = classify_failures(report)

    assert len(grouped["retrieval_miss"]) == 2
    assert {item["case_id"] for item in grouped["retrieval_miss"]} == {
        "TC-003",
        "TC-004",
    }


def test_targeted_prompt_patch_changes_only_selected_block() -> None:
    spec = _spec()
    patch = build_targeted_patch(spec, "hallucination")
    candidate = apply_targeted_patch(spec, patch)

    assert candidate.version == 1
    candidate_grounding_rules = candidate.system_prompt_blocks.grounding_rules
    original_grounding_rules = spec.system_prompt_blocks.grounding_rules
    assert candidate_grounding_rules != original_grounding_rules
    assert candidate.system_prompt_blocks.tool_rules == spec.system_prompt_blocks.tool_rules
    assert (
        candidate.system_prompt_blocks.scope_boundaries
        == spec.system_prompt_blocks.scope_boundaries
    )
    assert candidate.temperature == 0.0
    assert candidate.system_prompt == candidate.system_prompt_blocks.render_xml()


def test_retrieval_patch_changes_top_k_without_editing_prompt_blocks() -> None:
    spec = _spec()
    patch = build_targeted_patch(spec, "retrieval_miss", top_k_step=3)
    candidate = apply_targeted_patch(spec, patch)

    assert patch.target == "retriever.top_k"
    assert candidate.retriever.top_k == spec.retriever.top_k + 3
    assert candidate.system_prompt_blocks == spec.system_prompt_blocks


def test_optimizer_default_token_budget_covers_a_full_baseline_suite() -> None:
    assert OptimizerConfig().token_budget == 180_000


def test_optimizer_rejects_aggregate_pass_rate_regression() -> None:
    reports = [_report(2), _report(1)]
    result = optimize_agent(
        _spec(),
        lambda _agent, iteration: reports[iteration],
        config=OptimizerConfig(max_iterations=3),
    )

    assert result.best_agent.version == 0
    assert result.best_report.pass_rate == 0.5
    assert result.iterations[1].accepted is False
    assert result.stopped_reason == "pareto_regression_rejected"
    assert result.iterations[1].diff_patch.startswith("--- agent_v0.json")


def test_optimizer_never_exceeds_three_candidate_rounds() -> None:
    calls: list[int] = []

    def evaluator(_agent: AgentSpec, iteration: int) -> JudgeSuiteResult:
        calls.append(iteration)
        return _report(10 + iteration, total=20, tokens=20 + iteration)

    result = optimize_agent(
        _spec(),
        evaluator,
        config=OptimizerConfig(max_iterations=3, token_budget=100_000),
    )

    assert calls == [0, 1, 2, 3]
    assert len(result.iterations) == 4
    assert result.best_agent.version == 3
    assert result.iterations[-1].iteration == 3


def test_optimizer_stops_when_pass_rate_gain_is_below_two_percent() -> None:
    reports = [_report(2, total=4), _report(2, total=4)]
    result = optimize_agent(
        _spec(),
        lambda _agent, iteration: reports[iteration],
        config=OptimizerConfig(max_iterations=3),
    )

    assert len(result.iterations) == 2
    assert result.stopped_reason == "pass_rate_improvement_below_threshold"


def test_optimizer_counts_critic_tokens_toward_budget() -> None:
    class CriticWithTokens:
        def generate(self, messages: list[dict[str, Any]], **kwargs: Any) -> Any:
            return SimpleNamespace(
                content=json.dumps(
                    {
                        "rule": "Require a direct source quote for every factual claim.",
                        "rationale": "Reduce unsupported assertions.",
                    }
                ),
                total_tokens=25,
            )

    reports = [_report(2), _report(3)]
    result = optimize_agent(
        _spec(),
        lambda _agent, iteration: reports[iteration],
        config=OptimizerConfig(max_iterations=3, token_budget=20),
        llm=CriticWithTokens(),
    )

    assert result.stopped_reason == "token_budget_reached"
    assert result.total_tokens == reports[0].total_tokens + 25
    assert len(result.iterations) == 1


def test_optimizer_persists_results_and_diffs_to_sqlite(tmp_path: Path) -> None:
    with Database(tmp_path / "optimizer.sqlite") as database:
        run_id = database.create_run(
            "Policy agent",
            "Document-grounded assistant",
            run_id="m5-regression",
            status="optimizing",
        )
        reports = [_report(2), _report(3)]
        result = optimize_agent(
            _spec(),
            lambda _agent, iteration: reports[iteration],
            config=OptimizerConfig(max_iterations=1),
            database=database,
            run_id=run_id,
        )

        assert len(database.get_iteration_summary(run_id)) == 2
        diffs = database.get_iteration_diffs(run_id)
        assert len(diffs) == 1
        assert diffs[0]["accepted"] == 1
        assert result.best_report.pass_rate == 0.75
        assert database.get_run(run_id)["status"] == "optimized"


def test_reporter_writes_best_agent_iteration_log_and_root_cause_report(
    tmp_path: Path,
) -> None:
    result = optimize_agent(
        _spec(),
        lambda _agent, _iteration: _report(2),
        config=OptimizerConfig(max_iterations=1),
    )
    paths = write_optimizer_artifacts(result, tmp_path / "artifacts")

    assert all(path.is_file() for path in paths.values())
    logs = json.loads(paths["iteration_logs"].read_text(encoding="utf-8"))
    best = json.loads(paths["agent_best"].read_text(encoding="utf-8"))
    report_text = paths["final_report"].read_text(encoding="utf-8")
    assert logs["best_agent_version"] == best["version"]
    assert "Remaining unresolved test cases" in report_text
    assert "TC-003" in report_text
