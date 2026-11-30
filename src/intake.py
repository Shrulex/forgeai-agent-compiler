"""Corpus-aware requirements intake with a strict five-question ceiling."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.profiler import CorpusProfile


class IntakeLLM(Protocol):
    def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> Any: ...


class IntakeQuestion(BaseModel):
    id: str
    question: str
    reason: str


class IntakeRequirements(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brief: str
    agent_role: str
    audience: str = "Not specified"
    tone: str = "Clear and factual"
    supported_scope: list[str] = Field(default_factory=list)
    must_answer_topics: list[str] = Field(default_factory=list)
    must_refuse_topics: list[str] = Field(default_factory=list)
    requested_tools: list[str] = Field(default_factory=list)
    qa_transcript: list[dict[str, str]] = Field(default_factory=list)
    flagged_unsupported: list[str] = Field(default_factory=list)


class IntakePlan(BaseModel):
    questions: list[IntakeQuestion] = Field(default_factory=list)
    requirements: IntakeRequirements


def conduct_intake(
    brief: str,
    profile: CorpusProfile,
    *,
    answers: Mapping[str, str] | None = None,
    llm: IntakeLLM | None = None,
    auto_answer: bool = False,
) -> IntakePlan:
    """Create requirements and up to five corpus-specific clarification questions."""

    clean_brief = brief.strip()
    if not clean_brief:
        raise ValueError("brief must not be empty")
    answer_map = dict(answers or {})
    questions = _questions_from_profile(profile)
    if llm is not None and not auto_answer:
        questions = _llm_questions(llm, clean_brief, profile, questions)
    questions = questions[:5]
    transcript = [
        {"question": question.question, "answer": answer_map[question.id].strip()}
        for question in questions
        if question.id in answer_map and answer_map[question.id].strip()
    ]
    role = _infer_role(clean_brief)
    supported_scope = _unique([clean_brief, *profile.available_capabilities])
    if _declines_cross_document_scope(answer_map.get("cross_document", "")):
        supported_scope = [
            item for item in supported_scope if item != "multi_document_synthesis"
        ]

    requested_tools = list(profile.recommended_tools)
    if _declines_calculations(answer_map.get("tabular_scope", "")):
        requested_tools = [name for name in requested_tools if name != "calculator"]

    requirements = IntakeRequirements(
        brief=clean_brief,
        agent_role=role,
        audience=_answer(answer_map, "audience", "Not specified"),
        tone=_answer(answer_map, "tone", "Clear and factual"),
        supported_scope=supported_scope,
        must_answer_topics=_unique(profile.top_terms[:8]),
        must_refuse_topics=[],
        requested_tools=requested_tools,
        qa_transcript=transcript,
    )
    return IntakePlan(questions=questions, requirements=requirements)


def _questions_from_profile(profile: CorpusProfile) -> list[IntakeQuestion]:
    questions: list[IntakeQuestion] = []
    if profile.file_count == 0:
        questions.append(
            IntakeQuestion(
                id="corpus",
                question="Which documents should this agent use?",
                reason="No supported documents were found in the supplied folder.",
            )
        )
    if any(doc.status != "extracted" for doc in profile.documents):
        questions.append(
            IntakeQuestion(
                id="empty_docs",
                question=(
                    "Should documents with no extractable text be excluded, or will you "
                    "provide readable replacements?"
                ),
                reason="Some supplied files contain no indexed text.",
            )
        )
    if any(doc.file_type == "csv" for doc in profile.documents):
        questions.append(
            IntakeQuestion(
                id="tabular_scope",
                question=(
                    "Should the agent answer only descriptive questions about the tables, "
                    "or also calculate values from numeric columns?"
                ),
                reason="The corpus contains structured CSV data.",
            )
        )
    if len(profile.documents) > 1:
        questions.append(
            IntakeQuestion(
                id="cross_document",
                question="Should answers combine evidence across documents when needed?",
                reason="Multiple documents are available for synthesis.",
            )
        )
    if profile.warnings:
        questions.append(
            IntakeQuestion(
                id="extraction_warnings",
                question=(
                    "Can you clarify or replace files listed with extraction warnings "
                    "before relying on them?"
                ),
                reason="The profiler detected ingestion or extraction warnings.",
            )
        )
    return questions[:5]


def _llm_questions(
    llm: IntakeLLM,
    brief: str,
    profile: CorpusProfile,
    fallback: list[IntakeQuestion],
) -> list[IntakeQuestion]:
    prompt = {
        "brief": brief,
        "corpus_profile": profile.model_dump(mode="json"),
        "instruction": (
            'Return JSON only: {"questions":[{"id":"...","question":"...",'
            '"reason":"..."}]}. Ask no more than five targeted questions. '
            "Every question must resolve an ambiguity visible in the supplied profile. "
            "Do not invent document contents or ask generic style questions."
        ),
    }
    try:
        response = llm.generate(
            [
                {
                    "role": "system",
                    "content": "You are a strict requirements interviewer. Return valid JSON.",
                },
                {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
            ],
            temperature=0.0,
            max_tokens=700,
        )
        payload = _extract_json(response.content)
        parsed = [IntakeQuestion.model_validate(item) for item in payload["questions"][:5]]
        return parsed or fallback
    except (AttributeError, KeyError, TypeError, ValueError, ValidationError, json.JSONDecodeError):
        return fallback


def _extract_json(content: str) -> dict[str, Any]:
    text = content.strip()
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise ValueError("LLM did not return a JSON object")
    value = json.loads(match.group())
    if not isinstance(value, dict) or not isinstance(value.get("questions"), list):
        raise ValueError("LLM response schema is invalid")
    return value


def _infer_role(brief: str) -> str:
    first_sentence = re.split(r"[.!?\n]", brief, maxsplit=1)[0].strip()
    return first_sentence[:120] or "Document-grounded assistant"


def _answer(answers: Mapping[str, str], key: str, default: str) -> str:
    return answers.get(key, default).strip() or default


def _declines_calculations(answer: str) -> bool:
    normalized = answer.casefold().strip()
    return any(
        phrase in normalized
        for phrase in (
            "only descriptive",
            "descriptive only",
            "no calculation",
            "without calculation",
            "do not calculate",
            "don't calculate",
            "not calculate",
            "no numeric",
            "no arithmetic",
        )
    )


def _declines_cross_document_scope(answer: str) -> bool:
    normalized = answer.casefold().strip()
    return (
        normalized.startswith(("no", "do not", "don't"))
        or any(
            phrase in normalized
            for phrase in (
                "single document",
                "one document at a time",
                "separate documents",
                "independent documents",
            )
        )
    )


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(item.strip() for item in items if item.strip()))
