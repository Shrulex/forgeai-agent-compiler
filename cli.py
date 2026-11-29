"""M4 command-line chat runner for any compiled ForgeAI agent."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from src.db import Database
from src.ingest import ingest_folder
from src.llm_client import LLMClient, LLMConfig
from src.retriever import HybridRetriever
from src.runtime import AgentRuntime


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forgeai",
        description="Run a generated ForgeAI agent against a document folder.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    chat = subparsers.add_parser("chat", help="chat with a compiled agent")
    chat.add_argument("--agent", required=True, help="path to agent_v0.json or agent_best.json")
    chat.add_argument(
        "--documents",
        required=True,
        help="folder containing the agent's source files",
    )
    chat.add_argument("--db", default="data/forgeai.db", help="SQLite chat-history database")
    chat.add_argument("--run-id", default=None, help="reuse an existing run ID or create this ID")
    chat.add_argument("--question", default=None, help="ask one question and exit")
    chat.add_argument(
        "--no-dense",
        action="store_true",
        help="use BM25-only retrieval; useful for offline/local CPU execution",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    input_fn: Callable[[str], str] | None = None,
    output: TextIO | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "chat":
        parser.error("unsupported command")

    read_input = input_fn or input
    write_to = output or sys.stdout
    agent_path = Path(args.agent).expanduser().resolve()
    documents_root = Path(args.documents).expanduser().resolve()
    if not agent_path.is_file():
        parser.error(f"agent file does not exist: {agent_path}")
    if not documents_root.is_dir():
        parser.error(f"documents folder does not exist: {documents_root}")

    ingestion = ingest_folder(documents_root)
    if not ingestion.chunks:
        parser.error("the documents folder has no extractable text chunks")
    manifest = ingestion.manifest()

    with (
        Database(args.db) as database,
        HybridRetriever(dense_enabled=not args.no_dense) as retriever,
        LLMClient(LLMConfig.from_env()) as llm,
    ):
        retriever.add_chunks(ingestion.chunks)
        runtime = AgentRuntime(
            agent_path,
            retriever,
            llm,
            documents_root=documents_root,
        )
        selected_run = args.run_id
        if selected_run and database.get_run(selected_run):
            pass
        else:
            selected_run = database.create_run(
                runtime.spec.agent_role,
                runtime.spec.agent_role,
                run_id=selected_run,
                status="chat_ready",
            )
        for document in manifest["documents"]:
            database.add_document(selected_run, document)

        def answer_one(question: str) -> None:
            response = runtime.ask(question)
            payload = response.model_dump(mode="json")
            database.add_chat_log(
                selected_run,
                str(runtime.spec.version),
                question,
                payload,
                latency_ms=response.latency_ms,
            )
            write_to.write(json.dumps(payload, ensure_ascii=False) + "\n")
            write_to.flush()

        if args.question is not None:
            answer_one(args.question)
        else:
            while True:
                try:
                    question = read_input("You> ").strip()
                except (EOFError, KeyboardInterrupt):
                    write_to.write("\n")
                    break
                if question.casefold() in {"exit", "quit"}:
                    break
                if not question:
                    write_to.write("Please enter a question, or type 'exit'.\n")
                    continue
                answer_one(question)
        database.update_run(selected_run, status="chat_completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
