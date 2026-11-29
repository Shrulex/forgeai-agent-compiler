"""Small-corpus lexical retrieval regressions."""

from __future__ import annotations

from src.ingest import DocumentChunk
from src.retriever import HybridRetriever


def test_bm25_returns_token_matches_when_single_document_idf_is_negative() -> None:
    chunk = DocumentChunk(
        chunk_id="single-policy",
        doc_id="policy-doc",
        source_path="policy.txt",
        text=(
            "Annual leave requires manager approval. "
            "Employees submit requests through the HR portal. "
            "Managers review requests before HR records approved leave."
        ),
        chunk_index=0,
        metadata={"file_type": "txt"},
    )
    with HybridRetriever(dense_enabled=False) as retriever:
        retriever.add_chunks([chunk])
        results = retriever.search("Who approves annual leave?", top_k=5)

    assert len(results) == 1
    assert results[0].chunk_id == "single-policy"
    assert results[0].doc_id == "policy-doc"
