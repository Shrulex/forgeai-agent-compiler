"""Streamlit M6 workbench for the complete ForgeAI compiler lifecycle."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import streamlit as st

from src.db import Database
from src.demo_catalog import BUILTIN_DEMOS, get_builtin_demo_files
from src.eval_gen import generate_eval_set
from src.generator import compile_agent_spec
from src.groundability import check_groundability
from src.ingest import ingest_folder
from src.intake import conduct_intake
from src.llm_client import LLMClient, LLMConfig
from src.optimizer import OptimizerConfig, optimize_agent
from src.profiler import profile_folder
from src.reporter import write_optimizer_artifacts
from src.retriever import HybridRetriever
from src.runtime import AgentRuntime
from src.workbench import (
    allocate_upload_path,
    cleanup_workbench_directory,
    evaluate_agent_spec,
)
from tool_registry.registry import TOOL_REGISTRY

st.set_page_config(page_title="ForgeAI Workbench", page_icon="⚙️", layout="wide")


@st.cache_resource(max_entries=2)
def _cached_embedding_model():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name="BAAI/bge-small-en-v1.5")


def _create_retriever(dense_enabled: bool) -> HybridRetriever:
    if dense_enabled:
        return HybridRetriever(
            dense_enabled=True,
            embedding_model=_cached_embedding_model(),
        )
    return HybridRetriever(dense_enabled=False)


st.title("ForgeAI Agent Compiler")
st.caption(
    "Build, ground, compile, evaluate and query a document-specific agent "
    "through the compiler pipeline."
)


def reset_pipeline() -> None:
    """Clear all project state and remove temporary corpus data."""
    previous_root = st.session_state.get("root")
    if previous_root:
        cleanup_workbench_directory(previous_root)
    for key in (
        "root",
        "brief",
        "ingestion",
        "profile",
        "plan",
        "intake_requirements",
        "groundability",
        "evalset",
        "spec",
        "history",
        "optimization",
        "artifact_paths",
        "run_id",
        "generic_chat_history",
    ):
        st.session_state.pop(key, None)


factory_tab, audit_tab, chat_tab, diagnostics_tab = st.tabs(
    [
        "1 · Factory Compiler",
        "2 · Evaluation & Diff Audit",
        "3 · Generic Chat Runner",
        "4 · System Diagnostics",
    ]
)


def _apply_builtin_demo_brief() -> None:
    selected = st.session_state.get("corpus_source", "Upload my own files")
    demo = BUILTIN_DEMOS.get(selected)
    st.session_state["agent_brief"] = demo.brief if demo else ""


with factory_tab:
    if "agent_brief" not in st.session_state:
        st.session_state["agent_brief"] = ""
    source_choice = st.selectbox(
        "Corpus source",
        options=["Upload my own files", *BUILTIN_DEMOS],
        key="corpus_source",
        on_change=_apply_builtin_demo_brief,
    )
    if source_choice == "Upload my own files":
        uploads = st.file_uploader(
            "Upload your corpus (PDF, CSV, TXT, Markdown)",
            type=["pdf", "csv", "txt", "md", "markdown"],
            accept_multiple_files=True,
        )
        source_files = [(item.name, item.getvalue()) for item in (uploads or [])]
    else:
        source_files = get_builtin_demo_files(source_choice)
        st.info(f"Loaded the built-in {source_choice} sample corpus.")
        st.caption(
            "These synthetic example documents are bundled with ForgeAI. "
            "You can edit the suggested brief before profiling."
        )
    brief = st.text_area(
        "Agent brief",
        key="agent_brief",
        placeholder="Describe the agent's purpose, scope and intended users.",
    )
    use_llm = st.checkbox(
        "Use the configured LLM provider for agent generation, runtime and evaluation",
        value=False,
    )
    dense = st.checkbox(
        "Enable local dense retrieval (downloads an embedding model on first use)", value=False
    )
    if st.button("Start new project / reset", type="secondary"):
        reset_pipeline()
        st.rerun()

    if source_files and brief.strip():
        if st.button("Profile corpus", type="primary"):
            previous_root = st.session_state.get("root")
            if previous_root:
                cleanup_workbench_directory(previous_root)
            root = Path(tempfile.mkdtemp(prefix="forgeai-workbench-"))
            for file_name, file_content in source_files:
                destination = allocate_upload_path(root, file_name)
                destination.write_bytes(file_content)
            ingestion = ingest_folder(root)
            profile = profile_folder(root, ingestion=ingestion)
            st.session_state.root = str(root)
            st.session_state.ingestion = ingestion
            st.session_state.profile = profile
            st.session_state.brief = brief
            database_path = os.getenv("FORGEAI_DB_PATH", "data/forgeai.db")
            with Database(database_path) as database:
                run_id = database.create_run(
                    profile.root,
                    brief,
                    status="profiled",
                )
                for document in ingestion.manifest()["documents"]:
                    database.add_document(run_id, document)
            st.session_state.run_id = run_id
            st.session_state.db_path = database_path
            for key in (
                "plan",
                "intake_requirements",
                "groundability",
                "evalset",
                "spec",
                "history",
                "optimization",
                "artifact_paths",
                "generic_chat_history",
            ):
                st.session_state.pop(key, None)
            st.rerun()
    elif brief.strip() and not source_files:
        st.info("Choose a built-in demo corpus or upload at least one supported document.")

    profile = st.session_state.get("profile")
    if profile:
        st.subheader("1 · Corpus profile")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Files", profile.file_count)
        c2.metric("Extracted", profile.extracted_file_count)
        c3.metric("Chunks", profile.chunk_count)
        c4.metric("Words", profile.total_words)
        st.write("Detected terms:", ", ".join(profile.top_terms))
        st.json(profile.model_dump(mode="json"))
        if profile.warnings:
            st.warning("\n".join(profile.warnings))
        if st.session_state.ingestion.skipped_files:
            st.warning("Skipped files")
            st.json(st.session_state.ingestion.skipped_files)

        st.subheader("2 · Requirements intake")
        plan = conduct_intake(st.session_state.brief, profile)
        with st.form("requirements"):
            answers = {}
            for question in plan.questions:
                answers[question.id] = st.text_input(question.question, help=question.reason)
            audience = st.text_input("Audience", value="General users")
            tone = st.text_input("Response tone", value="Clear and factual")
            extra_topics = st.text_area(
                "Additional topics the agent must answer (one per line)", value=""
            )
            refusal_topics = st.text_area(
                "Topics the agent must always refuse (one per line)", value=""
            )
            selected_tools = st.multiselect(
                "Requested tools (only evidence-justified tools will be enabled)",
                options=profile.recommended_tools,
                default=profile.recommended_tools,
            )
            submitted = st.form_submit_button("Confirm requirements")
        if submitted:
            answers["audience"] = audience
            answers["tone"] = tone
            plan = conduct_intake(st.session_state.brief, profile, answers=answers)
            if answers.get("tabular_scope", "").strip():
                selected_tools = [
                    tool for tool in selected_tools if tool in plan.requirements.requested_tools
                ]
            requirements = plan.requirements.model_copy(
                update={
                    "must_answer_topics": list(
                        dict.fromkeys(
                            [
                                *plan.requirements.must_answer_topics,
                                *(
                                    line.strip()
                                    for line in extra_topics.splitlines()
                                    if line.strip()
                                ),
                            ]
                        )
                    ),
                    "must_refuse_topics": list(
                        dict.fromkeys(
                            line.strip() for line in refusal_topics.splitlines() if line.strip()
                        )
                    ),
                    "requested_tools": selected_tools,
                }
            )
            st.session_state.plan = plan
            st.session_state.intake_requirements = requirements
            for key in (
                "groundability",
                "evalset",
                "spec",
                "history",
                "optimization",
                "artifact_paths",
            ):
                st.session_state.pop(key, None)
            st.rerun()

        req = st.session_state.get("intake_requirements")
        if req:
            st.json(req.model_dump(mode="json"))
            st.subheader("3 · Groundability guard")
            if st.button("Run evidence coverage guard"):
                st.session_state.groundability = check_groundability(
                    req, profile, st.session_state.ingestion
                )
                st.session_state.pop("evalset", None)
                st.session_state.pop("spec", None)
                st.session_state.pop("optimization", None)
                st.session_state.pop("artifact_paths", None)
            guard = st.session_state.get("groundability")
            if guard:
                st.dataframe(
                    [item.model_dump() for item in guard.coverage_matrix],
                    use_container_width=True,
                )
                if guard.flagged_unsupported:
                    st.warning("Unsupported scope items are flagged and should be refused.")
                st.json(guard.model_dump(mode="json"))
                st.subheader("4 · Evaluation set (generated before agent compilation)")
                if st.button("Generate 24-case evaluation suite"):
                    llm = LLMClient(LLMConfig.from_env()) if use_llm else None
                    try:
                        evalset = generate_eval_set(
                            st.session_state.ingestion.chunks,
                            req,
                            profile,
                            groundability=guard,
                            llm=llm,
                            output_path=Path(st.session_state.root) / "eval_set.json",
                        )
                        st.session_state.evalset = evalset
                        st.session_state.pop("spec", None)
                        st.session_state.pop("optimization", None)
                        st.session_state.pop("artifact_paths", None)
                    finally:
                        if llm:
                            llm.close()
                evalset = st.session_state.get("evalset")
                if evalset:
                    st.metric("Test cases generated", len(evalset.cases))
                    st.json(evalset.model_dump(mode="json"))
                    st.download_button(
                        "Download evaluation JSON",
                        evalset.model_dump_json(indent=2),
                        "eval_set.json",
                        "application/json",
                    )
                    st.subheader("5 · Compile agent")
                    if st.button("Compile agent specification"):
                        llm = LLMClient(LLMConfig.from_env()) if use_llm else None
                        try:
                            spec = compile_agent_spec(
                                req,
                                profile,
                                guard,
                                evalset,
                                llm=llm,
                                output_path=Path(st.session_state.root) / "agent_v0.json",
                            )
                            st.session_state.spec = spec
                            if st.session_state.get("run_id"):
                                with Database(st.session_state.db_path) as database:
                                    database.update_run(
                                        st.session_state.run_id,
                                        status="compiled",
                                        best_version="agent_v0",
                                    )
                            st.session_state.pop("history", None)
                            st.session_state.pop("optimization", None)
                            st.session_state.pop("artifact_paths", None)
                        finally:
                            if llm:
                                llm.close()
                    spec = st.session_state.get("spec")
                    if spec:
                        st.success("Agent specification compiled.")
                        st.json(spec.model_dump(mode="json"))
                        st.download_button(
                            "Download agent specification",
                            spec.to_json(),
                            "agent_v0.json",
                            "application/json",
                        )
                        st.subheader("6 · Runtime")
                        question = st.text_input("Ask the compiled agent")
                        ask_disabled = not question.strip() or not use_llm
                        if st.button("Ask", disabled=ask_disabled):
                            retriever = _create_retriever(dense)
                            llm = LLMClient(LLMConfig.from_env())
                            try:
                                retriever.add_chunks(st.session_state.ingestion.chunks)
                                runtime = AgentRuntime(
                                    spec,
                                    retriever,
                                    llm,
                                    documents_root=st.session_state.root,
                                )
                                response = runtime.ask(question)
                                if st.session_state.get("run_id"):
                                    with Database(st.session_state.db_path) as database:
                                        database.add_chat_log(
                                            st.session_state.run_id,
                                            str(spec.version),
                                            question,
                                            response.model_dump(mode="json"),
                                            latency_ms=response.latency_ms,
                                        )
                                st.session_state.history = st.session_state.get("history", []) + [
                                    {
                                        "question": question,
                                        "response": response.model_dump(mode="json"),
                                    }
                                ]
                            finally:
                                llm.close()
                                retriever.close()
                        if not use_llm:
                            st.info(
                                "Enable the configured LLM provider to use the runtime "
                                "and evaluation."
                            )
                        for turn in st.session_state.get("history", []):
                            with st.expander(turn["question"], expanded=True):
                                st.json(turn["response"])

                        st.subheader("7 · Hybrid evaluation and bounded optimization")
                        st.caption(
                            "Runs the same locked 24-case suite against the baseline and up to "
                            "three candidate versions. Configure provider credentials "
                            "before running."
                        )
                        if st.button(
                            "Evaluate and optimize (maximum 3 rounds)",
                            disabled=not use_llm,
                        ):
                            llm = LLMClient(LLMConfig.from_env())
                            retriever = _create_retriever(dense)
                            try:
                                retriever.add_chunks(st.session_state.ingestion.chunks)

                                def evaluator(candidate, _iteration):
                                    return evaluate_agent_spec(
                                        candidate,
                                        evalset,
                                        retriever,
                                        llm,
                                        documents_root=st.session_state.root,
                                    )

                                with Database(st.session_state.db_path) as database:
                                    result = optimize_agent(
                                        spec,
                                        evaluator,
                                        config=OptimizerConfig(max_iterations=3),
                                        llm=llm,
                                        database=database,
                                        run_id=st.session_state.run_id,
                                    )
                                artifact_dir = Path(st.session_state.root) / "artifacts"
                                paths = write_optimizer_artifacts(result, artifact_dir)
                                st.session_state.optimization = result
                                st.session_state.artifact_paths = {
                                    key: str(path) for key, path in paths.items()
                                }
                            except Exception as exc:
                                st.error(f"Evaluation did not complete: {exc}")
                            finally:
                                retriever.close()
                                llm.close()

                        optimization = st.session_state.get("optimization")
                        if optimization:
                            best = optimization.best_report
                            m1, m2, m3, m4 = st.columns(4)
                            m1.metric("Best pass rate", f"{best.pass_rate:.1%}")
                            m2.metric(
                                "Passed cases",
                                f"{best.passed_count}/{best.test_count}",
                            )
                            m3.metric(
                                "Deterministic pass rate",
                                f"{best.deterministic_pass_rate:.1%}",
                            )
                            m4.metric("Judge tokens", optimization.total_tokens)
                            st.write("Stop reason:", optimization.stopped_reason)
                            st.dataframe(
                                [item.model_dump(mode="json") for item in optimization.iterations],
                                use_container_width=True,
                            )
                            artifact_names = {
                                "iteration_logs": "iteration_logs.json",
                                "agent_best": "agent_best.json",
                                "final_report": "final_report.md",
                            }
                            mime_types = {
                                "iteration_logs": "application/json",
                                "agent_best": "application/json",
                                "final_report": "text/markdown",
                            }
                            for key, filename in artifact_names.items():
                                path = Path(st.session_state.artifact_paths[key])
                                st.download_button(
                                    f"Download {filename}",
                                    path.read_bytes(),
                                    filename,
                                    mime_types[key],
                                )
    else:
        st.info("Upload one or more supported documents and enter a brief to begin.")


with audit_tab:
    st.header("Evaluation and Diff Audit")
    optimization = st.session_state.get("optimization")
    if optimization:
        best = optimization.best_report
        metric_a, metric_b, metric_c = st.columns(3)
        metric_a.metric("Best pass rate", f"{best.pass_rate:.1%}")
        metric_b.metric("Passed cases", f"{best.passed_count}/{best.test_count}")
        metric_c.metric("Judge tokens", optimization.total_tokens)
        st.write("Stop reason:", optimization.stopped_reason)
        st.subheader("Iteration scorecards")
        st.dataframe(
            [item.model_dump(mode="json") for item in optimization.iterations],
            use_container_width=True,
        )
        st.subheader("Pareto frontier")
        st.dataframe(
            [item.model_dump(mode="json") for item in optimization.pareto_frontier],
            use_container_width=True,
        )
        for key, filename, mime_type in (
            ("iteration_logs", "iteration_logs.json", "application/json"),
            ("agent_best", "agent_best.json", "application/json"),
            ("final_report", "final_report.md", "text/markdown"),
        ):
            artifact_path = Path(st.session_state.artifact_paths[key])
            st.download_button(
                f"Download {filename}",
                artifact_path.read_bytes(),
                filename,
                mime_type,
                key=f"audit_{key}",
            )
    else:
        st.info(
            "Run the hybrid evaluation and bounded optimizer in the Factory Compiler tab "
            "to populate iteration scorecards, diffs and the honest final report."
        )
        evalset = st.session_state.get("evalset")
        if evalset:
            st.metric("Locked evaluation cases", len(evalset.cases))
            st.json(evalset.category_counts)
        spec = st.session_state.get("spec")
        if spec:
            st.write("Compiled baseline agent")
            st.json(
                {
                    "version": spec.version,
                    "enabled_tools": [item.model_dump(mode="json") for item in spec.enabled_tools],
                    "eval_set_version": spec.eval_set_version,
                    "eval_case_count": spec.eval_case_count,
                }
            )

with chat_tab:
    st.header("Generic Chat Runner")
    runner_spec = st.session_state.get("spec")
    runner_ingestion = st.session_state.get("ingestion")
    if runner_spec is None or runner_ingestion is None:
        st.info("Compile an agent in the Factory Compiler tab before starting a chat.")
    else:
        st.caption(
            "This runner loads the current declarative agent specification and uses only "
            "its declared tools and the uploaded source corpus."
        )
        runner_question = st.text_input(
            "Question for the compiled agent",
            key="generic_runner_question",
        )
        if st.button(
            "Run generic agent",
            key="generic_runner_submit",
            disabled=not bool(runner_question.strip()) or not use_llm,
        ):
            runner_retriever = _create_retriever(dense)
            runner_llm = LLMClient(LLMConfig.from_env())
            try:
                runner_retriever.add_chunks(runner_ingestion.chunks)
                runner = AgentRuntime(
                    runner_spec,
                    runner_retriever,
                    runner_llm,
                    documents_root=st.session_state.root,
                )
                answer = runner.ask(runner_question)
                st.session_state.generic_chat_history = st.session_state.get(
                    "generic_chat_history", []
                ) + [
                    {
                        "question": runner_question,
                        "response": answer.model_dump(mode="json"),
                    }
                ]
            except Exception as exc:
                st.error(f"Chat request failed: {exc}")
            finally:
                runner_llm.close()
                runner_retriever.close()
        if not use_llm:
            st.info("Enable the configured LLM provider in Factory Compiler to run chat.")
        for turn in st.session_state.get("generic_chat_history", []):
            with st.chat_message("user"):
                st.write(turn["question"])
            with st.chat_message("assistant"):
                st.write(turn["response"]["answer"])
                st.caption(f"Status: {turn['response']['status']}")
                with st.expander("Citations and tool trace"):
                    st.json(
                        {
                            "citations": turn["response"]["citations"],
                            "tool_results": turn["response"]["tool_results"],
                            "retrieved_chunk_ids": turn["response"]["retrieved_chunk_ids"],
                        }
                    )

with diagnostics_tab:
    st.header("System Diagnostics")
    config = LLMConfig.from_env()
    provider_settings = config.providers[config.provider]
    secret_present = bool(provider_settings.api_key)
    left, right, third = st.columns(3)
    left.metric("Configured provider", config.provider)
    right.metric("Configured model", provider_settings.model)
    third.metric("Provider credential", "Present" if secret_present else "Not detected")
    st.caption("Credential values are never displayed or written into diagnostics.")
    st.subheader("Tool registry")
    st.dataframe(
        [
            {
                "tool": name,
                "description": metadata.description,
                "schema": metadata.parameters,
            }
            for name, metadata in TOOL_REGISTRY.items()
        ],
        use_container_width=True,
    )
    st.subheader("Current project state")
    diagnostics = {
        "corpus_loaded": st.session_state.get("profile") is not None,
        "compiled_agent": st.session_state.get("spec") is not None,
        "evaluation_set_locked": st.session_state.get("evalset") is not None,
        "optimization_complete": st.session_state.get("optimization") is not None,
        "dense_retrieval_requested": dense,
        "provider_credential_detected": secret_present,
    }
    st.json(diagnostics)
    database_path = Path(os.getenv("FORGEAI_DB_PATH", "data/forgeai.db"))
    if database_path.is_file():
        with Database(database_path) as database:
            runs = database.connection.execute(
                """
                SELECT run_id, domain_name, status, best_score, best_version,
                       total_tokens, created_at
                FROM runs
                ORDER BY created_at DESC
                LIMIT 50
                """
            ).fetchall()
        st.subheader("Recent persisted runs")
        if runs:
            st.dataframe([dict(row) for row in runs], use_container_width=True)
        else:
            st.info("The local run database has no recorded compilations yet.")
    else:
        st.info("No SQLite run history exists yet. CLI compiles persist runs to data/forgeai.db.")
