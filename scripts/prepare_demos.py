"""Prepare auditable, provider-independent compiler artifacts for each demo corpus."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.eval_gen import generate_eval_set
from src.generator import compile_agent_spec
from src.groundability import apply_groundability, check_groundability
from src.ingest import ingest_folder
from src.intake import conduct_intake
from src.profiler import profile_folder

REPO_ROOT = Path(__file__).resolve().parents[1]

DEMO_CONFIGS: dict[str, tuple[str, str]] = {
    "policy": (
        "examples/demo_policy",
        "Answer employee questions from the supplied policies and cite evidence.",
    ),
    "inventory": (
        "examples/demo_inventory",
        "Answer supported stock and price questions from the inventory table.",
    ),
    "logistics": (
        "examples/demo_logistics",
        "Answer dispatch and fleet-safety questions with source citations.",
    ),
    "unseen_municipal": (
        "demos/demo_3_unseen/docs",
        "Answer questions about fictional parking permits, fees, loading limits and appeals.",
    ),
}


def prepare_demo(demo_id: str, output_root: str | Path) -> dict[str, Any]:
    """Compile profile, requirements, coverage, 24 tests and an AgentSpec for one corpus."""

    if demo_id not in DEMO_CONFIGS:
        available_demos = ", ".join(sorted(DEMO_CONFIGS))
        raise ValueError(f"Unknown demo '{demo_id}'. Available demos: {available_demos}")
    relative_corpus, brief = DEMO_CONFIGS[demo_id]
    corpus_dir = (REPO_ROOT / relative_corpus).resolve()
    if not corpus_dir.is_dir():
        raise FileNotFoundError(f"Demo corpus does not exist: {corpus_dir}")

    destination = Path(output_root).expanduser().resolve() / demo_id
    destination.mkdir(parents=True, exist_ok=True)
    ingestion = ingest_folder(corpus_dir)
    if not ingestion.chunks:
        raise ValueError(f"Demo corpus '{demo_id}' contains no extractable chunks")

    profile = profile_folder(corpus_dir, ingestion=ingestion)
    intake = conduct_intake(brief, profile, auto_answer=True)
    requirements = intake.requirements
    if demo_id in {"inventory"}:
        requirements = requirements.model_copy(
            update={
                "supported_scope": list(
                    dict.fromkeys(
                        [
                            *requirements.supported_scope,
                            "multi_document_synthesis",
                            "CSV lookup",
                            "numeric calculations",
                        ]
                    )
                ),
                "requested_tools": list(profile.recommended_tools),
            }
        )
    elif demo_id == "unseen_municipal":
        requirements = requirements.model_copy(
            update={
                "supported_scope": list(
                    dict.fromkeys(
                        [*requirements.supported_scope, "multi_document_synthesis"]
                    )
                )
            }
        )
    coverage = check_groundability(requirements, profile, ingestion)
    requirements = apply_groundability(requirements, coverage)
    eval_set = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=coverage,
        output_path=destination / "eval_set.json",
    )
    agent_spec = compile_agent_spec(
        requirements,
        profile,
        coverage,
        eval_set,
        output_path=destination / "agent_v0.json",
    )

    profile_payload = profile.model_dump(mode="json")
    # Keep generated evidence portable across machines and CI workspaces.
    profile_payload["root"] = relative_corpus
    payloads = {
        "corpus_profile.json": profile_payload,
        "requirements.json": requirements.model_dump(mode="json"),
        "intake_questions.json": [
            question.model_dump(mode="json") for question in intake.questions
        ],
        "groundability.json": coverage.model_dump(mode="json"),
    }
    for file_name, payload in payloads.items():
        (destination / file_name).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    manifest = {
        "demo_id": demo_id,
        "source_corpus": relative_corpus,
        "source_file_count": ingestion.file_count,
        "chunk_count": ingestion.chunk_count,
        "evaluation_case_count": len(eval_set.cases),
        "evaluation_categories": eval_set.category_counts,
        "enabled_tools": [tool.name for tool in agent_spec.enabled_tools],
        "agent_version": agent_spec.version,
        "evaluation_runtime_status": "not_run",
        "note": (
            "These are deterministic preparation artifacts. They do not claim live model "
            "responses, judge scores, optimization results, or hosted deployment evidence."
        ),
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def prepare_all_demos(output_root: str | Path) -> list[dict[str, Any]]:
    return [prepare_demo(demo_id, output_root) for demo_id in DEMO_CONFIGS]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default="artifacts/demo_preparation",
        help="directory for generated compiler artifacts",
    )
    parser.add_argument(
        "--demo",
        choices=sorted(DEMO_CONFIGS),
        help="prepare one corpus; default prepares all three",
    )
    args = parser.parse_args()
    if args.demo:
        manifests = [prepare_demo(args.demo, args.output)]
    else:
        manifests = prepare_all_demos(args.output)
    print(json.dumps(manifests, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
