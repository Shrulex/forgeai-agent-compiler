"""CPU FastEmbed + in-memory Qdrant integration test (OceanAI T-DB-02)."""

from __future__ import annotations

import pytest

from src.ingest import DocumentChunk
from src.retriever import DEFAULT_EMBEDDING_MODEL, HybridRetriever


@pytest.mark.integration
def test_fifty_chunks_use_fastembed_and_retrieve_exact_numeric_clause() -> None:
    chunks = [
        DocumentChunk(
            chunk_id=f"chunk-{index:03d}",
            doc_id="policy-corpus",
            source_path=f"policies/policy-{index % 4}.txt",
            text=(
                f"General policy statement {index}. This statement concerns a routine "
                "administrative procedure and does not specify the spare-part retention limit."
            ),
            chunk_index=index,
            metadata={"fixture_index": index},
        )
        for index in range(50)
    ]
    exact_clause = (
        "Policy reference SP-8841 states that the maximum reserve inventory for "
        "hydraulic seal assembly HS-77 is exactly 14 units."
    )
    chunks[23] = DocumentChunk(
        chunk_id="chunk-023",
        doc_id="policy-corpus",
        source_path="policies/spares-policy.txt",
        text=exact_clause,
        chunk_index=23,
        metadata={"section": "Reserve inventory limits"},
    )

    with HybridRetriever(model_name=DEFAULT_EMBEDDING_MODEL) as retriever:
        assert retriever.add_chunks(chunks) == 50
        results = retriever.search(
            "What is the maximum reserve inventory for hydraulic seal assembly HS-77, "
            "policy SP-8841?",
            top_k=3,
        )

    assert retriever.indexed_count == 50
    assert results
    assert results[0].chunk_id == "chunk-023"
    assert "14 units" in results[0].text
