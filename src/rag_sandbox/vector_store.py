"""Tenant-isolated in-memory exact cosine vector store."""

from __future__ import annotations

import numpy as np

from rag_sandbox.schemas import Chunk, SearchHit


class InMemoryVectorStore:
    """Stores L2-normalized float32 embeddings with strict tenant ACL filtering."""

    def __init__(self) -> None:
        self._chunks: list[Chunk] = []
        self._matrix: np.ndarray | None = None

    @property
    def count(self) -> int:
        return len(self._chunks)

    def reset(self) -> None:
        self._chunks = []
        self._matrix = None

    def add(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        """Append chunks and matching normalized embeddings to the store."""
        if not chunks:
            return
        if len(chunks) != embeddings.shape[0]:
            raise ValueError("chunks and embeddings row counts must match")

        arr = np.asarray(embeddings, dtype=np.float32)
        if self._matrix is None:
            self._matrix = arr
        else:
            self._matrix = np.vstack([self._matrix, arr])
        self._chunks.extend(chunks)

    def search(self, query_vec: np.ndarray, tenant_id: str, top_k: int) -> list[SearchHit]:
        """Return top_k cosine hits restricted strictly to tenant_id before ranking."""
        if self._matrix is None or not self._chunks:
            return []

        eligible_indices = [i for i, ch in enumerate(self._chunks) if ch.tenant_id == tenant_id]
        if not eligible_indices:
            return []

        sub_matrix = self._matrix[eligible_indices]
        q = np.asarray(query_vec, dtype=np.float32)
        scores = sub_matrix @ q

        # Deterministic sort: descending score, then ascending chunk_id
        scored_pairs = [
            (float(scores[pos]), eligible_indices[pos])
            for pos in range(len(eligible_indices))
        ]
        scored_pairs.sort(key=lambda pair: (-pair[0], self._chunks[pair[1]].chunk_id))

        return [
            SearchHit(
                chunk_id=self._chunks[idx].chunk_id,
                doc_id=self._chunks[idx].doc_id,
                score=round(score, 6),
                text=self._chunks[idx].text,
                source="dense",
            )
            for score, idx in scored_pairs[:top_k]
        ]
