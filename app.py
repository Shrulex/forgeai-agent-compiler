"""Streamlit M6 workbench for the complete ForgeAI compiler lifecycle."""

from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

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

st.set_page_config(page_title="ForgeAI Workbench", page_icon="⚙️", layout="wide")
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
        "requirements",
        "groundability",
        "evalset",
        "spec",
        "history",
        "optimization",
        "artifact_paths",
    ):
        st.session_state.pop(key, None)


uploads = st.file_uploader(
    "Upload your corpus (PDF, CSV, TXT, Markdown)",
    type=["pdf", "csv", "txt", "md", "markdown"],
    accept_multiple_files=True,
)
brief = st.text_area(
    "Agent brief", placeholder="Describe the agent's purpose, scope and intended users."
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

if uploads and brief.strip():
    if st.button("Profile corpus", type="primary"):
        previous_root = st.session_state.get("root")
        if previous_root:
            cleanup_workbench_directory(previous_root)
        root = Path(tempfile.mkdtemp(prefix="forgeai-workbench-"))
        for item in uploads:
            destination = allocate_upload_path(root, item.name)
            destination.write_bytes(item.getvalue())
        ingestion = ingest_folder(root)
        profile = profile_folder(root, ingestion=ingestion)
        st.session_state.root = str(root)
        st.session_state.ingestion = ingestion
        st.session_state.profile = profile
        st.session_state.brief = brief
        for key in (
            "plan",
            "requirements",
            "groundability",
            "evalset",
            "spec",
            "history",
            "optimization",
            "artifact_paths",
        ):
            st.session_state.pop(key, None)
        st.rerun()
elif brief.strip() and not uploads:
    st.info("Upload at least one supported document to profile a corpus.")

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
                            *(line.strip() for line in extra_topics.splitlines() if line.strip()),
                        ]
                    )
                ),
                "must_refuse_topics": list(
                    dict.fromkeys(
                        line.strip() for line in refusal_topics.splitlines() if line.strip()
                    )
                ),
            }
        )
        st.session_state.plan = plan
        st.session_state.requirements = requirements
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

    req = st.session_state.get("requirements")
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
                        retriever = HybridRetriever(dense_enabled=dense)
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
                            "Enable the configured LLM provider to use the runtime and evaluation."
                        )
                    for turn in st.session_state.get("history", []):
                        with st.expander(turn["question"], expanded=True):
                            st.json(turn["response"])

                    st.subheader("7 · Hybrid evaluation and bounded optimization")
                    st.caption(
                        "Runs the same locked 24-case suite against the baseline and up to "
                        "three candidate versions. Configure provider credentials before running."
                    )
                    if st.button(
                        "Evaluate and optimize (maximum 3 rounds)",
                        disabled=not use_llm,
                    ):
                        llm = LLMClient(LLMConfig.from_env())
                        retriever = HybridRetriever(dense_enabled=dense)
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

                            result = optimize_agent(
                                spec,
                                evaluator,
                                config=OptimizerConfig(max_iterations=3),
                                llm=llm,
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
