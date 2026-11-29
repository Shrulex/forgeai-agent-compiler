"""Hybrid dense + BM25 retrieval with Reciprocal Rank Fusion."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from qdrant_client import QdrantClient, models
from rank_bm25 import BM25Okapi

from src.ingest import DocumentChunk

DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
DEFAULT_VECTOR_SIZE = 384


@dataclass
class RetrievedChunk:
    """A retrieval result with fused score and source ranks."""

    chunk_id: str
    doc_id: str
    source_path: str
    text: str
    score: float
    dense_rank: int | None = None
    lexical_rank: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class HybridRetriever:
    """Qdrant dense retrieval + rank_bm25 lexical retrieval fused with RRF.

    Dense vectors are generated locally through FastEmbed/ONNX. No PyTorch,
    external embedding API, GPU, or hosted vector database is required.
    """

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        collection_name: str | None = None,
        client: QdrantClient | None = None,
        embedding_model: Any | None = None,
        dense_enabled: bool = True,
        rrf_constant: int = 60,
    ) -> None:
        if rrf_constant <= 0:
            raise ValueError("rrf_constant must be positive")
        self.model_name = model_name
        self.collection_name = collection_name or f"forgeai_{uuid.uuid4().hex[:12]}"
        self.client = client or QdrantClient(":memory:")
        self._owns_client = client is None
        self.dense_enabled = dense_enabled
        self.rrf_constant = rrf_constant
        self._embedder = embedding_model
        self._chunks: list[DocumentChunk] = []
        self._bm25: BM25Okapi | None = None
        self._tokens: list[list[str]] = []
        self._collection_created = False

        if self.dense_enabled and self._embedder is None:
            from fastembed import TextEmbedding

            self._embedder = TextEmbedding(model_name=model_name)

        if self.dense_enabled:
            dimension = DEFAULT_VECTOR_SIZE
            if hasattr(self._embedder, "embedding_size"):
                dimension = int(self._embedder.embedding_size)
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=dimension,
                    distance=models.Distance.COSINE,
                ),
            )
            self._collection_created = True

    def __enter__(self) -> HybridRetriever:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self._collection_created:
            try:
                self.client.delete_collection(self.collection_name)
            except Exception:
                pass
            self._collection_created = False
        if self._owns_client:
            self.client.close()

    @property
    def indexed_count(self) -> int:
        return len(self._chunks)

    def add_chunks(self, chunks: Iterable[DocumentChunk]) -> int:
        """Index chunks in Qdrant and construct the parallel BM25 corpus."""

        new_chunks = list(chunks)
        if not new_chunks:
            return 0

        self._chunks.extend(new_chunks)
        self._tokens = [_tokenize(chunk.text) for chunk in self._chunks]
        self._bm25 = BM25Okapi(self._tokens) if self._tokens else None

        if self.dense_enabled:
            texts = [chunk.text for chunk in new_chunks]
            vectors = list(self._embedder.passage_embed(texts))
            if len(vectors) != len(new_chunks):
                raise RuntimeError(
                    "FastEmbed returned a different number of vectors than input chunks"
                )
            points = []
            for chunk, vector in zip(new_chunks, vectors, strict=True):
                payload = {
                    "chunk_id": chunk.chunk_id,
                    "doc_id": chunk.doc_id,
                    "source_path": chunk.source_path,
                    "text": chunk.text,
                    "chunk_index": chunk.chunk_index,
                    "metadata": chunk.metadata,
                }
                points.append(
                    models.PointStruct(
                        id=str(uuid.uuid5(uuid.NAMESPACE_URL, chunk.chunk_id)),
                        vector=vector.tolist(),
                        payload=payload,
                    )
                )
            self.client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True,
            )
        return len(new_chunks)

    def search(self, query: str, *, top_k: int = 5) -> list[RetrievedChunk]:
        """Retrieve and fuse dense and lexical rankings using Reciprocal Rank Fusion."""

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")
        if not query.strip() or not self._chunks:
            return []

        candidate_count = min(len(self._chunks), max(top_k * 4, top_k))
        dense_ranks: dict[str, int] = {}
        lexical_ranks: dict[str, int] = {}
        chunk_by_id = {chunk.chunk_id: chunk for chunk in self._chunks}

        if self.dense_enabled:
            query_vector = next(iter(self._embedder.query_embed(query)))
            response = self.client.query_points(
                collection_name=self.collection_name,
                query=query_vector.tolist(),
                limit=candidate_count,
                with_payload=True,
            )
            for rank, point in enumerate(response.points, start=1):
                payload = point.payload or {}
                chunk_id = str(payload.get("chunk_id", point.id))
                dense_ranks[chunk_id] = rank

        if self._bm25 is not None:
            scores = self._bm25.get_scores(_tokenize(query))
            ranked_indices = sorted(
                range(len(scores)),
                key=lambda index: (-float(scores[index]), index),
            )
            query_token_set = set(_tokenize(query))
            rank = 0
            for index in ranked_indices:
                # BM25 IDF can be negative for tiny corpora (especially one document).
                # Token overlap is the retrieval eligibility check; BM25 still ranks
                # the matching candidates, including those with negative scores.
                if not query_token_set.intersection(self._tokens[index]):
                    continue
                rank += 1
                if rank > candidate_count:
                    break
                lexical_ranks[self._chunks[index].chunk_id] = rank

        candidate_ids = set(dense_ranks) | set(lexical_ranks)
        fused: list[RetrievedChunk] = []
        for chunk_id in candidate_ids:
            chunk = chunk_by_id.get(chunk_id)
            if chunk is None:
                continue
            dense_rank = dense_ranks.get(chunk_id)
            lexical_rank = lexical_ranks.get(chunk_id)
            score = 0.0
            if dense_rank is not None:
                score += 1.0 / (self.rrf_constant + dense_rank)
            if lexical_rank is not None:
                score += 1.0 / (self.rrf_constant + lexical_rank)
            fused.append(
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    doc_id=chunk.doc_id,
                    source_path=chunk.source_path,
                    text=chunk.text,
                    score=score,
                    dense_rank=dense_rank,
                    lexical_rank=lexical_rank,
                    metadata=dict(chunk.metadata),
                )
            )

        fused.sort(key=lambda result: (-result.score, result.chunk_id))
        return fused[:top_k]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[\w-]+", text.casefold())
