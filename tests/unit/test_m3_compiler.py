"""M3 evaluation-set synthesis and agent-spec compiler acceptance tests."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.eval_gen import (
    EvaluationGenerationError,
    _anchor,
    _build_refusal_drafts,
    _facts_by_document,
    generate_eval_set,
)
from src.generator import compile_agent_spec
from src.groundability import check_groundability
from src.ingest import DocumentChunk, ingest_folder
from src.intake import IntakeRequirements
from src.profiler import profile_folder


def _corpus(tmp_path: Path):
    sentences = [
        "The inventory register assigns each spare part a unique stock identifier.",
        "The reserve policy limits hydraulic seal assembly HS-77 to fourteen units.",
        "The procurement procedure requires supplier approval before a purchase order.",
        "The warehouse records the received quantity against the purchase order.",
        "A quality inspection must be completed before spare parts enter storage.",
        "The supplier certificate must match the part identifier in the inventory register.",
        "The reorder threshold is reviewed during the monthly inventory meeting.",
        "The procurement team stores delivery dates with each supplier record.",
        "Damaged material is separated from usable inventory until inspection finishes.",
        "A purchase request includes the required quantity and expected delivery date.",
    ]
    for index in range(3):
        (tmp_path / f"policy_{index}.txt").write_text(
            " ".join(sentences[index:] + sentences[:index]), encoding="utf-8"
        )
    (tmp_path / "inventory.csv").write_text(
        "part_id,quantity,unit_price\nA-100,3,19.5\nA-200,4,21.0\nA-300,5,22.0\nA-400,6,23.0\nA-500,7,24.0\n",
        encoding="utf-8",
    )
    ingestion = ingest_folder(tmp_path)
    profile = profile_folder(tmp_path, ingestion=ingestion)
    requirements = IntakeRequirements(
        brief="Build an inventory and procurement assistant.",
        agent_role="Inventory assistant",
        audience="Procurement analysts",
        supported_scope=[
            "CSV lookup",
            "calculate numeric values",
            "inventory records",
            "multi_document_synthesis",
        ],
        must_answer_topics=["inventory register", "reserve policy"],
        must_refuse_topics=["live external market prices"],
        requested_tools=["csv_lookup", "calculator"],
    )
    groundability = check_groundability(requirements, profile, ingestion)
    return ingestion, profile, requirements, groundability


def test_eval_anchor_extracts_the_subject_after_the_rule_verb() -> None:
    assert (
        _anchor("Employees must use multi-factor authentication for company accounts.")
        == "multi-factor authentication accounts"
    )
    assert (
        _anchor("Passwords must contain at least twelve characters.")
        == "twelve characters"
    )


def test_eval_generator_strips_document_headings_and_synthetic_boilerplate() -> None:
    chunks = [
        DocumentChunk(
            chunk_id="policy-pdf-page-1",
            doc_id="policy-pdf",
            source_path="parking_permits.pdf",
            text=(
                "Harborlight City Parking Permit Schedule "
                "This document describes a fictional municipal parking program created only "
                "for ForgeAI testing. A daily permit for North Quay costs 12 harbor credits. "
                "Resident permits are issued for three marked districts."
            ),
            chunk_index=0,
            metadata={
                "file_type": "pdf",
                "page_heading": "Harborlight City Parking Permit Schedule",
            },
        ),
        DocumentChunk(
            chunk_id="curbside-md-chunk-0",
            doc_id="curbside-md",
            source_path="curbside.md",
            text=(
                "# Harborlight City Curbside and Loading Operations "
                "This document is a fictional operational companion. "
                "Commercial loading is permitted in marked bays between 06:00 and 11:00. "
                "Vehicles may remain in a loading bay for a maximum of 20 minutes."
            ),
            chunk_index=0,
            metadata={
                "file_type": "markdown",
                "section": "Harborlight City Curbside and Loading Operations",
            },
        ),
    ]

    facts = _facts_by_document(chunks)

    assert facts["policy-pdf"][0][0] == "A daily permit for North Quay costs 12 harbor credits."
    assert facts["curbside-md"][0][0] == (
        "Commercial loading is permitted in marked bays between 06:00 and 11:00."
    )
    assert all(
        "fictional" not in fact.casefold() and "synthetic" not in fact.casefold()
        for document_facts in facts.values()
        for fact, _chunk_id in document_facts
    )


def test_refusal_drafts_use_domain_terms_not_internal_requirement_labels(tmp_path: Path) -> None:
    _ingestion, profile, requirements, _groundability = _corpus(tmp_path)
    requirements = requirements.model_copy(
        update={
            "must_refuse_topics": [
                "document_question_answering",
                "multi_document_synthesis",
            ],
            "must_answer_topics": ["inventory records"],
        }
    )

    drafts = _build_refusal_drafts(requirements, profile, None, 6)

    questions = [draft.question.casefold() for draft in drafts]
    assert all("document question answering" not in question for question in questions)
    assert all("multi document synthesis" not in question for question in questions)
    assert any("inventory" in question or "stock" in question for question in questions)


def test_eval_generator_emits_24_stratified_cases_before_agent(tmp_path: Path) -> None:
    ingestion, profile, requirements, groundability = _corpus(tmp_path)
    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
    )

    assert len(suite.cases) == 24
    assert suite.generated_before_agent is True
    assert suite.category_counts == {
        "multi_doc_synthesis": 4,
        "near_miss_refusal": 6,
        "single_doc_factual": 10,
        "tool_triggering": 4,
    }
    source_ids = {document.doc_id for document in ingestion.documents}
    for case in suite.cases:
        assert set(case.expected_sources).issubset(source_ids)
        if case.category == "tool_triggering":
            assert case.expected_tool_arguments
        if case.expected_status == "UNSUPPORTED":
            assert case.category == "near_miss_refusal"
            assert not case.expected_sources
            assert not case.expected_facts
        else:
            assert len(case.expected_facts) >= 2
            assert case.expected_sources


def test_agent_compiler_binds_only_justified_requested_tools(tmp_path: Path) -> None:
    ingestion, profile, requirements, groundability = _corpus(tmp_path)
    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
    )
    spec = compile_agent_spec(requirements, profile, groundability, suite)

    enabled = {tool.name for tool in spec.enabled_tools}
    assert enabled == set(spec.tool_justifications)
    assert enabled == {"csv_lookup", "calculator"}
    assert "open_meteo_weather" not in enabled
    assert "current_date" not in enabled
    assert spec.version == 0
    assert spec.eval_case_count == 24
    assert spec.compiled_after_evaluation is True
    assert all(len(tool.justification) >= 12 for tool in spec.enabled_tools)
    assert "<identity>" in spec.system_prompt
    assert "<refusal_protocol>" in spec.system_prompt
    assert "MUST call csv_lookup" in spec.system_prompt_blocks.tool_rules
    assert "MUST call calculator" in spec.system_prompt_blocks.tool_rules
    assert "document_question_answering" not in spec.system_prompt_blocks.refusal_protocol
    assert "live external market prices" in spec.system_prompt_blocks.refusal_protocol


def test_llm_generated_prompt_cannot_remove_mandatory_tool_rules(tmp_path: Path) -> None:
    ingestion, profile, requirements, groundability = _corpus(tmp_path)
    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
    )

    class PromptLLM:
        def __init__(self) -> None:
            self.user_payload = ""

        def generate(self, messages, **_kwargs):
            self.user_payload = messages[1]["content"]
            return SimpleNamespace(
                content=json.dumps(
                    {
                        "identity": "You are an inventory assistant.",
                        "scope_boundaries": "Answer supported inventory questions.",
                        "grounding_rules": "Use only supplied evidence.",
                        "tool_rules": "Tools are available when appropriate.",
                        "refusal_protocol": "Refuse unsupported requests.",
                        "output_format": "Return the required JSON response.",
                    }
                )
            )

    llm = PromptLLM()
    spec = compile_agent_spec(
        requirements,
        profile,
        groundability,
        suite,
        llm=llm,
    )

    assert "MUST call csv_lookup" in spec.system_prompt_blocks.tool_rules
    assert "MUST call calculator" in spec.system_prompt_blocks.tool_rules
    prompt_payload = json.loads(llm.user_payload)
    assert "document_question_answering" not in prompt_payload["must_refuse_topics"]
    assert "live external market prices" in prompt_payload["must_refuse_topics"]


def test_eval_generator_supports_a_csv_only_corpus(tmp_path: Path) -> None:
    (tmp_path / "inventory.csv").write_text(
        "part_id,quantity,unit_price\nA-100,3,19.5\nA-200,4,21.0\nA-300,5,22.0\nA-400,6,23.0\n",
        encoding="utf-8",
    )
    ingestion = ingest_folder(tmp_path)
    profile = profile_folder(tmp_path, ingestion=ingestion)
    requirements = IntakeRequirements(
        brief="Build an inventory assistant for stock records.",
        agent_role="Inventory assistant",
        supported_scope=["CSV lookup for inventory rows", "calculate numeric totals"],
        must_answer_topics=["inventory CSV records"],
        must_refuse_topics=["live external market prices"],
        requested_tools=["csv_lookup", "calculator"],
    )
    groundability = check_groundability(requirements, profile, ingestion)

    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
    )

    assert len(suite.cases) == 24
    assert suite.category_counts == {
        "near_miss_refusal": 6,
        "single_doc_factual": 14,
        "tool_triggering": 4,
    }
    factual = [case for case in suite.cases if case.category == "single_doc_factual"]
    assert all(case.expected_sources == [ingestion.documents[0].doc_id] for case in factual)
    assert all(1 <= len(case.source_chunk_ids) <= 2 for case in factual)
    assert any(len(case.source_chunk_ids) == 2 for case in factual)
    for case in factual:
        for fact in case.expected_facts:
            field, _separator, value = fact.rstrip(".").partition(" is ")
            assert f"{field} is {value}" not in case.question
    assert {case.expected_tool for case in suite.cases if case.expected_tool} == {
        "csv_lookup",
        "calculator",
    }


def test_eval_generator_writes_a_versioned_json_artifact(tmp_path: Path) -> None:
    ingestion, profile, requirements, groundability = _corpus(tmp_path)
    destination = tmp_path / "artifacts" / "eval_set.json"

    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
        output_path=destination,
    )

    payload = json.loads(destination.read_text(encoding="utf-8"))
    assert payload["version"] == "1.1"
    assert payload["prompt_version"] == "2"
    assert payload["generated_before_agent"] is True
    assert len(payload["cases"]) == 24
    assert payload["category_counts"] == suite.category_counts


def test_hr_tool_binding_excludes_weather_and_csv_lookup(tmp_path: Path) -> None:
    (tmp_path / "employee_policy.txt").write_text(
        "Annual leave requires manager approval. "
        "Employees submit leave requests through the company portal. "
        "HR records the approved start date and return date for each leave request. "
        "Annual leave balances are updated after approved leave is taken. "
        "The employee handbook describes the annual leave eligibility period. "
        "Managers review leave requests before HR records the final decision. "
        "Employees can review their recorded leave balance through the HR portal. "
        "Unpaid leave is tracked separately from annual leave. "
        "The policy requires employees to submit leave requests before the planned absence. "
        "HR retains the approved leave record for audit purposes.",
        encoding="utf-8",
    )
    ingestion = ingest_folder(tmp_path)
    profile = profile_folder(tmp_path, ingestion=ingestion)
    requirements = IntakeRequirements(
        brief="Build an HR assistant for employee leave policy questions.",
        agent_role="HR leave assistant",
        supported_scope=["annual leave policy", "current date"],
        must_answer_topics=["annual leave manager approval"],
        requested_tools=["current_date"],
    )
    groundability = check_groundability(requirements, profile, ingestion)
    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
    )
    spec = compile_agent_spec(requirements, profile, groundability, suite)

    enabled = {tool.name for tool in spec.enabled_tools}
    assert enabled == {"current_date"}
    assert "open_meteo_weather" not in enabled
    assert "csv_lookup" not in enabled
    assert all(tool.justification for tool in spec.enabled_tools)


def test_compiler_rejects_eval_set_with_fewer_than_24_cases(tmp_path: Path) -> None:
    ingestion, profile, requirements, groundability = _corpus(tmp_path)
    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
    )
    invalid = suite.model_copy(update={"cases": suite.cases[:20]})
    with pytest.raises(ValueError, match="24-case"):
        compile_agent_spec(requirements, profile, groundability, invalid)


def test_eval_generator_fails_closed_when_corpus_has_no_factual_sentences(
    tmp_path: Path,
) -> None:
    (tmp_path / "empty.txt").write_text("Only a few words.", encoding="utf-8")
    ingestion = ingest_folder(tmp_path)
    profile = profile_folder(tmp_path, ingestion=ingestion)
    requirements = IntakeRequirements(
        brief="Build a document assistant.",
        agent_role="Document assistant",
    )
    with pytest.raises(EvaluationGenerationError):
        generate_eval_set(ingestion.chunks, requirements, profile)


def test_compiler_writes_a_json_agent_artifact(tmp_path: Path) -> None:
    ingestion, profile, requirements, groundability = _corpus(tmp_path)
    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
    )
    destination = tmp_path / "artifacts" / "agent_v0.json"
    spec = compile_agent_spec(
        requirements,
        profile,
        groundability,
        suite,
        output_path=destination,
    )

    payload = json.loads(destination.read_text(encoding="utf-8"))
    assert payload["version"] == 0
    assert payload["eval_case_count"] == 24
    assert payload["system_prompt"] == spec.system_prompt


def test_eval_generator_respects_disabled_cross_document_scope(tmp_path: Path) -> None:
    ingestion, profile, requirements, groundability = _corpus(tmp_path)
    requirements = requirements.model_copy(
        update={
            "supported_scope": [
                item for item in requirements.supported_scope if item != "multi_document_synthesis"
            ]
        }
    )

    suite = generate_eval_set(
        ingestion.chunks,
        requirements,
        profile,
        groundability=groundability,
    )

    assert len(suite.cases) == 24
    assert suite.category_counts == {
        "near_miss_refusal": 6,
        "single_doc_factual": 14,
        "tool_triggering": 4,
    }
