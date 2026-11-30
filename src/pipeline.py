"""Unattended and interactive compiler orchestration for ForgeAI (Stages 1–9)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from src.db import Database
from src.eval_gen import EvalSet, generate_eval_set
from src.generator import AgentSpec, compile_agent_spec
from src.groundability import GroundabilityReport, apply_groundability, check_groundability
from src.ingest import IngestionResult, ingest_folder
from src.intake import IntakePlan, conduct_intake
from src.llm_client import LLMClient
from src.optimizer import OptimizerConfig, OptimizerResult, optimize_agent
from src.profiler import CorpusProfile, profile_folder
from src.reporter import write_optimizer_artifacts
from src.retriever import HybridRetriever
from src.workbench import evaluate_agent_spec


@dataclass
class PipelineResult:
    """Artifacts and status returned from one complete or compile-only run."""

    run_id: str
    output_dir: Path
    status: str
    ingestion: IngestionResult
    profile: CorpusProfile
    intake: IntakePlan
    groundability: GroundabilityReport
    eval_set: EvalSet
    agent: AgentSpec
    optimization: OptimizerResult | None = None


def compile_project(
    *,
    brief: str,
    documents_dir: str | Path,
    output_dir: str | Path | None = None,
    db_path: str | Path = "data/forgeai.db",
    llm: LLMClient | None = None,
    auto_answer: bool = False,
    answers: dict[str, str] | None = None,
    input_fn: Callable[[str], str] = input,
    dense_enabled: bool = True,
    evaluate: bool = True,
    max_iterations: int = 3,
    run_id: str | None = None,
    progress: Callable[[str], None] | None = None,
) -> PipelineResult:
    """Run profiling, intake, guard, TDD evaluation, synthesis and optional judge/optimizer.

    When evaluate is false, perform a deterministic compile-only pass and record
    explicitly that no model-quality score was measured. Full mode requires an
    inference client and runs the same locked suite for baseline and each candidate.
    """

    def report(message: str) -> None:
        if progress is not None:
            progress(message)

    clean_brief = brief.strip()
    if not clean_brief:
        raise ValueError("brief must not be empty")
    source_root = Path(documents_dir).expanduser().resolve()
    if not source_root.is_dir():
        raise NotADirectoryError(f"Documents folder does not exist: {source_root}")
    if evaluate and llm is None:
        raise ValueError(
            "Full compilation requires an LLM client; use compile-only mode for offline compilation."
        )
    if max_iterations < 0 or max_iterations > 3:
        raise ValueError("max_iterations must be between zero and three")

    selected_run_id = run_id or uuid.uuid4().hex
    destination = (
        Path(output_dir).expanduser().resolve()
        if output_dir is not None
        else Path("runs") / selected_run_id
    )
    destination.mkdir(parents=True, exist_ok=True)

    with Database(db_path) as database:
        database.create_run(clean_brief[:120], clean_brief, run_id=selected_run_id)
        try:
            report("Stage 1/9 · Ingest and profile corpus")
            ingestion = ingest_folder(source_root)
            if not ingestion.chunks:
                raise ValueError("The documents folder has no extractable text chunks")
            profile = profile_folder(source_root, ingestion=ingestion)
            (destination / "ingestion_manifest.json").write_text(
                json.dumps(ingestion.manifest(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            (destination / "corpus_profile.json").write_text(
                profile.to_json() + "\n", encoding="utf-8"
            )
            for document in ingestion.manifest()["documents"]:
                database.add_document(selected_run_id, document)

            report("Stage 2/9 · Conduct corpus-aware requirements intake")
            question_plan = conduct_intake(
                clean_brief,
                profile,
                llm=llm,
                auto_answer=auto_answer,
            )
            selected_answers = dict(answers or {})
            if auto_answer:
                for question in question_plan.questions:
                    defaults = {
                        "tabular_scope": (
                            "Include descriptive lookups and numeric calculations."
                        ),
                        "cross_document": (
                            "Yes, combine evidence across documents when needed."
                        ),
                        "empty_docs": (
                            "Exclude files without extractable text."
                        ),
                    }
                    selected_answers.setdefault(
                        question.id,
                        defaults.get(
                            question.id,
                            "Proceed using only the successfully extracted evidence.",
                        ),
                    )
            else:
                for question in question_plan.questions:
                    if question.id not in selected_answers:
                        selected_answers[question.id] = input_fn(
                            f"{question.question}\n({question.reason})\nAnswer: "
                        )
            intake = conduct_intake(
                clean_brief,
                profile,
                answers=selected_answers,
                auto_answer=True,
            )

            report("Stage 3/9 · Verify requirement groundability")
            groundability = check_groundability(intake.requirements, profile, ingestion)
            requirements = apply_groundability(intake.requirements, groundability)
            (destination / "requirements.json").write_text(
                json.dumps(
                    {
                        **requirements.model_dump(mode="json"),
                        "coverage_matrix": [
                            item.model_dump(mode="json")
                            for item in groundability.coverage_matrix
                        ],
                    },
                    indent=2,
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            (destination / "coverage_matrix.json").write_text(
                groundability.to_json() + "\n", encoding="utf-8"
            )

            report("Stage 4/9 · Generate and lock 24 evaluation cases before agent synthesis")
            eval_set = generate_eval_set(
                ingestion.chunks,
                requirements,
                profile,
                groundability=groundability,
                llm=llm,
                output_path=destination / "eval_set.json",
            )

            report("Stage 5/9 · Compile declarative agent specification")
            agent = compile_agent_spec(
                requirements,
                profile,
                groundability,
                eval_set,
                llm=llm,
                output_path=destination / "agent_v0.json",
            )

            optimizer_result = None
            if evaluate:
                report(
                    "Stages 6–9 · Run generic runtime, hybrid judge, bounded optimizer and reporter"
                )
                with HybridRetriever(dense_enabled=dense_enabled) as retriever:
                    retriever.add_chunks(ingestion.chunks)

                    def evaluator(candidate: AgentSpec, _iteration: int):
                        candidate_path = destination / f"agent_v{candidate.version}.json"
                        candidate_path.write_text(
                            candidate.to_json() + "\\n",
                            encoding="utf-8",
                        )
                        return evaluate_agent_spec(
                            candidate,
                            eval_set,
                            retriever,
                            llm,
                            documents_root=source_root,
                        )

                    optimizer_result = optimize_agent(
                        agent,
                        evaluator,
                        config=OptimizerConfig(max_iterations=max_iterations),
                        llm=llm,
                        database=database,
                        run_id=selected_run_id,
                    )
                write_optimizer_artifacts(optimizer_result, destination)
                for iteration in optimizer_result.iterations:
                    if iteration.agent_version == optimizer_result.best_agent.version:
                        (destination / f"agent_v{iteration.agent_version}.json").write_text(
                            optimizer_result.best_agent.to_json() + "\n",
                            encoding="utf-8",
                        )
                status = "optimized"
                database.update_run(
                    selected_run_id,
                    status=status,
                    best_score=optimizer_result.best_report.pass_rate,
                    best_version=f"agent_v{optimizer_result.best_agent.version}",
                    total_tokens=optimizer_result.total_tokens,
                )
            else:
                report("Stages 6–9 · Skipped model evaluation by explicit request")
                (destination / "final_report.md").write_text(
                    "# ForgeAI Compile-Only Report\n\n"
                    "The corpus was ingested, profiled, checked for groundability, evaluated "
                    "with a locked 24-case suite, and compiled into an agent specification.\n\n"
                    "No agent responses were scored and no optimizer rounds were run. "
                    "No model-quality claim is made because evaluation was disabled.\n",
                    encoding="utf-8",
                )
                status = "compiled_only"
                database.update_run(
                    selected_run_id,
                    status=status,
                    best_version="agent_v0",
                    total_tokens=llm.usage["total_tokens"] if llm else 0,
                )

            summary = {
                "run_id": selected_run_id,
                "status": status,
                "source_documents": len(ingestion.documents),
                "extracted_documents": ingestion.extracted_file_count,
                "chunks": ingestion.chunk_count,
                "evaluation_cases": len(eval_set.cases),
                "evaluation_categories": eval_set.category_counts,
                "agent_version": agent.version,
                "evaluated": optimizer_result is not None,
                "best_pass_rate": (
                    optimizer_result.best_report.pass_rate if optimizer_result else None
                ),
                "optimizer_rounds": (
                    max(0, len(optimizer_result.iterations) - 1) if optimizer_result else 0
                ),
                "artifacts": sorted(
                    path.name for path in destination.iterdir() if path.is_file()
                ),
            }
            (destination / "pipeline_summary.json").write_text(
                json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            return PipelineResult(
                run_id=selected_run_id,
                output_dir=destination,
                status=status,
                ingestion=ingestion,
                profile=profile,
                intake=intake,
                groundability=groundability,
                eval_set=eval_set,
                agent=agent,
                optimization=optimizer_result,
            )
        except Exception:
            database.update_run(selected_run_id, status="failed")
            raise
