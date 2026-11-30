"""Safe upload handling and shared evaluation helpers for the M6 workbench."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from src.eval_gen import EvalSet
from src.generator import AgentSpec
from src.judge import HybridJudge, JudgeSuiteResult
from src.retriever import HybridRetriever
from src.runtime import AgentRuntime


def safe_upload_name(name: str) -> str:
    """Return a basename, rejecting empty or special path names."""
    candidate = Path(name.replace("\\", "/")).name.strip()
    if candidate in {"", ".", ".."}:
        raise ValueError("Uploaded files must have a non-empty filename.")
    return candidate


def allocate_upload_path(root: str | Path, name: str) -> Path:
    """Create a collision-free destination inside the project upload directory."""
    destination_root = Path(root).expanduser().resolve()
    destination_root.mkdir(parents=True, exist_ok=True)
    filename = safe_upload_name(name)
    candidate = destination_root / filename
    counter = 1
    while candidate.exists():
        candidate = destination_root / f"{Path(filename).stem}_{counter}{Path(filename).suffix}"
        counter += 1
    return candidate


def cleanup_workbench_directory(root: str | Path) -> bool:
    """Delete only a direct ForgeAI workbench child of the system temp directory."""
    candidate = Path(root).expanduser().resolve()
    temp_root = Path(tempfile.gettempdir()).resolve()
    if candidate.parent != temp_root or not candidate.name.startswith("forgeai-workbench-"):
        return False
    shutil.rmtree(candidate, ignore_errors=True)
    return True


def evaluate_agent_spec(
    spec: AgentSpec,
    eval_set: EvalSet,
    retriever: HybridRetriever,
    llm: Any,
    *,
    documents_root: str | Path,
) -> JudgeSuiteResult:
    """Run a locked evaluation suite against one compiled agent version."""
    if not eval_set.generated_before_agent or len(eval_set.cases) != 24:
        raise ValueError("Evaluation requires the original 24-case pre-compilation suite.")

    runtime = AgentRuntime(
        spec,
        retriever,
        llm,
        documents_root=documents_root,
    )
    responses = {}
    contexts = {}
    for case in eval_set.cases:
        contexts[case.id] = retriever.search(case.question, top_k=spec.retriever.top_k)
        responses[case.id] = runtime.ask(case.question)
    return HybridJudge(llm).evaluate(eval_set, responses, contexts=contexts)
