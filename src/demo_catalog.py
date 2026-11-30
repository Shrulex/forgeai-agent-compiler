"""Safe registry of synthetic corpora that can be loaded directly in the workbench."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DemoCorpus:
    """Repository-relative source location and suggested scope for a demo corpus."""

    relative_path: str
    brief: str
    description: str


BUILTIN_DEMOS: dict[str, DemoCorpus] = {
    "Demo 1 — HR policies": DemoCorpus(
        relative_path="examples/demo_policy",
        brief=(
            "Build an HR policy assistant that answers employee questions about leave, "
            "expenses, account security and the employee handbook. Cite policy evidence "
            "and refuse requests that the documents do not support."
        ),
        description="HR policy Markdown sources and a synthetic employee-handbook PDF.",
    ),
    "Demo 2 — Procurement": DemoCorpus(
        relative_path="examples/demo_inventory",
        brief=(
            "Build a procurement assistant that answers supported inventory, supplier "
            "quote and purchasing-term questions. Use CSV lookup for stock and price "
            "questions, and calculate totals only from retrieved source values."
        ),
        description="Inventory CSV plus synthetic supplier quote and supplier terms PDFs.",
    ),
    "Demo 3 — Unseen municipal domain": DemoCorpus(
        relative_path="demos/demo_3_unseen/docs",
        brief=(
            "Build a municipal parking and curbside assistant that answers questions "
            "about fictional permits, fees, loading limits and appeal procedures. "
            "Cite the supplied sources and refuse unsupported legal interpretations."
        ),
        description="A fictional parking-permit and curbside-operations corpus.",
    ),
}

SUPPORTED_DEMO_SUFFIXES = {".csv", ".md", ".markdown", ".pdf", ".txt"}


def get_builtin_demo_files(
    demo_name: str,
    *,
    repository_root: str | Path | None = None,
) -> list[tuple[str, bytes]]:
    """Return safe, sorted file payloads for one fixed built-in demo selection."""

    try:
        demo = BUILTIN_DEMOS[demo_name]
    except KeyError as exc:
        raise ValueError(f"Unknown built-in demo: {demo_name}") from exc

    root = (
        Path(repository_root).expanduser().resolve()
        if repository_root is not None
        else Path(__file__).resolve().parents[1]
    )
    corpus_dir = (root / demo.relative_path).resolve()
    if not corpus_dir.is_relative_to(root):
        raise ValueError("Built-in demo path must remain inside the repository.")
    if not corpus_dir.is_dir():
        raise FileNotFoundError(f"Built-in demo corpus does not exist: {corpus_dir}")

    files = [
        path
        for path in corpus_dir.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_DEMO_SUFFIXES
    ]
    files.sort(key=lambda path: path.name.casefold())
    if not files:
        raise FileNotFoundError(f"Built-in demo corpus has no supported files: {corpus_dir}")
    return [(path.name, path.read_bytes()) for path in files]
