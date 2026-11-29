"""Requirement-to-evidence mapping and unsupported-scope guard."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from pydantic import BaseModel, Field

from src.ingest import IngestionResult
from src.intake import IntakeRequirements
from src.profiler import CorpusProfile
from tool_registry.registry import get_tool_registry


class CoverageEntry(BaseModel):
    requirement: str
    status: str
    evidence_doc_ids: list[str] = Field(default_factory=list)
    evidence_paths: list[str] = Field(default_factory=list)
    evidence_terms: list[str] = Field(default_factory=list)
    supporting_tools: list[str] = Field(default_factory=list)
    rationale: str


class GroundabilityReport(BaseModel):
    coverage_matrix: list[CoverageEntry]
    flagged_unsupported: list[str]
    must_refuse_topics: list[str]
    supported_requirements: list[str]

    def to_json(self, *, indent: int = 2) -> str:
        return self.model_dump_json(indent=indent)


def check_groundability(
    requirements: IntakeRequirements,
    profile: CorpusProfile,
    ingestion: IngestionResult,
    *,
    tool_schemas: dict[str, dict[str, Any]] | None = None,
    min_term_matches: int = 1,
) -> GroundabilityReport:
    """Map each requested scope item to document text or a registered tool schema."""

    if min_term_matches < 1:
        raise ValueError("min_term_matches must be at least one")
    schemas = tool_schemas if tool_schemas is not None else get_tool_registry()
    documents = {doc.doc_id: doc for doc in ingestion.documents}
    matrix: list[CoverageEntry] = []
    unsupported: list[str] = []
    supported: list[str] = []
    requested = _unique([*requirements.must_answer_topics, *requirements.supported_scope])
    for requirement in requested:
        terms = set(_terms(requirement))
        matches: list[tuple[int, str]] = []
        for doc_id, document in documents.items():
            text_terms = set(_terms(document.extracted_text))
            overlap = sorted(terms & text_terms)
            if len(overlap) >= min_term_matches:
                matches.append((len(overlap), doc_id))
        matches.sort(key=lambda item: (-item[0], item[1]))
        tool_matches = [
            name
            for name in requirements.requested_tools
            if name in schemas and _tool_relevant(name, requirement)
        ]
        doc_ids = [doc_id for _count, doc_id in matches]
        evidence_terms = (
            sorted(
                set().union(
                    *[
                        terms & set(_terms(documents[doc_id].extracted_text))
                        for doc_id in doc_ids
                    ]
                )
            )
            if doc_ids
            else []
        )
        if doc_ids or tool_matches:
            supported.append(requirement)
            matrix.append(
                CoverageEntry(
                    requirement=requirement,
                    status="supported",
                    evidence_doc_ids=doc_ids,
                    evidence_paths=[documents[doc_id].source_path for doc_id in doc_ids],
                    evidence_terms=evidence_terms,
                    supporting_tools=tool_matches,
                    rationale="Matched corpus terms or an explicitly requested registered tool.",
                )
            )
        else:
            unsupported.append(requirement)
            matrix.append(
                CoverageEntry(
                    requirement=requirement,
                    status="unsupported",
                    rationale=(
                        "No lexical evidence was found in extracted documents and no relevant "
                        "requested tool is registered."
                    ),
                )
            )
    flagged = _unique([*requirements.flagged_unsupported, *unsupported])
    refuse = _unique([*requirements.must_refuse_topics, *unsupported])
    return GroundabilityReport(
        coverage_matrix=matrix,
        flagged_unsupported=flagged,
        must_refuse_topics=refuse,
        supported_requirements=supported,
    )


def apply_groundability(
    requirements: IntakeRequirements,
    report: GroundabilityReport,
) -> IntakeRequirements:
    """Return a copied requirements object with unsupported topics moved to refusal scope."""

    return requirements.model_copy(
        update={
            "flagged_unsupported": _unique(
                [*requirements.flagged_unsupported, *report.flagged_unsupported]
            ),
            "must_refuse_topics": _unique(
                [*requirements.must_refuse_topics, *report.must_refuse_topics]
            ),
        }
    )


def _terms(value: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", value.casefold())


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(item.strip() for item in items if item.strip()))


def _tool_relevant(name: str, requirement: str) -> bool:
    terms = set(_terms(requirement))
    mapping = {
        "csv_lookup": {"csv", "table", "tabular", "row", "column", "record", "lookup"},
        "calculator": {
            "calculate",
            "calculation",
            "numeric",
            "number",
            "arithmetic",
            "total",
            "average",
            "sum",
        },
        "open_meteo_weather": {"weather", "temperature", "forecast"},
        "current_date": {"date", "time", "today", "current"},
    }
    return bool(terms & mapping.get(name, set()))
