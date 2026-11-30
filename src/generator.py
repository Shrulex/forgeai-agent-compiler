"""Declarative version-0 agent compiler with strict tool justification (M3)."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from src.eval_gen import EvalSet
from src.groundability import GroundabilityReport
from src.intake import IntakeRequirements
from src.profiler import CorpusProfile
from tool_registry.registry import TOOL_REGISTRY


class PromptBlocks(BaseModel):
    """The six independently auditable prompt sections used by the runtime."""

    model_config = ConfigDict(extra="forbid")

    identity: str
    scope_boundaries: str
    grounding_rules: str
    tool_rules: str
    refusal_protocol: str
    output_format: str

    def render_xml(self) -> str:
        """Render prompt blocks with escaped content to prevent tag injection."""

        names = (
            "identity",
            "scope_boundaries",
            "grounding_rules",
            "tool_rules",
            "refusal_protocol",
            "output_format",
        )
        return "\n\n".join(
            f"<{name}>\n{html.escape(getattr(self, name), quote=False)}\n</{name}>"
            for name in names
        )


class ChunkingConfig(BaseModel):
    strategy: Literal["row", "short_policy", "narrative", "default"]
    size: int = Field(gt=0)
    overlap: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_overlap(self) -> ChunkingConfig:
        if self.overlap >= self.size:
            raise ValueError("chunk overlap must be smaller than chunk size")
        return self


class RetrieverConfig(BaseModel):
    mode: Literal["hybrid"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=50)
    alpha: float = Field(default=0.5, ge=0.0, le=1.0)


class ToolBinding(BaseModel):
    name: Literal["csv_lookup", "calculator", "open_meteo_weather", "current_date"]
    justification: str = Field(min_length=12)


class OutputContract(BaseModel):
    status_values: list[Literal["ANSWERED", "UNSUPPORTED"]] = ["ANSWERED", "UNSUPPORTED"]
    answer_field: str = "answer"
    citation_fields: list[str] = ["doc_id", "quote"]
    tool_call_fields: list[str] = ["name", "arguments"]
    unsupported_tag: str = "UNSUPPORTED"


class AgentSpec(BaseModel):
    """JSON-safe, runtime-agnostic agent definition emitted by M3."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=0, ge=0)
    agent_role: str
    system_prompt_blocks: PromptBlocks
    system_prompt: str
    chunking: ChunkingConfig
    retriever: RetrieverConfig
    enabled_tools: list[ToolBinding] = Field(default_factory=list)
    tool_justifications: dict[str, str] = Field(default_factory=dict)
    output_contract: OutputContract = Field(default_factory=OutputContract)
    temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    eval_set_version: str
    eval_case_count: int = Field(ge=20)
    compiled_after_evaluation: bool = True

    @model_validator(mode="after")
    def validate_tool_hygiene(self) -> AgentSpec:
        bound = {item.name for item in self.enabled_tools}
        justified = set(self.tool_justifications)
        if bound != justified:
            raise ValueError("Every enabled tool must have exactly one written justification")
        if not self.compiled_after_evaluation:
            raise ValueError("The agent must be compiled after its evaluation set")
        return self

    def to_json(self, *, indent: int = 2) -> str:
        return self.model_dump_json(indent=indent)


def compile_agent_spec(
    requirements: IntakeRequirements,
    profile: CorpusProfile,
    groundability: GroundabilityReport,
    eval_set: EvalSet,
    *,
    llm: Any | None = None,
    prompt_path: str | Path | None = None,
    output_path: str | Path | None = None,
) -> AgentSpec:
    """Compile an agent definition only after a valid 24-case evaluation set exists."""

    if not eval_set.generated_before_agent or len(eval_set.cases) != 24:
        raise ValueError("Compile requires a complete 24-case evaluation set generated first")

    tool_bindings = _select_tools(requirements, groundability)
    blocks = _generate_prompt_blocks(
        requirements,
        profile,
        groundability,
        tool_bindings,
        llm=llm,
        prompt_path=prompt_path,
    )
    spec = AgentSpec(
        version=0,
        agent_role=requirements.agent_role,
        system_prompt_blocks=blocks,
        system_prompt=blocks.render_xml(),
        chunking=ChunkingConfig(
            strategy=profile.chunking.strategy,
            size=profile.chunking.chunk_size,
            overlap=profile.chunking.overlap,
        ),
        retriever=RetrieverConfig(
            mode=profile.chunking.retriever_mode,
            top_k=profile.chunking.top_k,
        ),
        enabled_tools=tool_bindings,
        tool_justifications={item.name: item.justification for item in tool_bindings},
        eval_set_version=eval_set.version,
        eval_case_count=len(eval_set.cases),
        compiled_after_evaluation=True,
    )
    if output_path is not None:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(spec.to_json() + "\n", encoding="utf-8")
    return spec


def _select_tools(
    requirements: IntakeRequirements,
    groundability: GroundabilityReport,
) -> list[ToolBinding]:
    """Bind only tools requested by intake and supported by the coverage matrix."""

    support: dict[str, list[str]] = {}
    for entry in groundability.coverage_matrix:
        if entry.status != "supported":
            continue
        for name in entry.supporting_tools:
            support.setdefault(name, []).append(entry.requirement)

    bindings: list[ToolBinding] = []
    for name in requirements.requested_tools:
        if name not in TOOL_REGISTRY or name not in support:
            continue
        reasons = list(dict.fromkeys(support[name]))
        justification = f"Requested to support these groundable requirements: {', '.join(reasons)}."
        bindings.append(ToolBinding(name=name, justification=justification))
    return bindings


def _generate_prompt_blocks(
    requirements: IntakeRequirements,
    profile: CorpusProfile,
    groundability: GroundabilityReport,
    tools: list[ToolBinding],
    *,
    llm: Any | None,
    prompt_path: str | Path | None,
) -> PromptBlocks:
    if llm is not None:
        generated = _generate_blocks_with_llm(
            llm,
            requirements,
            profile,
            groundability,
            tools,
            prompt_path=prompt_path,
        )
        if generated is not None:
            mandatory = _mandatory_tool_use_rules(tools)
            missing = [rule for rule in mandatory if rule not in generated.tool_rules]
            if missing:
                generated = generated.model_copy(
                    update={
                        "tool_rules": (
                            generated.tool_rules
                            + "\n\nMandatory tool-use requirements:\n- "
                            + "\n- ".join(missing)
                        )
                    }
                )
            return generated
    return _default_prompt_blocks(requirements, tools)


def _concrete_refusal_topics(requirements: IntakeRequirements) -> list[str]:
    """Keep capability labels out of the agent's domain-specific refusal list."""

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
    candidates = [
        *requirements.must_refuse_topics,
        *requirements.flagged_unsupported,
    ]
    result: list[str] = []
    for item in candidates:
        normalized = re.sub(r"[_\W]+", " ", item.casefold()).strip()
        if not normalized or normalized in generic:
            continue
        if normalized.startswith("any request without evidence"):
            continue
        if item not in result:
            result.append(item)
    return result


def _mandatory_tool_use_rules(tools: list[ToolBinding]) -> list[str]:
    """Return non-optional tool rules for tools with deterministic responsibilities."""

    enabled = {item.name for item in tools}
    rules: list[str] = []
    if "csv_lookup" in enabled:
        rules.append(
            "Whenever a request asks for a CSV/table record or field values, you MUST call "
            "csv_lookup with the matching row filters and requested columns before answering. "
            "Do not substitute retrieved CSV chunks for a required CSV lookup."
        )
    if "calculator" in enabled:
        rules.append(
            "Whenever a request asks for arithmetic or a derived numeric result, you MUST call "
            "calculator. Do not calculate totals, differences, percentages, "
            "or other arithmetic mentally."
        )
    return rules


def _default_prompt_blocks(
    requirements: IntakeRequirements,
    tools: list[ToolBinding],
) -> PromptBlocks:
    supported = "\n".join(f"- {item}" for item in requirements.supported_scope) or "- None"
    refusal_topics = _concrete_refusal_topics(requirements)
    refused = (
        "\n".join(f"- {item}" for item in refusal_topics)
        or "- Any request that cannot be supported by the supplied documents or enabled tools"
    )
    allowed_tools = (
        "\n".join(f"- {item.name}: {item.justification}" for item in tools)
        or "- No tools are enabled"
    )
    tool_use_rules = _mandatory_tool_use_rules(tools)
    mandatory_tool_rules = (
        "\nMandatory tool-use requirements:\n- " + "\n- ".join(tool_use_rules)
        if tool_use_rules
        else ""
    )
    return PromptBlocks(
        identity=(
            f"You are {requirements.agent_role}. "
            f"Your audience is {requirements.audience}; use a {requirements.tone} tone."
        ),
        scope_boundaries=(
            f"Operate only within these supported requirements:\n{supported}\n"
            f"Do not extend the scope based on assumptions."
        ),
        grounding_rules=(
            "Answer only from retrieved source chunks. Cite the source document ID and an "
            "exact supporting quote for factual claims. Do not use unsupported background "
            "knowledge or invent missing details."
        ),
        tool_rules=(
            f"Only the following tools may be called, and only for their justified purposes:\n"
            f"{allowed_tools}{mandatory_tool_rules}"
        ),
        refusal_protocol=(
            "When the supplied sources and enabled tools cannot support a request, return "
            "status UNSUPPORTED and briefly identify the missing evidence. "
            f"Known refusal topics:\n{refused}"
        ),
        output_format=(
            'Return a JSON object with status ("ANSWERED" or "UNSUPPORTED"), answer, '
            "citations (doc_id and exact quote), and tool_calls (name and arguments)."
        ),
    )


def _generate_blocks_with_llm(
    llm: Any,
    requirements: IntakeRequirements,
    profile: CorpusProfile,
    groundability: GroundabilityReport,
    tools: list[ToolBinding],
    *,
    prompt_path: str | Path | None,
) -> PromptBlocks | None:
    template_path = (
        Path(prompt_path)
        if prompt_path
        else Path(__file__).resolve().parents[1] / "prompts" / "agent_gen" / "1" / "generate.md"
    )
    try:
        template = template_path.read_text(encoding="utf-8")
    except OSError:
        template = (
            "Return JSON only with identity, scope_boundaries, grounding_rules, tool_rules, "
            "refusal_protocol, output_format. Never exceed the supplied scope or tool list."
        )
    compact_profile = {
        "file_types": profile.file_types,
        "file_count": profile.file_count,
        "top_terms": profile.top_terms[:12],
        "capabilities": profile.available_capabilities,
        "chunking": profile.chunking.model_dump(),
    }
    coverage = [item.model_dump() for item in groundability.coverage_matrix]
    prompt_data = {
        "brief": requirements.brief,
        "agent_role": requirements.agent_role,
        "audience": requirements.audience,
        "tone": requirements.tone,
        "supported_scope": requirements.supported_scope,
        "must_answer_topics": requirements.must_answer_topics,
        "must_refuse_topics": _concrete_refusal_topics(requirements),
        "corpus_profile": compact_profile,
        "coverage_matrix": coverage,
        "allowed_tools": [item.model_dump() for item in tools],
    }
    try:
        response = llm.generate(
            [
                {"role": "system", "content": template},
                {"role": "user", "content": json.dumps(prompt_data, ensure_ascii=False)},
            ],
            temperature=0.0,
            max_tokens=900,
        )
        payload = _extract_json(response.content)
        return PromptBlocks.model_validate(payload)
    except (AttributeError, KeyError, TypeError, ValueError, ValidationError, json.JSONDecodeError):
        return None
    except Exception:
        return None


def _extract_json(content: str) -> dict[str, Any]:
    text = content.strip()
    fenced = re_search_fenced_json(text)
    if fenced is not None:
        payload = json.loads(fenced)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end < start:
            raise ValueError("LLM response did not contain a JSON object")
        payload = json.loads(text[start : end + 1])
    if not isinstance(payload, dict):
        raise ValueError("LLM response must be a JSON object")
    return payload


def re_search_fenced_json(text: str) -> str | None:
    """Extract one JSON object from an optional markdown code fence."""

    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    return match.group(1) if match else None
