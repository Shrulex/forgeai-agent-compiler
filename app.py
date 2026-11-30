"""Streamlit M6 workbench: guided pipeline around ForgeAI's existing compiler stages."""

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
from src.profiler import profile_folder
from src.retriever import HybridRetriever
from src.runtime import AgentRuntime
from src.workbench import safe_upload_name

st.set_page_config(page_title="ForgeAI Workbench", page_icon="⚙️", layout="wide")
st.title("ForgeAI Agent Compiler")
st.caption(
    "Build, ground, compile and query a document-specific agent through the compiler pipeline."
)


def reset_pipeline() -> None:
    for key in (
        "root",
        "ingestion",
        "profile",
        "plan",
        "requirements",
        "groundability",
        "evalset",
        "spec",
        "history",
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
    "Use configured LLM provider for agent generation (requires credentials)", value=False
)
dense = st.checkbox(
    "Enable local dense retrieval (downloads embedding model on first use)", value=False
)
if st.button("Start new project / reset", type="secondary"):
    reset_pipeline()
    st.rerun()

if uploads and brief.strip():
    if st.button("Profile corpus", type="primary"):
        root = Path(tempfile.mkdtemp(prefix="forgeai-workbench-"))
        for item in uploads:
            (root / safe_upload_name(item.name)).write_bytes(item.getvalue())
        ingestion = ingest_folder(root)
        profile = profile_folder(root, ingestion=ingestion)
        st.session_state.root = str(root)
        st.session_state.ingestion = ingestion
        st.session_state.profile = profile
        st.session_state.brief = brief
        for key in ("plan", "requirements", "groundability", "evalset", "spec", "history"):
            st.session_state.pop(key, None)
        st.rerun()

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
        for q in plan.questions:
            answers[q.id] = st.text_input(q.question, help=q.reason)
        audience = st.text_input("Audience", value="General users")
        tone = st.text_input("Response tone", value="Clear and factual")
        submitted = st.form_submit_button("Confirm requirements")
    if submitted:
        answers["audience"] = audience
        answers["tone"] = tone
        plan = conduct_intake(st.session_state.brief, profile, answers=answers)
        st.session_state.plan = plan
        st.session_state.requirements = plan.requirements
        for key in ("groundability", "evalset", "spec"):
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
        guard = st.session_state.get("groundability")
        if guard:
            st.dataframe(
                [item.model_dump() for item in guard.coverage_matrix], use_container_width=True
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
                    if st.button("Ask", disabled=not question.strip()):
                        retriever = HybridRetriever(dense_enabled=dense)
                        retriever.add_chunks(st.session_state.ingestion.chunks)
                        llm = LLMClient(LLMConfig.from_env())
                        try:
                            runtime = AgentRuntime(
                                spec, retriever, llm, documents_root=st.session_state.root
                            )
                            response = runtime.ask(question)
                            st.session_state.history = st.session_state.get("history", []) + [
                                {"question": question, "response": response.model_dump(mode="json")}
                            ]
                        finally:
                            llm.close()
                            retriever.close()
                    for turn in st.session_state.get("history", []):
                        with st.expander(turn["question"], expanded=True):
                            st.json(turn["response"])
else:
    st.info("Upload one or more supported documents and enter a brief to begin.")
