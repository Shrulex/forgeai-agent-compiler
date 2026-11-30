"""Bounded diff-based critic-optimizer with pass-rate Pareto protection (M5)."""

from __future__ import annotations

import difflib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from src.db import Database
from src.generator import AgentSpec
from src.judge import FailureType, JudgeSuiteResult

PatchTarget = Literal[
    "retriever.top_k",
    "system_prompt_blocks.grounding_rules",
    "system_prompt_blocks.scope_boundaries",
    "system_prompt_blocks.tool_rules",
    "system_prompt_blocks.output_format",
]


class CriticLLM(Protocol):
    def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> Any: ...


class OptimizerError(ValueError):
    """Raised when no safe, targeted patch can be constructed."""


class OptimizerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_iterations: int = Field(default=3, ge=0, le=3)
    min_improvement: float = Field(default=0.02, ge=0.02, le=1.0)
    token_budget: int = Field(default=180_000, ge=1)
    top_k_step: int = Field(default=2, ge=1, le=10)


class PatchPlan(BaseModel):
    failure_type: FailureType
    target: PatchTarget
    before_value: str
    after_value: str
    rationale: str
    tokens_used: int = Field(default=0, ge=0)


class ParetoPoint(BaseModel):
    iteration: int
    agent_version: int
    pass_rate: float
    deterministic_pass_rate: float
    total_tokens: int
    average_latency_ms: float


class IterationRecord(BaseModel):
    iteration: int
    agent_version: int
    pass_rate: float
    deterministic_pass_rate: float
    passed_count: int
    test_count: int
    total_tokens: int
    average_latency_ms: float
    accepted: bool
    pareto_best: bool
    failure_counts: dict[str, int]
    failures: list[dict[str, Any]]
    diff_patch: str = ""
    rationale: str = ""


class OptimizerResult(BaseModel):
    best_agent: AgentSpec
    best_report: JudgeSuiteResult
    iterations: list[IterationRecord]
    pareto_frontier: list[ParetoPoint]
    total_tokens: int
    stopped_reason: str


def classify_failures(report: JudgeSuiteResult) -> dict[str, list[dict[str, Any]]]:
    """Group failed cases by the five allowed root-cause categories."""

    grouped: dict[str, list[dict[str, Any]]] = {}
    for result in report.case_results:
        if result.passed or result.failure_type is None:
            continue
        grouped.setdefault(result.failure_type, []).append(
            {
                "case_id": result.case_id,
                "reason": result.details.get("reason", "No failure explanation was recorded."),
                "details": result.details,
            }
        )
    return grouped


def choose_failure_type(report: JudgeSuiteResult) -> FailureType:
    failures = classify_failures(report)
    if not failures:
        raise OptimizerError("No failed cases are available for critic analysis")
    priority: tuple[FailureType, ...] = (
        "retrieval_miss",
        "hallucination",
        "wrong_refusal",
        "tool_misuse",
        "format_defect",
    )
    return max(priority, key=lambda item: len(failures.get(item, [])))


def build_targeted_patch(
    spec: AgentSpec,
    failure_type: FailureType,
    *,
    failures: Sequence[Mapping[str, Any]] = (),
    llm: CriticLLM | None = None,
    top_k_step: int = 2,
) -> PatchPlan:
    """Select one retrieval field or one XML block and propose one bounded edit."""

    if failure_type == "retrieval_miss":
        before = spec.retriever.top_k
        after = min(50, before + top_k_step)
        if after == before:
            raise OptimizerError("retriever.top_k is already at its maximum of 50")
        return PatchPlan(
            failure_type=failure_type,
            target="retriever.top_k",
            before_value=str(before),
            after_value=str(after),
            rationale="Increase retrieval depth to reduce missed source chunks.",
        )

    block_for_failure: dict[FailureType, PatchTarget] = {
        "hallucination": "system_prompt_blocks.grounding_rules",
        "wrong_refusal": "system_prompt_blocks.scope_boundaries",
        "tool_misuse": "system_prompt_blocks.tool_rules",
        "format_defect": "system_prompt_blocks.output_format",
    }
    target = block_for_failure[failure_type]
    block_name = target.rsplit(".", 1)[1]
    before = getattr(spec.system_prompt_blocks, block_name)
    default_rule, default_rationale = _default_rule(failure_type)
    rule, rationale, tokens_used = _critic_rule(
        llm,
        failure_type,
        block_name,
        before,
        failures,
        default_rule,
        default_rationale,
    )
    after = f"{before.rstrip()}\n{rule}"
    return PatchPlan(
        failure_type=failure_type,
        target=target,
        before_value=before,
        after_value=after,
        rationale=rationale,
        tokens_used=tokens_used,
    )


def apply_targeted_patch(spec: AgentSpec, patch: PatchPlan) -> AgentSpec:
    """Apply one block/field patch, rebuild XML, and increment the agent version."""

    if patch.target == "retriever.top_k":
        new_retriever = spec.retriever.model_copy(update={"top_k": int(patch.after_value)})
        return spec.model_copy(
            update={
                "version": spec.version + 1,
                "retriever": new_retriever,
            }
        )

    block_name = patch.target.rsplit(".", 1)[1]
    new_blocks = spec.system_prompt_blocks.model_copy(update={block_name: patch.after_value})
    updates: dict[str, Any] = {
        "version": spec.version + 1,
        "system_prompt_blocks": new_blocks,
        "system_prompt": new_blocks.render_xml(),
    }
    if patch.failure_type == "hallucination":
        updates["temperature"] = 0.0
    return spec.model_copy(update=updates)


def unified_spec_diff(before: AgentSpec, after: AgentSpec) -> str:
    """Return a stable unified diff of two JSON agent versions."""

    left = json.dumps(before.model_dump(mode="json"), indent=2, sort_keys=True).splitlines(
        keepends=True
    )
    right = json.dumps(after.model_dump(mode="json"), indent=2, sort_keys=True).splitlines(
        keepends=True
    )
    return "".join(
        difflib.unified_diff(
            left,
            right,
            fromfile=f"agent_v{before.version}.json",
            tofile=f"agent_v{after.version}.json",
        )
    )


def optimize_agent(
    initial_spec: AgentSpec,
    evaluator: Callable[[AgentSpec, int], JudgeSuiteResult],
    *,
    config: OptimizerConfig | None = None,
    llm: CriticLLM | None = None,
    database: Database | None = None,
    run_id: str | None = None,
) -> OptimizerResult:
    """Evaluate Iteration 0, patch surgically, and reject pass-rate regressions.

    The callback evaluates a complete fixed EvalSet for each agent version. The
    EvalSet itself is not regenerated or changed between iterations.
    """

    selected_config = config or OptimizerConfig()
    if database is not None and not run_id:
        raise ValueError("run_id is required when database persistence is enabled")

    best_spec = initial_spec
    best_report = evaluator(best_spec, 0)
    total_tokens = best_report.total_tokens
    history: list[IterationRecord] = [
        _record_from_report(
            0,
            best_spec,
            best_report,
            accepted=True,
            pareto_best=True,
        )
    ]
    frontier = [_pareto_point(0, best_spec, best_report)]
    _persist_results(database, run_id, 0, best_report)
    stopped_reason = "maximum_iterations"

    for iteration in range(1, selected_config.max_iterations + 1):
        if best_report.pass_rate >= 1.0:
            stopped_reason = "all_cases_passed"
            break
        if total_tokens >= selected_config.token_budget:
            stopped_reason = "token_budget_reached"
            break

        failed_groups = classify_failures(best_report)
        if not failed_groups:
            stopped_reason = "no_classified_failures"
            break
        failure_type = choose_failure_type(best_report)
        failures = failed_groups[failure_type]
        patch = build_targeted_patch(
            best_spec,
            failure_type,
            failures=failures,
            llm=llm,
            top_k_step=selected_config.top_k_step,
        )
        total_tokens += patch.tokens_used
        if total_tokens >= selected_config.token_budget:
            stopped_reason = "token_budget_reached"
            break
        candidate = apply_targeted_patch(best_spec, patch)
        diff_patch = unified_spec_diff(best_spec, candidate)
        candidate_report = evaluator(candidate, iteration)
        total_tokens += candidate_report.total_tokens

        accepted = candidate_report.pass_rate >= best_report.pass_rate
        candidate_point = _pareto_point(
            iteration,
            candidate,
            candidate_report,
            total_tokens=total_tokens,
        )
        pareto_best = accepted and not any(_dominates(point, candidate_point) for point in frontier)
        if pareto_best:
            frontier = [point for point in frontier if not _dominates(candidate_point, point)]
            frontier.append(candidate_point)

        record = _record_from_report(
            iteration,
            candidate,
            candidate_report,
            accepted=accepted,
            pareto_best=pareto_best,
            diff_patch=diff_patch,
            rationale=patch.rationale,
            total_tokens=candidate_report.total_tokens + patch.tokens_used,
        )
        history.append(record)
        _persist_results(database, run_id, iteration, candidate_report)
        if database is not None and run_id is not None:
            database.add_iteration_diff(
                run_id,
                iteration,
                failure_type,
                diff_patch,
                rationale=patch.rationale,
                accepted=accepted,
                score_before=best_report.pass_rate,
                score_after=candidate_report.pass_rate,
            )

        if not accepted:
            stopped_reason = "pareto_regression_rejected"
            break

        improvement = candidate_report.pass_rate - best_report.pass_rate
        if pareto_best:
            best_spec = candidate
            best_report = candidate_report
        if total_tokens >= selected_config.token_budget:
            stopped_reason = "token_budget_reached"
            break
        if improvement < selected_config.min_improvement:
            stopped_reason = "pass_rate_improvement_below_threshold"
            break

    if database is not None and run_id is not None:
        database.update_run(
            run_id,
            status="optimized",
            best_score=best_report.pass_rate,
            best_version=f"agent_v{best_spec.version}",
            total_tokens=total_tokens,
        )
    return OptimizerResult(
        best_agent=best_spec,
        best_report=best_report,
        iterations=history,
        pareto_frontier=frontier,
        total_tokens=total_tokens,
        stopped_reason=stopped_reason,
    )


def _default_rule(failure_type: FailureType) -> tuple[str, str]:
    defaults: dict[FailureType, tuple[str, str]] = {
        "hallucination": (
            "Before answering, verify that each material claim is entailed by retrieved "
            "evidence or an executed enabled tool. If evidence is missing, return UNSUPPORTED.",
            (
                "Strengthen evidence entailment and remove unsupported claims; "
                "set temperature to zero."
            ),
        ),
        "wrong_refusal": (
            "When retrieved evidence directly supports a request within the declared scope, "
            "answer it with citations instead of refusing.",
            "Clarify that supported in-scope questions must be answered.",
        ),
        "tool_misuse": (
            "Call only tools explicitly listed for this agent, only when required by the task, "
            "and only with arguments matching the registered schema.",
            "Reinforce the generated agent's narrow tool allow-list.",
        ),
        "format_defect": (
            "Return exactly one JSON object with status, answer, citations, and tool_calls; "
            "do not include markdown or explanatory text outside the JSON object.",
            "Reinforce the runtime's strict structured-output contract.",
        ),
        "retrieval_miss": (
            "Increase retrieval depth for source discovery.",
            "Increase top_k while keeping the configured hybrid retriever.",
        ),
    }
    return defaults[failure_type]


def _critic_rule(
    llm: CriticLLM | None,
    failure_type: FailureType,
    block_name: str,
    current_block: str,
    failures: Sequence[Mapping[str, Any]],
    default_rule: str,
    default_rationale: str,
) -> tuple[str, str, int]:
    if llm is None:
        return default_rule, default_rationale, 0
    tokens_used = 0
    payload = {
        "failure_type": failure_type,
        "target_block": block_name,
        "current_block": current_block,
        "failed_cases": [
            {"case_id": item.get("case_id"), "reason": item.get("reason")} for item in failures[:8]
        ],
        "instruction": (
            "Propose exactly one short, actionable rule to append to the specified block. "
            "Do not rewrite the block, alter other prompt sections, enable tools, or expand "
            "the supported domain. Return JSON only: "
            '{"rule":"...","rationale":"..."}.'
        ),
    }
    try:
        response = llm.generate(
            [
                {
                    "role": "system",
                    "content": (
                        "You are a conservative prompt critic. "
                        + "Follow the target block exactly."
                    ),
                },
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=0.0,
            max_tokens=240,
        )
        tokens_used = max(0, int(getattr(response, "total_tokens", 0) or 0))
        content = str(getattr(response, "content", ""))
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if match:
            value = json.loads(match.group(0))
            rule = str(value.get("rule", "")).strip()
            rationale = str(value.get("rationale", "")).strip()
            if 20 <= len(rule) <= 360 and not re.search(r"<\s*/?\s*[a-z][^>]*>", rule):
                return rule, rationale[:400] or default_rationale, tokens_used
    except Exception:
        pass
    return default_rule, default_rationale, tokens_used


def _record_from_report(
    iteration: int,
    spec: AgentSpec,
    report: JudgeSuiteResult,
    *,
    accepted: bool,
    pareto_best: bool,
    diff_patch: str = "",
    rationale: str = "",
    total_tokens: int | None = None,
) -> IterationRecord:
    failures = [
        {
            "case_id": result.case_id,
            "failure_type": result.failure_type,
            "reason": result.details.get("reason", ""),
            "details": result.details,
        }
        for result in report.case_results
        if not result.passed
    ]
    return IterationRecord(
        iteration=iteration,
        agent_version=spec.version,
        pass_rate=report.pass_rate,
        deterministic_pass_rate=report.deterministic_pass_rate,
        passed_count=report.passed_count,
        test_count=report.test_count,
        total_tokens=report.total_tokens if total_tokens is None else total_tokens,
        average_latency_ms=report.average_latency_ms,
        accepted=accepted,
        pareto_best=pareto_best,
        failure_counts=report.failure_counts,
        failures=failures,
        diff_patch=diff_patch,
        rationale=rationale,
    )


def _pareto_point(
    iteration: int,
    spec: AgentSpec,
    report: JudgeSuiteResult,
    *,
    total_tokens: int | None = None,
) -> ParetoPoint:
    return ParetoPoint(
        iteration=iteration,
        agent_version=spec.version,
        pass_rate=report.pass_rate,
        deterministic_pass_rate=report.deterministic_pass_rate,
        total_tokens=report.total_tokens if total_tokens is None else total_tokens,
        average_latency_ms=report.average_latency_ms,
    )


def _dominates(left: ParetoPoint, right: ParetoPoint) -> bool:
    no_worse = (
        left.pass_rate >= right.pass_rate
        and left.deterministic_pass_rate >= right.deterministic_pass_rate
        and left.total_tokens <= right.total_tokens
        and left.average_latency_ms <= right.average_latency_ms
    )
    strictly_better = (
        left.pass_rate > right.pass_rate
        or left.deterministic_pass_rate > right.deterministic_pass_rate
        or left.total_tokens < right.total_tokens
        or left.average_latency_ms < right.average_latency_ms
    )
    return no_worse and strictly_better


def _persist_results(
    database: Database | None,
    run_id: str | None,
    iteration: int,
    report: JudgeSuiteResult,
) -> None:
    if database is None or run_id is None:
        return
    database.add_test_results(
        run_id,
        iteration,
        [
            {
                "case_id": result.case_id,
                "passed": result.passed,
                "failure_type": result.failure_type,
                "latency_ms": result.latency_ms,
                "details": {
                    **result.details,
                    "deterministic_passed": result.deterministic_passed,
                    "citation_score": result.citation_score,
                    "fact_results": [item.model_dump(mode="json") for item in result.fact_results],
                    "tokens_used": result.tokens_used,
                },
            }
            for result in report.case_results
        ],
    )
