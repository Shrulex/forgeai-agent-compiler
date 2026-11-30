"""Honest, machine-readable optimization artifacts and final failure report (M5)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.optimizer import OptimizerResult


def build_iteration_log(result: OptimizerResult) -> dict[str, Any]:
    """Serialize Iteration 0 through the last attempted optimization round."""

    return {
        "iterations": [iteration.model_dump(mode="json") for iteration in result.iterations],
        "pareto_frontier": [point.model_dump(mode="json") for point in result.pareto_frontier],
        "best_agent_version": result.best_agent.version,
        "best_pass_rate": result.best_report.pass_rate,
        "total_tokens": result.total_tokens,
        "stopped_reason": result.stopped_reason,
    }


def build_final_report(result: OptimizerResult) -> str:
    """Create a candid report with a root-cause entry for every unresolved case."""

    best = result.best_report
    lines = [
        "# ForgeAI Optimization Report",
        "",
        f"- Best agent: agent_v{result.best_agent.version}.json",
        f"- Best pass rate: {best.passed_count}/{best.test_count} ({best.pass_rate:.1%})",
        f"- Deterministic pass rate: {best.deterministic_pass_rate:.1%}",
        f"- Total judge tokens: {result.total_tokens}",
        f"- Average answer latency: {best.average_latency_ms:.1f} ms",
        f"- Stop reason: {result.stopped_reason}",
        "",
        "## Iteration scorecards",
        "",
        (
            "| Iteration | Agent | Passed | Pass rate | "
            "Deterministic | Accepted | Pareto best | Tokens |"
        ),
        "|---:|---:|---:|---:|---:|---|---|---:|",
    ]
    for item in result.iterations:
        lines.append(
            f"| {item.iteration} | v{item.agent_version} | "
            f"{item.passed_count}/{item.test_count} | {item.pass_rate:.1%} | "
            f"{item.deterministic_pass_rate:.1%} | {item.accepted} | "
            f"{item.pareto_best} | {item.total_tokens} |"
        )

    enabled = [f"- {tool.name} — {tool.justification}" for tool in result.best_agent.enabled_tools]
    lines.extend(
        [
            "",
            "## Tool hygiene",
            "",
            (
                "Only the tools listed below are enabled in the best agent. "
                "Each has a written justification."
            ),
            *(enabled or ["- No tools are enabled."]),
            "",
            "## Applied unified diffs",
            "",
        ]
    )
    diffs = [item for item in result.iterations if item.diff_patch]
    if not diffs:
        lines.append("No prompt or retrieval patches were applied.")
    for item in diffs:
        lines.extend(
            [
                f"### Iteration {item.iteration} — accepted: {item.accepted}",
                "",
                f"Rationale: {item.rationale}",
                "",
                "DIFF BEGIN",
                item.diff_patch.rstrip(),
                "DIFF END",
                "",
            ]
        )

    unresolved = [item for item in best.case_results if not item.passed]
    lines.extend(["## Remaining unresolved test cases", ""])
    if not unresolved:
        lines.append("All evaluation cases passed for the selected best agent.")
    for item in unresolved:
        reason = str(item.details.get("reason", "No detailed root-cause note was recorded."))
        lines.extend(
            [
                f"### {item.case_id} — {item.failure_type or 'unclassified'}",
                "",
                f"Root cause: {reason}",
                "",
                f"Deterministic checks passed: {item.deterministic_passed}.",
                "",
            ]
        )
    lines.extend(
        [
            "## Interpretation",
            "",
            (
                "The best agent is selected using the aggregate pass rate "
                + "with a no-regression gate. "
                + "The Pareto frontier also tracks deterministic pass rate, "
                + "token usage, and latency. "
                + "Unresolved cases are reported explicitly; "
                + "they are not silently removed from the suite."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def write_optimizer_artifacts(
    result: OptimizerResult,
    output_dir: str | Path,
) -> dict[str, Path]:
    """Write iteration_logs.json, agent_best.json and final_report.md."""

    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    iteration_path = destination / "iteration_logs.json"
    agent_path = destination / "agent_best.json"
    report_path = destination / "final_report.md"
    iteration_path.write_text(
        json.dumps(build_iteration_log(result), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    agent_path.write_text(result.best_agent.to_json(indent=2) + "\n", encoding="utf-8")
    report_path.write_text(build_final_report(result), encoding="utf-8")
    return {
        "iteration_logs": iteration_path,
        "agent_best": agent_path,
        "final_report": report_path,
    }
