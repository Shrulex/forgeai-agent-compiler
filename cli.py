"""ForgeAI CLI for full corpus compilation and generic agent chat."""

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
from src.pipeline import compile_project
from src.retriever import HybridRetriever
from src.runtime import AgentRuntime


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forgeai",
        description="Compile document-grounded agents and run any compiled ForgeAI agent.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    compile_parser = subparsers.add_parser(
        "compile",
        help="run the compiler lifecycle against a corpus folder",
    )
    compile_parser.add_argument("--brief", required=True, help="one-paragraph agent brief")
    compile_parser.add_argument(
        "--docs",
        "--documents",
        dest="documents",
        required=True,
        help="folder containing PDF, CSV, TXT or Markdown source files",
    )
    compile_parser.add_argument(
        "--output",
        default=None,
        help="artifact directory (default: runs/<generated-run-id>)",
    )
    compile_parser.add_argument("--db", default="data/forgeai.db", help="SQLite run database")
    compile_parser.add_argument("--run-id", default=None, help="optional stable run identifier")
    compile_parser.add_argument(
        "--auto-answer",
        action="store_true",
        help="answer corpus-specific intake questions with documented deterministic defaults",
    )
    compile_parser.add_argument(
        "--compile-only",
        action="store_true",
        help="skip runtime scoring and optimization; do not claim a quality score",
    )
    compile_parser.add_argument(
        "--max-iterations",
        type=int,
        choices=range(4),
        default=3,
        help="maximum critic-optimizer rounds (0–3)",
    )
    compile_parser.add_argument(
        "--no-dense",
        action="store_true",
        help="use BM25-only retrieval instead of downloading the ONNX embedding model",
    )

    chat = subparsers.add_parser("chat", help="chat with a compiled agent")
    chat.add_argument("--agent", required=True, help="path to agent_vN.json or agent_best.json")
    chat.add_argument(
        "--docs",
        "--documents",
        dest="documents",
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
    read_input = input_fn or input
    write_to = output or sys.stdout

    if args.command == "compile":
        return _compile(args, read_input=read_input, write_to=write_to)
    if args.command == "chat":
        return _chat(args, read_input=read_input, write_to=write_to)
    parser.error("unsupported command")
    return 2


def _compile(
    args: argparse.Namespace,
    *,
    read_input: Callable[[str], str],
    write_to: TextIO,
) -> int:
    llm = None if args.compile_only else LLMClient(LLMConfig.from_env())
    try:
        result = compile_project(
            brief=args.brief,
            documents_dir=args.documents,
            output_dir=args.output,
            db_path=args.db,
            llm=llm,
            auto_answer=args.auto_answer,
            input_fn=read_input,
            dense_enabled=not args.no_dense,
            evaluate=not args.compile_only,
            max_iterations=args.max_iterations,
            run_id=args.run_id,
            progress=lambda message: write_to.write(message + "\n"),
        )
        write_to.write(f"Run ID: {result.run_id}\n")
        write_to.write(f"Status: {result.status}\n")
        write_to.write(f"Artifacts: {result.output_dir}\n")
        write_to.write(f"Evaluation cases: {len(result.eval_set.cases)}\n")
        if result.optimization is not None:
            best = result.optimization.best_report
            write_to.write(
                f"Best score: {best.passed_count}/{best.test_count} ({best.pass_rate:.1%})\n"
            )
            write_to.write(f"Optimizer stop reason: {result.optimization.stopped_reason}\n")
        else:
            write_to.write(
                "Quality score: NOT MEASURED (compile-only mode; runtime evaluation skipped)\n"
            )
        return 0
    except Exception as exc:
        write_to.write(f"ForgeAI compilation failed: {exc}\n")
        return 1
    finally:
        if llm is not None:
            llm.close()


def _chat(
    args: argparse.Namespace,
    *,
    read_input: Callable[[str], str],
    write_to: TextIO,
) -> int:
    agent_path = Path(args.agent).expanduser().resolve()
    documents_root = Path(args.documents).expanduser().resolve()
    if not agent_path.is_file():
        write_to.write(f"Agent file does not exist: {agent_path}\n")
        return 2
    if not documents_root.is_dir():
        write_to.write(f"Documents folder does not exist: {documents_root}\n")
        return 2

    ingestion = ingest_folder(documents_root)
    if not ingestion.chunks:
        write_to.write("The documents folder has no extractable text chunks.\n")
        return 2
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
