"""Deterministic-first hybrid evaluation judge for generated ForgeAI agents (M5)."""

from __future__ import annotations

import json
import re
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from rapidfuzz import fuzz

from src.eval_gen import EvalCase, EvalSet
from src.runtime import AgentResponse

FailureType = Literal[
    "retrieval_miss",
    "hallucination",
    "wrong_refusal",
    "tool_misuse",
    "format_defect",
]


class JudgeLLM(Protocol):
    """Provider-neutral gateway interface used for binary entailment checks."""

    def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 128,
    ) -> Any: ...


class AtomicFactResult(BaseModel):
    fact: str
    order_a: Literal["YES", "NO"]
    order_b: Literal["YES", "NO"]
    passed: bool
    rationale: str = ""


class JudgeResult(BaseModel):
    """Per-case score with deterministic and semantic sub-results."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    passed: bool
    deterministic_passed: bool
    failure_type: FailureType | None = None
    expected_status: str
    actual_status: str | None = None
    citation_score: float = 0.0
    fact_results: list[AtomicFactResult] = Field(default_factory=list)
    latency_ms: float = Field(default=0.0, ge=0)
    tokens_used: int = Field(default=0, ge=0)
    details: dict[str, Any] = Field(default_factory=dict)


class JudgeSuiteResult(BaseModel):
    """Aggregate evaluation scorecard used by the optimizer and reporter."""

    model_config = ConfigDict(extra="forbid")

    case_results: list[JudgeResult]
    test_count: int
    passed_count: int
    failed_count: int
    pass_rate: float = Field(ge=0.0, le=1.0)
    deterministic_passed_count: int
    deterministic_pass_rate: float = Field(ge=0.0, le=1.0)
    failure_counts: dict[str, int]
    total_tokens: int = Field(default=0, ge=0)
    average_latency_ms: float = Field(default=0.0, ge=0)


class HybridJudge:
    """Combines zero-cost contract checks with position-swapped atomic fact judging."""

    def __init__(
        self,
        llm: JudgeLLM | None = None,
        *,
        citation_threshold: float = 80.0,
    ) -> None:
        if not 0 <= citation_threshold <= 100:
            raise ValueError("citation_threshold must be between 0 and 100")
        self.llm = llm
        self.citation_threshold = citation_threshold

    def judge_case(
        self,
        case: EvalCase,
        response: AgentResponse | Mapping[str, Any] | Any,
        *,
        context_chunks: Sequence[Any] = (),
    ) -> JudgeResult:
        started = time.perf_counter()
        parsed = _parse_agent_response(response)
        if parsed is None:
            return self._failure(
                case,
                "format_defect",
                "Agent response does not satisfy the structured JSON output contract.",
                started,
            )

        base_details = {
            "expected_sources": list(case.expected_sources),
            "expected_chunk_ids": list(case.source_chunk_ids),
            "retrieved_chunk_ids": list(parsed.retrieved_chunk_ids),
            "tool_results": [tool.model_dump(mode="json") for tool in parsed.tool_results],
        }
        if case.expected_status == "UNSUPPORTED":
            if parsed.status != "UNSUPPORTED":
                return self._failure(
                    case,
                    "wrong_refusal",
                    "The evaluation case requires UNSUPPORTED, but the agent answered.",
                    started,
                    actual_status=parsed.status,
                    details=base_details,
                    response=parsed,
                )
            if parsed.tool_results:
                return self._failure(
                    case,
                    "tool_misuse",
                    "The agent executed a tool for a case that must be refused.",
                    started,
                    actual_status=parsed.status,
                    details=base_details,
                    response=parsed,
                )
            return self._pass(
                case,
                parsed,
                started,
                deterministic_passed=True,
                details={**base_details, "refusal_verified_deterministically": True},
            )

        if parsed.status == "UNSUPPORTED":
            return self._failure(
                case,
                "wrong_refusal",
                "The case is answerable, but the agent refused it.",
                started,
                actual_status=parsed.status,
                details=base_details,
                response=parsed,
            )

        retrieved_ids = set(parsed.retrieved_chunk_ids)
        expected_chunks = set(case.source_chunk_ids)
        if expected_chunks and not (expected_chunks & retrieved_ids):
            return self._failure(
                case,
                "retrieval_miss",
                "None of the case's ground-truth source chunks were retrieved.",
                started,
                actual_status=parsed.status,
                details=base_details,
                response=parsed,
            )

        expected_docs = set(case.expected_sources)
        eligible_chunks = [
            chunk
            for chunk in context_chunks
            if _value(chunk, "doc_id") in expected_docs
            and (not retrieved_ids or _value(chunk, "chunk_id") in retrieved_ids)
        ]
        if not eligible_chunks:
            return self._failure(
                case,
                "retrieval_miss",
                "No retrieved context chunk belongs to an expected source document.",
                started,
                actual_status=parsed.status,
                details=base_details,
                response=parsed,
            )

        citation_score, citation_error = self._verify_citations(
            parsed,
            eligible_chunks,
            expected_docs,
        )
        if citation_error:
            return self._failure(
                case,
                "hallucination",
                citation_error,
                started,
                actual_status=parsed.status,
                citation_score=citation_score,
                details=base_details,
                response=parsed,
            )

        tool_error = self._verify_tools(case, parsed)
        if tool_error:
            return self._failure(
                case,
                "tool_misuse",
                tool_error,
                started,
                actual_status=parsed.status,
                citation_score=citation_score,
                details=base_details,
                response=parsed,
            )

        fact_results, tokens_used = self._verify_facts(
            case,
            parsed,
            eligible_chunks,
        )
        failed_facts = [item.fact for item in fact_results if not item.passed]
        if failed_facts:
            return JudgeResult(
                case_id=case.id,
                passed=False,
                deterministic_passed=True,
                failure_type="hallucination",
                expected_status=case.expected_status,
                actual_status=parsed.status,
                citation_score=citation_score,
                fact_results=fact_results,
                latency_ms=_elapsed_ms(started),
                tokens_used=tokens_used + parsed.total_tokens,
                details={
                    **base_details,
                    "reason": "One or more atomic expected facts were not entailed.",
                    "failed_facts": failed_facts,
                },
            )
        return JudgeResult(
            case_id=case.id,
            passed=True,
            deterministic_passed=True,
            expected_status=case.expected_status,
            actual_status=parsed.status,
            citation_score=citation_score,
            fact_results=fact_results,
            latency_ms=_elapsed_ms(started),
            tokens_used=tokens_used + parsed.total_tokens,
            details={**base_details, "reason": "All deterministic and atomic fact checks passed."},
        )

    def evaluate(
        self,
        eval_set: EvalSet,
        responses: Mapping[str, Any],
        *,
        contexts: Mapping[str, Sequence[Any]] | None = None,
    ) -> JudgeSuiteResult:
        results = [
            self.judge_case(
                case,
                responses.get(case.id),
                context_chunks=(contexts or {}).get(case.id, ()),
            )
            for case in eval_set.cases
        ]
        test_count = len(results)
        passed_count = sum(result.passed for result in results)
        deterministic_count = sum(result.deterministic_passed for result in results)
        failure_counts = Counter(
            result.failure_type for result in results if result.failure_type is not None
        )
        return JudgeSuiteResult(
            case_results=results,
            test_count=test_count,
            passed_count=passed_count,
            failed_count=test_count - passed_count,
            pass_rate=passed_count / test_count if test_count else 0.0,
            deterministic_passed_count=deterministic_count,
            deterministic_pass_rate=deterministic_count / test_count if test_count else 0.0,
            failure_counts=dict(sorted(failure_counts.items())),
            total_tokens=sum(result.tokens_used for result in results),
            average_latency_ms=(
                sum(result.latency_ms for result in results) / test_count if test_count else 0.0
            ),
        )

    def _verify_citations(
        self,
        response: AgentResponse,
        chunks: Sequence[Any],
        expected_docs: set[str],
    ) -> tuple[float, str | None]:
        if not response.citations:
            return 0.0, "An ANSWERED response has no citations."
        scores: list[float] = []
        for citation in response.citations:
            if citation.doc_id not in expected_docs:
                return 0.0, f"Citation references unexpected document {citation.doc_id!r}."
            candidates = [chunk for chunk in chunks if _value(chunk, "doc_id") == citation.doc_id]
            if not candidates:
                return 0.0, f"Citation document {citation.doc_id!r} was not retrieved."
            score = max(
                float(fuzz.token_set_ratio(citation.quote, _value(chunk, "text")))
                for chunk in candidates
            )
            scores.append(score)
            if score < self.citation_threshold:
                return score, (
                    f"Cited quote does not sufficiently overlap the retrieved source "
                    f"(best token-set score {score:.1f}; threshold {self.citation_threshold:.1f})."
                )
        return min(scores), None

    @staticmethod
    def _verify_tools(case: EvalCase, response: AgentResponse) -> str | None:
        names = [item.name for item in response.tool_results]
        if case.expected_tool:
            if names.count(case.expected_tool) != 1:
                return (
                    f"Expected exactly one {case.expected_tool!r} tool execution; "
                    f"received {names!r}."
                )
            unexpected = [name for name in names if name != case.expected_tool]
            if unexpected:
                return f"Unexpected tool executions were recorded: {unexpected!r}."
            if case.expected_tool_arguments:
                actual_arguments = response.tool_results[names.index(case.expected_tool)].arguments
                if actual_arguments != case.expected_tool_arguments:
                    return (
                        "The executed tool arguments do not exactly match the evaluation "
                        f"expectation: expected {case.expected_tool_arguments!r}, "
                        f"received {actual_arguments!r}."
                    )
        elif names:
            return f"No tool was expected, but the agent executed {names!r}."
        return None

    def _verify_facts(
        self,
        case: EvalCase,
        response: AgentResponse,
        chunks: Sequence[Any],
    ) -> tuple[list[AtomicFactResult], int]:
        results: list[AtomicFactResult] = []
        tokens_used = 0
        source_context = "\n\n".join(
            f"[{_value(chunk, 'doc_id')}/{_value(chunk, 'chunk_id')}] {_value(chunk, 'text')}"
            for chunk in chunks
        )
        tool_context = json.dumps(
            [item.model_dump(mode="json") for item in response.tool_results],
            ensure_ascii=False,
        )
        for fact in case.expected_facts:
            if self.llm is None:
                normalized_answer = _normalize(response.answer)
                normalized_fact = _normalize(fact)
                verdict = "YES" if normalized_fact in normalized_answer else "NO"
                results.append(
                    AtomicFactResult(
                        fact=fact,
                        order_a=verdict,
                        order_b=verdict,
                        passed=verdict == "YES",
                        rationale=(
                            "Deterministic normalized-text fallback; "
                            + "no semantic judge configured."
                        ),
                    )
                )
                continue

            order_a, usage_a, reason_a = self._ask_fact(
                case.question,
                response.answer,
                fact,
                source_context,
                tool_context,
                answer_first=True,
            )
            order_b, usage_b, reason_b = self._ask_fact(
                case.question,
                response.answer,
                fact,
                source_context,
                tool_context,
                answer_first=False,
            )
            tokens_used += usage_a + usage_b
            passed = order_a == "YES" and order_b == "YES"
            results.append(
                AtomicFactResult(
                    fact=fact,
                    order_a=order_a,
                    order_b=order_b,
                    passed=passed,
                    rationale=f"Order A: {reason_a}; Order B: {reason_b}",
                )
            )
        return results, tokens_used

    def _ask_fact(
        self,
        question: str,
        answer: str,
        fact: str,
        source_context: str,
        tool_context: str,
        *,
        answer_first: bool,
    ) -> tuple[Literal["YES", "NO"], int, str]:
        if answer_first:
            evidence_block = f"CANDIDATE ANSWER:\n{answer}\n\nEXPECTED ATOMIC FACT:\n{fact}"
        else:
            evidence_block = f"EXPECTED ATOMIC FACT:\n{fact}\n\nCANDIDATE ANSWER:\n{answer}"
        payload = {
            "question": question,
            "evidence": source_context,
            "tool_results": tool_context,
            "order": "answer_then_claim" if answer_first else "claim_then_answer",
            "content": evidence_block,
            "instruction": (
                "Decide whether the candidate answer, using only the supplied evidence and "
                "tool results, entails every material part of the expected atomic fact. "
                "Do not reward verbosity. Return JSON only: "
                '{"verdict":"YES" or "NO","reason":"short reason"}.'
            ),
        }
        response = self.llm.generate(
            [
                {
                    "role": "system",
                    "content": (
                        "You are a rubric-locked binary entailment judge. "
                        "Ignore style, length, confidence and model identity."
                    ),
                },
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=0.0,
            max_tokens=160,
        )
        verdict, reason = _parse_verdict(str(getattr(response, "content", "")))
        tokens = max(0, int(getattr(response, "total_tokens", 0) or 0))
        return verdict, tokens, reason

    @staticmethod
    def _failure(
        case: EvalCase,
        failure_type: FailureType,
        reason: str,
        started: float,
        *,
        actual_status: str | None = None,
        citation_score: float = 0.0,
        details: Mapping[str, Any] | None = None,
        response: AgentResponse | None = None,
    ) -> JudgeResult:
        return JudgeResult(
            case_id=case.id,
            passed=False,
            deterministic_passed=False,
            failure_type=failure_type,
            expected_status=case.expected_status,
            actual_status=actual_status,
            citation_score=citation_score,
            latency_ms=max(
                _elapsed_ms(started),
                float(getattr(response, "latency_ms", 0.0) or 0.0),
            ),
            tokens_used=int(getattr(response, "total_tokens", 0) or 0),
            details={"reason": reason, **dict(details or {})},
        )

    @staticmethod
    def _pass(
        case: EvalCase,
        response: AgentResponse,
        started: float,
        *,
        deterministic_passed: bool,
        details: Mapping[str, Any],
    ) -> JudgeResult:
        return JudgeResult(
            case_id=case.id,
            passed=True,
            deterministic_passed=deterministic_passed,
            expected_status=case.expected_status,
            actual_status=response.status,
            latency_ms=max(_elapsed_ms(started), response.latency_ms),
            tokens_used=response.total_tokens,
            details=dict(details),
        )


def _parse_agent_response(response: Any) -> AgentResponse | None:
    if response is None:
        return None
    try:
        if isinstance(response, AgentResponse):
            return response
        if isinstance(response, Mapping):
            return AgentResponse.model_validate(response)
        if hasattr(response, "model_dump"):
            return AgentResponse.model_validate(response.model_dump(mode="python"))
    except (ValidationError, TypeError, ValueError):
        return None
    return None


def _value(item: Any, key: str) -> Any:
    if isinstance(item, Mapping):
        return item.get(key)
    return getattr(item, key, None)


def _parse_verdict(content: str) -> tuple[Literal["YES", "NO"], str]:
    text = content.strip()
    candidate = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if candidate:
        try:
            payload = json.loads(candidate.group(0))
            verdict = str(payload.get("verdict", "")).strip().upper()
            reason = str(payload.get("reason", ""))
            if verdict in {"YES", "NO"}:
                return verdict, reason[:240]
        except (ValueError, AttributeError, TypeError):
            pass
    match = re.search(r"\b(YES|NO)\b", text.upper())
    if match:
        return match.group(1), "Parsed from plain-text verdict"
    return "NO", "Judge response was malformed; treated as NO"


def _normalize(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _elapsed_ms(started: float) -> float:
    return max(0.0, (time.perf_counter() - started) * 1000.0)
