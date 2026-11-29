"""M4 generic runtime and CLI acceptance tests."""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from src.cli import main as cli_main
from src.db import Database
from src.generator import (
    AgentSpec,
    ChunkingConfig,
    OutputContract,
    PromptBlocks,
    RetrieverConfig,
    ToolBinding,
)
from src.ingest import ingest_folder
from src.retriever import RetrievedChunk
from src.runtime import AgentRuntime


class FakeRetriever:
    def __init__(self, chunks: list[RetrievedChunk]) -> None:
        self.chunks = chunks

    def search(self, query: str, *, top_k: int = 5) -> list[RetrievedChunk]:
        return self.chunks[:top_k]


class FakeLLM:
    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)
        self.calls: list[list[dict[str, str]]] = []

    def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> Any:
        self.calls.append(messages)
        content = self.responses.pop(0)
        return SimpleNamespace(
            content=content,
            provider="fake",
            model="test-model",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
            latency_ms=1.0,
        )

    def __enter__(self) -> FakeLLM:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        return None


def _spec(tmp_path: Path, *, tools: list[ToolBinding] | None = None) -> AgentSpec:
    blocks = PromptBlocks(
        identity="You are a policy assistant.",
        scope_boundaries="Only answer questions about the supplied policy.",
        grounding_rules="Use retrieved evidence and exact citations.",
        tool_rules="Use only enabled tools.",
        refusal_protocol="Return UNSUPPORTED when evidence is missing.",
        output_format="Return the required JSON response.",
    )
    selected_tools = tools or []
    spec = AgentSpec(
        version=0,
        agent_role="Policy assistant",
        system_prompt_blocks=blocks,
        system_prompt=blocks.render_xml(),
        chunking=ChunkingConfig(strategy="narrative", size=512, overlap=76),
        retriever=RetrieverConfig(mode="hybrid", top_k=5),
        enabled_tools=selected_tools,
        tool_justifications={tool.name: tool.justification for tool in selected_tools},
        output_contract=OutputContract(),
        eval_set_version="1.0",
        eval_case_count=24,
        compiled_after_evaluation=True,
    )
    spec_path = tmp_path / "agent_v0.json"
    spec_path.write_text(spec.to_json(), encoding="utf-8")
    return AgentSpec.model_validate_json(spec_path.read_text(encoding="utf-8"))


def _chunk(text: str = "Annual leave requires manager approval.") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="chunk-1",
        doc_id="doc-1",
        source_path="policy.txt",
        text=text,
        score=0.1,
        lexical_rank=1,
    )


def _model_answer(
    *,
    status: str = "ANSWERED",
    answer: str = "Manager approval is required.",
    quote: str = "Annual leave requires manager approval.",
    doc_id: str = "doc-1",
    tool_calls: list[dict[str, Any]] | None = None,
) -> str:
    return json.dumps(
        {
            "status": status,
            "answer": answer,
            "citations": [{"doc_id": doc_id, "quote": quote}] if quote else [],
            "tool_calls": tool_calls or [],
        }
    )


def test_runtime_accepts_exact_retrieved_quote(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    llm = FakeLLM([_model_answer()])
    runtime = AgentRuntime(spec, FakeRetriever([_chunk()]), llm)

    response = runtime.ask("Who approves annual leave?")

    assert response.status == "ANSWERED"
    assert response.citations[0].quote == "Annual leave requires manager approval."
    assert response.retrieved_chunk_ids == ["chunk-1"]
    assert response.provider == "fake"
    assert response.total_tokens == 15


def test_runtime_rejects_fabricated_citation(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    llm = FakeLLM([_model_answer(quote="HR approves leave automatically.")])
    runtime = AgentRuntime(spec, FakeRetriever([_chunk()]), llm)

    response = runtime.ask("Who approves annual leave?")

    assert response.status == "UNSUPPORTED"
    assert response.citations == []
    assert "exact quote" in response.answer


def test_runtime_rejects_tool_not_enabled_for_agent(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    response_with_tool = _model_answer(
        tool_calls=[{"name": "calculator", "arguments": {"expression": "1 + 2"}}]
    )
    llm = FakeLLM([response_with_tool])
    runtime = AgentRuntime(spec, FakeRetriever([_chunk()]), llm)

    response = runtime.ask("Calculate 1 + 2.")

    assert response.status == "UNSUPPORTED"
    assert "not enabled" in response.answer


def test_runtime_executes_enabled_calculator_then_validates_final_answer(
    tmp_path: Path,
) -> None:
    spec = _spec(
        tmp_path,
        tools=[ToolBinding(name="calculator", justification="Perform requested arithmetic.")],
    )
    first = _model_answer(
        answer="",
        quote="",
        tool_calls=[{"name": "calculator", "arguments": {"expression": "12 * 4"}}],
    )
    final = _model_answer(answer="The result is 48.")
    llm = FakeLLM([first, final])
    runtime = AgentRuntime(spec, FakeRetriever([_chunk()]), llm)

    response = runtime.ask("What is 12 multiplied by 4?")

    assert response.status == "ANSWERED"
    assert response.tool_results[0].result == 48
    assert len(llm.calls) == 2
    assert response.total_tokens == 30


def test_runtime_confines_csv_tool_to_documents_root(tmp_path: Path) -> None:
    outside = tmp_path / "outside.csv"
    outside.write_text("id,value\n1,secret\n", encoding="utf-8")
    documents = tmp_path / "documents"
    documents.mkdir()
    spec = _spec(
        tmp_path,
        tools=[
            ToolBinding(
                name="csv_lookup",
                justification="Look up the provided inventory rows.",
            )
        ],
    )
    first = _model_answer(
        answer="",
        quote="",
        tool_calls=[{"name": "csv_lookup", "arguments": {"file_path": "../outside.csv"}}],
    )
    runtime = AgentRuntime(
        spec,
        FakeRetriever([_chunk("Inventory rows are in the uploaded file.")]),
        FakeLLM([first]),
        documents_root=documents,
    )

    response = runtime.ask("Look up a row.")

    assert response.status == "UNSUPPORTED"
    assert "inside the documents folder" in response.answer


def test_three_turn_cli_chat_persists_structured_responses_in_sqlite(
    tmp_path: Path,
    monkeypatch,
) -> None:
    documents = tmp_path / "documents"
    documents.mkdir()
    source_text = (
        "Annual leave requires manager approval. "
        "Employees submit requests through the HR portal. "
        "Managers review requests before HR records approved leave."
    )
    (documents / "policy.txt").write_text(source_text, encoding="utf-8")
    source = ingest_folder(documents)
    source_doc_id = source.documents[0].doc_id
    quote = "Annual leave requires manager approval."

    spec = _spec(tmp_path)
    agent_file = tmp_path / "agent_v0.json"
    agent_file.write_text(spec.to_json(), encoding="utf-8")
    db_path = tmp_path / "chat.sqlite"
    questions = iter(
        [
            "Who approves annual leave?",
            "What is required for annual leave?",
            "Who reviews requests?",
            "exit",
        ]
    )
    fake_llm = FakeLLM(
        [
            _model_answer(
                answer="Manager approval is required.",
                quote=quote,
                doc_id=source_doc_id,
            ),
            _model_answer(
                answer="Manager approval is required.",
                quote=quote,
                doc_id=source_doc_id,
            ),
            _model_answer(
                answer="Manager approval is required.",
                quote=quote,
                doc_id=source_doc_id,
            ),
        ]
    )

    import src.cli as cli_module

    monkeypatch.setattr(
        cli_module.LLMConfig,
        "from_env",
        classmethod(lambda cls: object()),
    )
    monkeypatch.setattr(cli_module, "LLMClient", lambda _config: fake_llm)
    stdout = io.StringIO()
    result = cli_main(
        [
            "chat",
            "--agent",
            str(agent_file),
            "--documents",
            str(documents),
            "--db",
            str(db_path),
            "--no-dense",
        ],
        input_fn=lambda _prompt: next(questions),
        output=stdout,
    )

    assert result == 0
    with Database(db_path) as database:
        run_ids = [
            row["run_id"]
            for row in database.connection.execute("SELECT run_id FROM runs")
        ]
        rows = database.get_chat_logs(run_ids[0])
    assert len(rows) == 3
    assert all(row["response"]["status"] == "ANSWERED" for row in rows)
    assert all(row["latency_ms"] >= 0 for row in rows)
    assert all(row["response"]["citations"][0]["quote"] == quote for row in rows)
    assert fake_llm.responses == []
