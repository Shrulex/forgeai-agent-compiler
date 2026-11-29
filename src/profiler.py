"""Deterministic, zero-LLM corpus profiling for arbitrary document folders."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from sklearn.feature_extraction.text import TfidfVectorizer

from src.ingest import IngestionResult, ingest_folder


class FileProfile(BaseModel):
    """Compact metadata for one ingested document."""

    doc_id: str
    source_path: str
    file_name: str
    file_type: str
    status: str
    word_count: int = 0
    page_count: int = 0
    row_count: int = 0
    chunk_count: int = 0
    headings: list[str] = Field(default_factory=list)
    columns: dict[str, str] = Field(default_factory=dict)
    numeric_density: float = 0.0
    warnings: list[str] = Field(default_factory=list)


class ChunkingRecommendation(BaseModel):
    """Rule-derived retrieval settings with an auditable explanation."""

    strategy: str
    chunk_size: int
    overlap: int
    retriever_mode: str = "hybrid"
    top_k: int = 5
    rationale: list[str] = Field(default_factory=list)


class CorpusProfile(BaseModel):
    """Serializable corpus summary; never includes full extracted document text."""

    model_config = ConfigDict(extra="forbid")

    root: str
    file_count: int
    extracted_file_count: int
    chunk_count: int
    total_words: int
    file_types: dict[str, int]
    documents: list[FileProfile]
    top_terms: list[str]
    available_capabilities: list[str]
    recommended_tools: list[str]
    chunking: ChunkingRecommendation
    warnings: list[str] = Field(default_factory=list)

    def to_json(self, *, indent: int = 2) -> str:
        return self.model_dump_json(indent=indent)


def profile_folder(
    folder: str | Path,
    *,
    ingestion: IngestionResult | None = None,
) -> CorpusProfile:
    """Profile supported files using M1 extraction and deterministic statistics."""

    root = Path(folder).expanduser().resolve()
    result = ingestion or ingest_folder(root)
    documents: list[FileProfile] = []
    texts: list[str] = []
    for record in result.documents:
        text = record.extracted_text or ""
        words = re.findall(r"\b[\w'-]+\b", text)
        headings = _extract_headings(text, record.file_type)
        numeric_tokens = sum(bool(re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?%?", word)) for word in words)
        documents.append(
            FileProfile(
                doc_id=record.doc_id,
                source_path=record.source_path,
                file_name=record.file_name,
                file_type=record.file_type,
                status=record.status,
                word_count=len(words),
                page_count=record.page_count,
                row_count=record.row_count,
                chunk_count=record.chunk_count,
                headings=headings,
                columns=record.columns,
                numeric_density=round(numeric_tokens / len(words), 4) if words else 0.0,
                warnings=list(record.warnings),
            )
        )
        if text.strip():
            texts.append(text)

    top_terms = _top_tfidf_terms(texts)
    file_types = dict(sorted(Counter(item.file_type for item in documents).items()))
    csv_documents = [item for item in documents if item.file_type == "csv" and item.row_count > 0]
    numeric_csv = [
        item
        for item in csv_documents
        if any(
            dtype.lower().startswith(("int", "float", "uint")) for dtype in item.columns.values()
        )
    ]
    policy_like = bool(
        set(top_terms) & {"policy", "procedure", "clause", "compliance", "eligibility"}
    )
    total_words = sum(item.word_count for item in documents)
    narrative = any(item.file_type in {"pdf", "md", "markdown", "txt"} for item in documents)
    if numeric_csv:
        chunking = ChunkingRecommendation(
            strategy="row",
            chunk_size=512,
            overlap=0,
            rationale=[
                (
                    "Numeric CSV rows are structured records and should remain "
                    "independently addressable."
                ),
                (
                    "CSV lookup and bounded arithmetic are candidates because numeric "
                    "columns are present."
                ),
            ],
        )
    elif policy_like:
        chunking = ChunkingRecommendation(
            strategy="short_policy",
            chunk_size=180,
            overlap=27,
            rationale=[
                "Policy-like lexical signals suggest compact clauses and exact identifiers matter.",
                "Hybrid dense and lexical retrieval preserves semantic and exact-term matching.",
            ],
        )
    else:
        chunking = ChunkingRecommendation(
            strategy="narrative" if narrative else "default",
            chunk_size=512,
            overlap=76,
            rationale=[
                (
                    "Narrative or mixed text benefits from larger overlapping context windows."
                    if narrative
                    else "No strong corpus-specific structure was detected; using safe defaults."
                )
            ],
        )

    capabilities = ["document_question_answering"] if result.chunk_count else []
    extracted_ids = {item.doc_id for item in documents if item.status == "extracted"}
    if len(extracted_ids) > 1:
        capabilities.append("multi_document_synthesis")
    if csv_documents:
        capabilities.append("tabular_lookup")
    if numeric_csv:
        capabilities.append("numeric_analysis")
    return CorpusProfile(
        root=str(root),
        file_count=result.file_count,
        extracted_file_count=result.extracted_file_count,
        chunk_count=result.chunk_count,
        total_words=total_words,
        file_types=file_types,
        documents=documents,
        top_terms=top_terms,
        available_capabilities=capabilities,
        recommended_tools=["csv_lookup", "calculator"] if numeric_csv else [],
        chunking=chunking,
        warnings=list(result.warnings),
    )


def _extract_headings(text: str, file_type: str) -> list[str]:
    headings: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        markdown = re.match(r"^#{1,6}\s+(.+)$", stripped)
        if markdown:
            headings.append(markdown.group(1).strip())
        elif (
            file_type == "pdf"
            and len(stripped) <= 100
            and (stripped.isupper() or stripped.istitle())
        ):
            headings.append(stripped)
    return list(dict.fromkeys(headings))[:100]


def _top_tfidf_terms(texts: list[str], limit: int = 20) -> list[str]:
    if not texts or not any(text.strip() for text in texts):
        return []
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=2_000)
    try:
        matrix = vectorizer.fit_transform(texts)
    except ValueError:
        return []
    ranked = sorted(
        zip(vectorizer.get_feature_names_out(), matrix.mean(axis=0).A1, strict=True),
        key=lambda item: (-float(item[1]), item[0]),
    )
    return [str(term) for term, _score in ranked[:limit]]
