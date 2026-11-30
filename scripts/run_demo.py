"""Run a prepared 24-case demo through the generic runtime, judge and optimizer."""

from __future__ import annotations

import argparse
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.prepare_demos import DEMO_CONFIGS, REPO_ROOT
from src.db import Database
from src.eval_gen import EvalSet
from src.generator import AgentSpec
from src.ingest import ingest_folder
from src.llm_client import LLMClient, LLMConfig
from src.optimizer import OptimizerConfig, OptimizerResult, optimize_agent
from src.profiler import CorpusProfile
from src.reporter import write_optimizer_artifacts
from src.retriever import HybridRetriever
from src.workbench import evaluate_agent_spec


def snapshot_llm_usage(llm: Any) -> dict[str, int]:
    """Copy the gateway's aggregate usage property into the run manifest."""

    return dict(llm.usage)


def load_demo_inputs(
    demo_id: str,
    artifact_root: str | Path,
) -> tuple[dict[str, Any], CorpusProfile, EvalSet, AgentSpec, Path]:
    """Load and validate the immutable compiler-preparation artifacts."""

    if demo_id not in DEMO_CONFIGS:
        raise ValueError(
            f"Unknown demo '{demo_id}'. Choose from: {', '.join(sorted(DEMO_CONFIGS))}"
        )

    demo_dir = Path(artifact_root).expanduser().resolve() / demo_id
    required = (
        "manifest.json",
        "corpus_profile.json",
        "eval_set.json",
        "agent_v0.json",
    )
    missing = [name for name in required if not (demo_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(
            f"Prepared artifacts are missing for '{demo_id}': {', '.join(missing)}. "
            "Run python -m scripts.prepare_demos first."
        )

    manifest = json.loads((demo_dir / "manifest.json").read_text(encoding="utf-8"))
    profile = CorpusProfile.model_validate_json(
        (demo_dir / "corpus_profile.json").read_text(encoding="utf-8")
    )
    eval_set = EvalSet.model_validate_json((demo_dir / "eval_set.json").read_text(encoding="utf-8"))
    agent_spec = AgentSpec.model_validate_json(
        (demo_dir / "agent_v0.json").read_text(encoding="utf-8")
    )

    if len(eval_set.cases) != 24 or not eval_set.generated_before_agent:
        raise ValueError("Prepared evaluation must be the locked 24-case pre-compilation suite.")
    if not agent_spec.compiled_after_evaluation or agent_spec.eval_case_count != 24:
        raise ValueError("Prepared AgentSpec must be compiled after the 24-case evaluation set.")

    corpus_relative, _brief = DEMO_CONFIGS[demo_id]
    corpus_dir = (REPO_ROOT / corpus_relative).resolve()
    if not corpus_dir.is_dir():
        raise FileNotFoundError(f"Source corpus does not exist: {corpus_dir}")
    return manifest, profile, eval_set, agent_spec, corpus_dir


def persist_agent_version(output_dir: str | Path, agent: AgentSpec) -> Path:
    """Save each evaluated agent, including candidates later rejected by regression guard."""

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    agent_path = destination / f"agent_v{agent.version}.json"
    agent_path.write_text(agent.to_json(indent=2) + "\n", encoding="utf-8")
    return agent_path


def build_scorecard(result: OptimizerResult) -> dict[str, Any]:
    """Create comparable baseline, final and per-iteration scorecards."""

    baseline = result.iterations[0]
    return {
        "test_suite_size": result.best_report.test_count,
        "baseline": {
            "agent_version": baseline.agent_version,
            "passed_count": baseline.passed_count,
            "test_count": baseline.test_count,
            "pass_rate": baseline.pass_rate,
            "deterministic_pass_rate": baseline.deterministic_pass_rate,
            "failure_counts": baseline.failure_counts,
            "tokens_used": baseline.total_tokens,
            "average_latency_ms": baseline.average_latency_ms,
        },
        "selected_best": {
            "agent_version": result.best_agent.version,
            "passed_count": result.best_report.passed_count,
            "test_count": result.best_report.test_count,
            "pass_rate": result.best_report.pass_rate,
            "deterministic_pass_rate": result.best_report.deterministic_pass_rate,
            "failure_counts": result.best_report.failure_counts,
            "tokens_used": result.best_report.total_tokens,
            "average_latency_ms": result.best_report.average_latency_ms,
        },
        "iterations": [item.model_dump(mode="json") for item in result.iterations],
        "stopped_reason": result.stopped_reason,
        "total_tokens_including_critic": result.total_tokens,
    }


def run_demo(
    demo_id: str,
    *,
    artifact_root: str | Path = "artifacts/demo_preparation",
    output_root: str | Path = "artifacts/demo_runs",
    max_iterations: int = 3,
    token_budget: int = 180_000,
    dense_enabled: bool = True,
) -> dict[str, Any]:
    """Execute a full baseline/judge/critic-optimizer run and save its audit files."""

    if not 0 <= max_iterations <= 3:
        raise ValueError("max_iterations must be between zero and three")
    manifest, profile, eval_set, initial_agent, corpus_dir = load_demo_inputs(
        demo_id,
        artifact_root,
    )
    demo_output = Path(output_root).expanduser().resolve() / demo_id
    demo_output.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex
    run_dir = demo_output / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    database_path = demo_output / "forgeai_runs.sqlite3"
    started_at_utc = datetime.now(UTC).isoformat()

    config = LLMConfig.from_env()
    provider_model = config.providers[config.provider].model
    with (
        Database(database_path) as database,
        HybridRetriever(dense_enabled=dense_enabled) as retriever,
        LLMClient(config) as llm,
    ):
        selected_run = database.create_run(
            domain_name=demo_id,
            brief=DEMO_CONFIGS[demo_id][1],
            run_id=run_id,
            status="evaluating",
        )
        ingestion = ingest_folder(
            corpus_dir,
            chunk_size=profile.chunking.chunk_size,
            overlap=profile.chunking.overlap,
        )
        if not ingestion.chunks:
            database.update_run(selected_run, status="failed")
            raise ValueError(f"Source corpus '{demo_id}' has no extractable chunks.")

        retriever.add_chunks(ingestion.chunks)
        for document in ingestion.manifest()["documents"]:
            database.add_document(selected_run, document)

        def evaluator(agent: AgentSpec, _iteration: int):
            persist_agent_version(run_dir, agent)
            return evaluate_agent_spec(
                agent,
                eval_set,
                retriever,
                llm,
                documents_root=corpus_dir,
            )

        try:
            result = optimize_agent(
                initial_agent,
                evaluator,
                config=OptimizerConfig(
                    max_iterations=max_iterations,
                    token_budget=token_budget,
                ),
                llm=llm,
                database=database,
                run_id=selected_run,
            )
        except Exception as exc:
            database.update_run(selected_run, status="failed")
            (run_dir / "run_error.json").write_text(
                json.dumps(
                    {
                        "run_id": selected_run,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "timestamp_utc": datetime.now(UTC).isoformat(),
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            raise

        artifact_paths = write_optimizer_artifacts(result, run_dir)
        scorecard = build_scorecard(result)
        (run_dir / "scorecards.json").write_text(
            json.dumps(scorecard, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        audit = {
            "run_id": selected_run,
            "demo_id": demo_id,
            "source_corpus": manifest["source_corpus"],
            "prepared_evaluation_cases": len(eval_set.cases),
            "provider": config.provider,
            "model": provider_model,
            "fallback_provider": config.fallback_provider,
            "started_at_utc": started_at_utc,
            "finished_at_utc": datetime.now(UTC).isoformat(),
            "agent_versions": sorted(path.name for path in run_dir.glob("agent_v*.json")),
            "runtime_status": "completed",
            "best_agent_version": result.best_agent.version,
            "baseline_pass_rate": result.iterations[0].pass_rate,
            "best_pass_rate": result.best_report.pass_rate,
            "optimizer_rounds": len(result.iterations) - 1,
            "stopped_reason": result.stopped_reason,
            "total_tokens": result.total_tokens,
            "llm_usage": snapshot_llm_usage(llm),
            "database_path": database_path.name,
            "artifacts": {name: path.name for name, path in artifact_paths.items()},
        }
        (run_dir / "run_manifest.json").write_text(
            json.dumps(audit, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (run_dir / "sqlite_iteration_summary.json").write_text(
            json.dumps(database.get_iteration_summary(selected_run), indent=2) + "\n",
            encoding="utf-8",
        )
        (run_dir / "sqlite_iteration_diffs.json").write_text(
            json.dumps(database.get_iteration_diffs(selected_run), indent=2) + "\n",
            encoding="utf-8",
        )

    return audit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", choices=sorted(DEMO_CONFIGS), required=True)
    parser.add_argument("--artifact-root", default="artifacts/demo_preparation")
    parser.add_argument("--output", default="artifacts/demo_runs")
    parser.add_argument("--max-iterations", type=int, default=3)
    parser.add_argument("--token-budget", type=int, default=180_000)
    parser.add_argument(
        "--no-dense",
        action="store_true",
        help="Use BM25-only retrieval; avoids downloading the local embedding model.",
    )
    args = parser.parse_args()
    result = run_demo(
        args.demo,
        artifact_root=args.artifact_root,
        output_root=args.output,
        max_iterations=args.max_iterations,
        token_budget=args.token_budget,
        dense_enabled=not args.no_dense,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
