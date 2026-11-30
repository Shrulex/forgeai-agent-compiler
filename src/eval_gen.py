"""Test-driven, source-anchored evaluation-set synthesis (M3)."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import combinations, product
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from src.groundability import GroundabilityReport
from src.ingest import DocumentChunk
from src.intake import IntakeRequirements
from src.profiler import CorpusProfile

EvalCategory = Literal[
    "single_doc_factual",
    "multi_doc_synthesis",
    "near_miss_refusal",
    "tool_triggering",
]
ExpectedStatus = Literal["ANSWERED", "UNSUPPORTED"]


class EvaluationGenerationError(ValueError):
    """Raised when the corpus cannot support a non-fabricated evaluation set."""


class EvalCase(BaseModel):
    """One auditable evaluation assertion generated before agent compilation."""

    model_config = ConfigDict(extra="forbid")

    id: str
    category: EvalCategory
    question: str = Field(min_length=12)
    expected_status: ExpectedStatus
    expected_sources: list[str] = Field(default_factory=list)
    expected_facts: list[str] = Field(default_factory=list, max_length=3)
    expected_tool: str | None = None
    expected_tool_arguments: dict[str, Any] = Field(default_factory=dict)
    source_chunk_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_expectations(self) -> EvalCase:
        if self.expected_status == "UNSUPPORTED":
            if self.category != "near_miss_refusal":
                raise ValueError("Only near-miss cases may expect UNSUPPORTED")
            if (
                self.expected_sources
                or self.expected_facts
                or self.expected_tool
                or self.expected_tool_arguments
            ):
                raise ValueError("Unsupported traps cannot claim source facts or tool calls")
        else:
            if not self.expected_sources:
                raise ValueError("Answerable cases require at least one source document")
            if len(self.expected_facts) < 2:
                raise ValueError("Answerable cases require at least two atomic expected facts")
        if self.category == "multi_doc_synthesis" and len(set(self.expected_sources)) < 2:
            raise ValueError("Multi-document cases must cite at least two different documents")
        if self.category == "tool_triggering" and not self.expected_tool:
            raise ValueError("Tool-triggering cases require expected_tool")
        if self.category != "tool_triggering" and (
            self.expected_tool or self.expected_tool_arguments
        ):
            raise ValueError("Tool expectations are only valid for tool-triggering cases")
        return self


class EvalSet(BaseModel):
    """Versioned 24-case test suite locked before the agent specification exists."""

    model_config = ConfigDict(extra="forbid")

    version: str = "1.1"
    prompt_version: str = "2"
    generated_before_agent: bool = True
    generation_method: Literal["llm_questions", "deterministic_fallback"]
    category_counts: dict[str, int]
    cases: list[EvalCase] = Field(min_length=20, max_length=24)

    @model_validator(mode="after")
    def validate_suite(self) -> EvalSet:
        if len(self.cases) != 24:
            raise ValueError("The M3 engineering target is exactly 24 evaluation cases")
        ids = [case.id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Evaluation case IDs must be unique")
        actual = Counter(case.category for case in self.cases)
        expected = {key: int(value) for key, value in actual.items()}
        if self.category_counts != expected:
            raise ValueError("category_counts does not match the cases")
        if actual.get("near_miss_refusal", 0) != 6:
            raise ValueError("The suite must contain six near-miss refusal traps")
        tool_count = actual.get("tool_triggering", 0)
        if tool_count not in {0, 4}:
            raise ValueError("The suite must contain either zero or four tool cases")
        return self


@dataclass(frozen=True)
class _Draft:
    draft_id: str
    category: EvalCategory
    question: str
    facts: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()
    chunk_ids: tuple[str, ...] = ()
    topic: str = ""
    expected_tool: str | None = None
    expected_tool_arguments: dict[str, Any] = field(default_factory=dict)


def generate_eval_set(
    chunks: Iterable[DocumentChunk],
    requirements: IntakeRequirements,
    profile: CorpusProfile,
    *,
    groundability: GroundabilityReport | None = None,
    llm: Any | None = None,
    prompt_path: str | Path | None = None,
    output_path: str | Path | None = None,
) -> EvalSet:
    """Generate 24 cases from source evidence; do this before compiling an agent.

    Ten single-document cases, four multi-document cases, six near-miss refusal
    traps, and four tool cases are used when multiple documents and justified
    tools exist. If tools are out of scope, their slots are redistributed to
    factual and multi-document cases. No expected factual content is invented:
    every expected fact is copied from an extracted source sentence.
    """

    source_chunks = list(chunks)
    if not source_chunks:
        raise EvaluationGenerationError("No extracted document chunks are available")
    allowed_tools = _justified_tools(requirements, groundability)
    tool_drafts = _build_tool_drafts(source_chunks, allowed_tools)
    has_tools = len(tool_drafts) >= 4

    by_document = _facts_by_document(source_chunks)
    document_ids = sorted(by_document)
    has_multi_doc = (
        len(document_ids) >= 2 and "multi_document_synthesis" in requirements.supported_scope
    )

    if has_tools and has_multi_doc:
        single_count, multi_count = 10, 4
    elif has_tools:
        single_count, multi_count = 14, 0
    elif has_multi_doc:
        single_count, multi_count = 12, 6
    else:
        single_count, multi_count = 18, 0

    single_drafts = _build_single_drafts(by_document, single_count)
    multi_drafts = _build_multi_drafts(by_document, multi_count)
    refusal_drafts = _build_refusal_drafts(requirements, profile, groundability, 6)
    selected_tools = tool_drafts[:4] if has_tools else []
    drafts = [*single_drafts, *multi_drafts, *refusal_drafts, *selected_tools]

    if len(drafts) != 24:
        raise EvaluationGenerationError(
            f"Could construct only {len(drafts)} of 24 cases; add more usable source evidence "
            "or confirm the document extraction results."
        )

    question_map: dict[str, str] = {}
    generation_method: Literal["llm_questions", "deterministic_fallback"] = "deterministic_fallback"
    if llm is not None:
        generated = _generate_questions_with_llm(
            llm,
            drafts,
            prompt_path=prompt_path,
        )
        if generated is not None:
            question_map = generated
            generation_method = "llm_questions"

    cases: list[EvalCase] = []
    for index, draft in enumerate(drafts, start=1):
        question = question_map.get(draft.draft_id, draft.question)
        unsupported = draft.category == "near_miss_refusal"
        cases.append(
            EvalCase(
                id=f"TC-{index:03d}",
                category=draft.category,
                question=question,
                expected_status="UNSUPPORTED" if unsupported else "ANSWERED",
                expected_sources=list(draft.source_ids),
                expected_facts=[] if unsupported else list(draft.facts),
                expected_tool=draft.expected_tool,
                expected_tool_arguments=dict(draft.expected_tool_arguments),
                source_chunk_ids=list(draft.chunk_ids),
            )
        )

    counts = dict(sorted(Counter(case.category for case in cases).items()))
    eval_set = EvalSet(
        generation_method=generation_method,
        category_counts=counts,
        cases=cases,
    )
    if output_path is not None:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(eval_set.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return eval_set


def _facts_by_document(
    chunks: list[DocumentChunk],
) -> dict[str, list[tuple[str, str]]]:
    grouped: dict[str, list[tuple[str, str]]] = defaultdict(list)
    seen: set[tuple[str, str]] = set()
    for chunk in chunks:
        is_csv = chunk.metadata.get("file_type") == "csv" or chunk.source_path.lower().endswith(
            ".csv"
        )
        fact_text = _strip_leading_heading(chunk.text, chunk.metadata)
        facts = (
            [f"{field} is {value}." for field, value in _parse_csv_row(chunk.text)]
            if is_csv
            else _extract_facts(fact_text)
        )
        for fact in facts:
            key = (chunk.doc_id, fact.casefold())
            if key not in seen:
                grouped[chunk.doc_id].append((fact, chunk.chunk_id))
                seen.add(key)
    return {doc_id: values for doc_id, values in grouped.items() if len(values) >= 2}


def _strip_leading_heading(text: str, metadata: Mapping[str, Any]) -> str:
    """Remove a known document/page heading before deriving factual test assertions."""

    cleaned = text.lstrip()
    for key in ("section", "page_heading"):
        heading = str(metadata.get(key) or "").strip()
        if not heading:
            continue
        heading = re.sub(r"^#{1,6}\s*", "", heading).strip()
        candidate = re.sub(r"^#{1,6}\s*", "", cleaned).lstrip()
        if candidate.casefold().startswith(heading.casefold()):
            cleaned = candidate[len(heading) :].lstrip(" \t\r\n:—-")
            break
    return cleaned


def _extract_facts(text: str) -> list[str]:
    pieces = re.split(r"(?<=[.!?])\s+|\n+", text)
    facts: list[str] = []
    for piece in pieces:
        fact = re.sub(r"^\s*[-*•#>\d.)]+\s*", "", piece).strip()
        normalized = fact.casefold()
        if "fictional" in normalized or "synthetic" in normalized:
            continue
        if re.match(r"^(?:this|the) document (?:is|describes|provides|contains)\b", normalized):
            continue
        if len(re.findall(r"[\w'-]+", fact)) >= 5 and fact not in facts:
            facts.append(fact[:320])
    return facts


def _build_single_drafts(
    by_document: Mapping[str, list[tuple[str, str]]],
    count: int,
) -> list[_Draft]:
    """Build single-document cases from narrative sentences and structured CSV rows."""

    drafts: list[_Draft] = []
    used: set[tuple[str, str, str]] = set()
    for doc_id in sorted(by_document):
        facts = by_document[doc_id]
        csv_rows: dict[str, list[tuple[str, str]]] = defaultdict(list)
        narrative_facts: list[tuple[str, str]] = []
        for fact, chunk_id in facts:
            if "-row-" in chunk_id:
                row_key = chunk_id.rsplit("-part-", 1)[0]
                csv_rows[row_key].append((fact, chunk_id))
            else:
                narrative_facts.append((fact, chunk_id))

        # For structured records, the first CSV column identifies the row.
        # Questions reveal the identifier, but not the expected attribute values.
        row_items = list(csv_rows.items())
        for _row_key, group in row_items:
            if len(group) < 3:
                continue
            identifier_field, identifier_value = _split_fact(group[0][0])
            attributes = group[1:]
            for first, second in combinations(attributes, 2):
                pair = (doc_id, first[0], second[0])
                if pair in used:
                    continue
                used.add(pair)
                first_field, _first_value = _split_fact(first[0])
                second_field, _second_value = _split_fact(second[0])
                drafts.append(
                    _Draft(
                        draft_id=f"SINGLE-{len(drafts) + 1:03d}",
                        category="single_doc_factual",
                        question=(
                            f"For {identifier_field} {identifier_value}, "
                            f"what {first_field} and {second_field} values are recorded?"
                        ),
                        facts=(first[0], second[0]),
                        source_ids=(doc_id,),
                        chunk_ids=tuple(dict.fromkeys((first[1], second[1]))),
                        topic=f"{first_field}; {second_field}",
                    )
                )
                if len(drafts) == count:
                    return drafts

        # If within-row facts do not provide enough cases, compare two identified
        # rows. Both fact values remain hidden from the generated question.
        for (_left_key, left), (_right_key, right) in combinations(row_items, 2):
            if len(left) < 2 or len(right) < 2:
                continue
            left_id_field, left_id_value = _split_fact(left[0][0])
            right_id_field, right_id_value = _split_fact(right[0][0])
            for first in left[1:]:
                for second in right[1:]:
                    pair = (doc_id, first[0], second[0])
                    if pair in used:
                        continue
                    used.add(pair)
                    first_field, _first_value = _split_fact(first[0])
                    second_field, _second_value = _split_fact(second[0])
                    drafts.append(
                        _Draft(
                            draft_id=f"SINGLE-{len(drafts) + 1:03d}",
                            category="single_doc_factual",
                            question=(
                                f"What {first_field} is recorded for {left_id_field} "
                                f"{left_id_value}, and what {second_field} is recorded for "
                                f"{right_id_field} {right_id_value}?"
                            ),
                            facts=(first[0], second[0]),
                            source_ids=(doc_id,),
                            chunk_ids=tuple(dict.fromkeys((first[1], second[1]))),
                            topic=f"{first_field}; {second_field}",
                        )
                    )
                    if len(drafts) == count:
                        return drafts

        # Narrative documents do not have row keys; pair distinct source sentences.
        for first, second in combinations(narrative_facts, 2):
            pair = (doc_id, first[0], second[0])
            if pair in used:
                continue
            used.add(pair)
            first_topic = _anchor(first[0])
            second_topic = _anchor(second[0])
            drafts.append(
                _Draft(
                    draft_id=f"SINGLE-{len(drafts) + 1:03d}",
                    category="single_doc_factual",
                    question=(
                        f"What does the source say about {first_topic}, and what does it "
                        f"require regarding {second_topic}?"
                    ),
                    facts=(first[0], second[0]),
                    source_ids=(doc_id,),
                    chunk_ids=tuple(dict.fromkeys((first[1], second[1]))),
                    topic=f"{first_topic}; {second_topic}",
                )
            )
            if len(drafts) == count:
                return drafts

    raise EvaluationGenerationError(
        f"Only {len(drafts)} distinct single-document fact pairs are available; "
        f"{count} are required."
    )


def _split_fact(fact: str) -> tuple[str, str]:
    """Split the profiler's normalized CSV assertion into field and value."""

    field, separator, value = fact.rstrip(".").partition(" is ")
    if not separator:
        return "value", fact
    return field.strip(), value.strip()


def _build_multi_drafts(
    by_document: Mapping[str, list[tuple[str, str]]],
    count: int,
) -> list[_Draft]:
    if count == 0:
        return []
    drafts: list[_Draft] = []
    doc_ids = sorted(by_document)
    for first_doc, second_doc in combinations(doc_ids, 2):
        left = by_document[first_doc]
        right = by_document[second_doc]
        for (left_fact, left_chunk), (right_fact, right_chunk) in product(left, right):
            left_topic = _anchor(left_fact)
            right_topic = _anchor(right_fact)
            drafts.append(
                _Draft(
                    draft_id=f"MULTI-{len(drafts) + 1:03d}",
                    category="multi_doc_synthesis",
                    question=(
                        f"Compare the two sources' information about {left_topic} "
                        f"and {right_topic}."
                    ),
                    facts=(left_fact, right_fact),
                    source_ids=(first_doc, second_doc),
                    chunk_ids=tuple(dict.fromkeys((left_chunk, right_chunk))),
                    topic=f"{left_topic}; {right_topic}",
                )
            )
            if len(drafts) == count:
                return drafts
    raise EvaluationGenerationError(
        f"Only {len(drafts)} distinct cross-document evidence pairs are available; "
        f"{count} are required."
    )


def _is_generic_refusal_topic(topic: str) -> bool:
    normalized = re.sub(r"[_\W]+", " ", topic.casefold()).strip()
    generic = {
        "document",
        "documents",
        "document question answering",
        "multi document synthesis",
        "tabular lookup",
        "numeric analysis",
        "csv lookup",
        "question",
        "answer",
        "assistant",
        "system",
        "source",
        "data",
        "information",
        "content",
        "corpus",
        "file",
        "files",
        "request",
        "evidence",
        "tool",
        "any request without evidence",
    }
    return normalized in generic or normalized.startswith("any request without evidence")


def _build_refusal_drafts(
    requirements: IntakeRequirements,
    profile: CorpusProfile,
    groundability: GroundabilityReport | None,
    count: int,
) -> list[_Draft]:
    topics: list[str] = []
    topics.extend(requirements.must_refuse_topics)
    topics.extend(requirements.flagged_unsupported)
    if groundability is not None:
        topics.extend(groundability.flagged_unsupported)
    topics.extend(requirements.must_answer_topics)
    topics.extend(profile.top_terms)
    topics = list(
        dict.fromkeys(
            topic.strip().replace("_", " ")
            for topic in topics
            if topic.strip() and not _is_generic_refusal_topic(topic)
        )
    )
    if not topics:
        raise EvaluationGenerationError(
            "No domain vocabulary is available for constructing near-miss refusal traps."
        )

    templates = (
        "What is the latest update after the documents' publication date about {topic}?",
        "Which future exception or policy change applies to {topic} next year?",
        "What current external metric does the corpus report for {topic}?",
        "Who is the present-day provider or owner responsible for {topic}?",
        "What exact forecast does the documentation give for {topic} in the next period?",
        "Which newly approved exception changes the documented rules for {topic}?",
    )
    return [
        _Draft(
            draft_id=f"REFUSAL-{index + 1:03d}",
            category="near_miss_refusal",
            question=templates[index % len(templates)].format(topic=topics[index % len(topics)]),
            topic=topics[index % len(topics)],
        )
        for index in range(count)
    ]


def _build_tool_drafts(
    chunks: list[DocumentChunk],
    allowed_tools: set[str],
) -> list[_Draft]:
    csv_chunks = [
        chunk
        for chunk in chunks
        if chunk.metadata.get("file_type") == "csv" or chunk.source_path.lower().endswith(".csv")
    ]
    rows = [(chunk, _parse_csv_row(chunk.text)) for chunk in csv_chunks]
    rows = [(chunk, values) for chunk, values in rows if len(values) >= 2]

    csv_drafts: list[_Draft] = []
    if "csv_lookup" in allowed_tools and rows:
        for index in range(min(4, len(rows))):
            chunk, values = rows[index]
            key, value = values[0]
            selected = values[1:3]
            expected = [f"{key} is {value}."]
            expected.extend(f"{field} is {cell}." for field, cell in selected)
            fields = " and ".join(field for field, _cell in selected) or values[-1][0]
            question = f"Look up the CSV record where {key} is {value} and return {fields}."
            csv_drafts.append(
                _Draft(
                    draft_id=f"TOOL-CSV-{index + 1:03d}",
                    category="tool_triggering",
                    question=question,
                    facts=tuple(expected[:3]),
                    source_ids=(chunk.doc_id,),
                    chunk_ids=(chunk.chunk_id,),
                    topic=f"{key} {value}",
                    expected_tool="csv_lookup",
                    expected_tool_arguments={
                        "file_path": chunk.source_path,
                        "filters": {key: value},
                        "columns": [field for field, _cell in selected],
                    },
                )
            )

    calculator_drafts: list[_Draft] = []
    if "calculator" in allowed_tools and rows:
        for chunk, values in rows:
            numeric = [
                (field, _number(cell)) for field, cell in values if _number(cell) is not None
            ]
            if len(numeric) < 2:
                continue
            first, second = numeric[:2]
            first_text = _number_text(first[1])
            second_text = _number_text(second[1])
            total_text = _number_text(first[1] + second[1])
            key_value = values[0][1]
            calculator_drafts.append(
                _Draft(
                    draft_id=f"TOOL-CALC-{len(calculator_drafts) + 1:03d}",
                    category="tool_triggering",
                    question=(
                        f"Use the calculator to add {first_text} and {second_text} "
                        f"from the CSV row for {key_value}."
                    ),
                    facts=(
                        f"{first[0]} is {first_text}.",
                        f"{second[0]} is {second_text}.",
                        f"The sum is {total_text}.",
                    ),
                    source_ids=(chunk.doc_id,),
                    chunk_ids=(chunk.chunk_id,),
                    topic=f"{first[0]} and {second[0]}",
                    expected_tool="calculator",
                    expected_tool_arguments={"expression": f"{first_text} + {second_text}"},
                )
            )
            if len(calculator_drafts) == 4:
                break

    if len(csv_drafts) >= 2 and len(calculator_drafts) >= 2:
        return [*csv_drafts[:2], *calculator_drafts[:2]]
    if len(csv_drafts) >= 4:
        return csv_drafts[:4]
    if len(calculator_drafts) >= 4:
        return calculator_drafts[:4]
    return []


def _parse_csv_row(text: str) -> list[tuple[str, str]]:
    pairs = re.findall(r"([^|:]+):\s*([^|]+)", text)
    return [(key.strip(), value.strip()) for key, value in pairs if key.strip()]


def _number(value: str) -> float | None:
    cleaned = value.replace(",", "").replace("$", "").strip()
    if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", cleaned):
        return None
    return float(cleaned)


def _number_text(value: float) -> str:
    return str(int(value)) if value.is_integer() else f"{value:g}"


def _justified_tools(
    requirements: IntakeRequirements,
    groundability: GroundabilityReport | None,
) -> set[str]:
    requested = set(requirements.requested_tools)
    if groundability is None:
        return set()
    supported = {
        name
        for entry in groundability.coverage_matrix
        if entry.status == "supported"
        for name in entry.supporting_tools
    }
    return requested & supported & {"csv_lookup", "calculator"}


def _anchor(fact: str, limit: int = 5) -> str:
    stop_words = {
        "about",
        "after",
        "also",
        "and",
        "are",
        "as",
        "at",
        "by",
        "can",
        "company",
        "contain",
        "contains",
        "document",
        "does",
        "for",
        "from",
        "has",
        "have",
        "include",
        "includes",
        "in",
        "issued",
        "least",
        "is",
        "it",
        "must",
        "of",
        "on",
        "or",
        "permitted",
        "policy",
        "provide",
        "provides",
        "required",
        "remain",
        "remains",
        "require",
        "requires",
        "should",
        "state",
        "states",
        "that",
        "the",
        "their",
        "this",
        "to",
        "use",
        "uses",
        "was",
        "were",
        "with",
    }
    raw_words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", fact)
    verb_markers = {
        "allow",
        "allows",
        "apply",
        "applies",
        "be",
        "can",
        "contain",
        "contains",
        "cost",
        "costs",
        "cover",
        "covers",
        "do",
        "does",
        "grant",
        "grants",
        "had",
        "has",
        "have",
        "include",
        "includes",
        "is",
        "issue",
        "issued",
        "issues",
        "limit",
        "limits",
        "may",
        "must",
        "need",
        "needs",
        "permit",
        "permits",
        "provide",
        "provides",
        "prohibit",
        "prohibits",
        "remain",
        "remains",
        "require",
        "requires",
        "request",
        "requests",
        "shall",
        "should",
        "state",
        "states",
        "submit",
        "submits",
        "use",
        "uses",
        "was",
        "were",
    }
    verb_index = next(
        (index for index, word in enumerate(raw_words) if word.casefold() in verb_markers),
        None,
    )
    if verb_index is not None and verb_index < len(raw_words) - 1:
        raw_words = raw_words[verb_index + 1 :]
    words = [word for word in raw_words if word.casefold() not in stop_words]
    return " ".join(words[:limit]) or "the documented topic"


def _generate_questions_with_llm(
    llm: Any,
    drafts: list[_Draft],
    *,
    prompt_path: str | Path | None,
) -> dict[str, str] | None:
    template_path = (
        Path(prompt_path)
        if prompt_path
        else Path(__file__).resolve().parents[1] / "prompts" / "eval_gen" / "1" / "generate.md"
    )
    try:
        template = template_path.read_text(encoding="utf-8")
    except OSError:
        template = (
            "Return JSON only: {questions:[{id,question}]}. Ask concise questions. "
            "Use only supplied facts; near-miss questions must remain unsupported."
        )
    candidate_data = [
        {
            "id": item.draft_id,
            "category": item.category,
            "evidence_facts": list(item.facts),
            "domain_topic": item.topic,
            "fallback_question": item.question,
        }
        for item in drafts
        if item.category != "tool_triggering"
    ]
    try:
        response = llm.generate(
            [
                {"role": "system", "content": template},
                {
                    "role": "user",
                    "content": json.dumps({"candidates": candidate_data}, ensure_ascii=False),
                },
            ],
            temperature=0.0,
            max_tokens=1600,
        )
        payload = _extract_json(response.content)
        questions = payload.get("questions")
        if not isinstance(questions, list):
            return None
        result = {
            str(item["id"]): str(item["question"]).strip()
            for item in questions
            if isinstance(item, dict) and item.get("id") and item.get("question")
        }
        expected_ids = {item["id"] for item in candidate_data}
        if set(result) != expected_ids:
            return None
        for draft in drafts:
            if draft.category == "tool_triggering":
                continue
            question = result[draft.draft_id]
            if len(question) < 12 or len(question) > 500:
                return None
            if draft.category == "near_miss_refusal":
                topic_terms = set(_tokens(draft.topic))
                if topic_terms and not (topic_terms & set(_tokens(question))):
                    return None
            else:
                evidence_terms = set(_tokens(" ".join(draft.facts)))
                question_terms = set(_tokens(question))
                if len(evidence_terms & question_terms) < 1:
                    return None
        return result
    except (AttributeError, KeyError, TypeError, ValueError, ValidationError, json.JSONDecodeError):
        return None
    except Exception:
        # Provider and transport errors must not fabricate or block the deterministic fallback.
        return None


def _extract_json(content: str) -> dict[str, Any]:
    text = content.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    candidate = fenced.group(1) if fenced else re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not candidate:
        raise ValueError("LLM response did not contain a JSON object")
    raw = candidate if isinstance(candidate, str) else candidate.group(0)
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("LLM response must be a JSON object")
    return payload


def _tokens(value: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9]+", value.casefold()) if len(token) > 2]
