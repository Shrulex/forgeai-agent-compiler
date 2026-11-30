"""Acceptance tests for two required demos and an unseen third domain."""

from pathlib import Path

import pytest

from src.eval_gen import generate_eval_set
from src.generator import compile_agent_spec
from src.groundability import check_groundability
from src.ingest import ingest_folder
from src.intake import conduct_intake
from src.profiler import profile_folder

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEMO_CASES = [
    (
        REPOSITORY_ROOT / "examples" / "demo_policy",
        "Build a policy assistant that answers employee questions from the supplied policies.",
        {"single_doc_factual": 12, "multi_doc_synthesis": 6, "near_miss_refusal": 6},
        set(),
    ),
    (
        REPOSITORY_ROOT / "examples" / "demo_inventory",
        (
            "Build an inventory assistant that answers stock and price questions from "
            "the provided table and performs supported calculations."
        ),
        {
            "single_doc_factual": 10,
            "multi_doc_synthesis": 4,
            "near_miss_refusal": 6,
            "tool_triggering": 4,
        },
        {"csv_lookup", "calculator"},
    ),
    (
        REPOSITORY_ROOT / "demos" / "demo_3_unseen" / "docs",
        (
            "Build a municipal parking assistant that answers questions about permits, fees, "
            "loading limits and appeal procedures."
        ),
        {"single_doc_factual": 12, "multi_doc_synthesis": 6, "near_miss_refusal": 6},
        set(),
    ),
]


@pytest.mark.parametrize(
    ("corpus_path", "brief", "expected_counts", "expected_tools"),
    DEMO_CASES,
    ids=["demo-1-policy", "demo-2-inventory", "demo-3-unseen-parking"],
)
def test_demo_corpus_generates_evalset_before_compilation(
    tmp_path: Path,
    corpus_path: Path,
    brief: str,
    expected_counts: dict[str, int],
    expected_tools: set[str],
) -> None:
    ingestion = ingest_folder(corpus_path)
    profile = profile_folder(corpus_path, ingestion=ingestion)
    requirements = conduct_intake(brief, profile).requirements
    if expected_tools:
        requirements = requirements.model_copy(
            update={
                "requested_tools": sorted(expected_tools),
                "supported_scope": [
                    *requirements.supported_scope,
                    "CSV lookup",
                    "numeric calculations",
                ],
            }
        )
    guard = check_groundability(requirements, profile, ingestion)

    eval_path = tmp_path / corpus_path.name / "eval_set.json"
    spec_path = tmp_path / corpus_path.name / "agent_v0.json"
    eval_set = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=guard,
        output_path=eval_path,
    )
    spec = compile_agent_spec(
        requirements,
        profile,
        guard,
        eval_set,
        output_path=spec_path,
    )

    assert len(ingestion.documents) >= 1
    assert ingestion.extracted_file_count == len(ingestion.documents)
    expected_pdf_count = {
        "demo_policy": 1,
        "demo_inventory": 2,
        "docs": 0,
    }[corpus_path.name]
    assert profile.file_types.get("pdf", 0) == expected_pdf_count
    assert len(eval_set.cases) == 24
    assert eval_set.generated_before_agent is True
    assert eval_set.category_counts == expected_counts
    assert set(spec.tool_justifications) == expected_tools
    assert spec.eval_case_count == 24
    assert spec.compiled_after_evaluation is True
    assert eval_path.is_file()
    assert spec_path.is_file()
