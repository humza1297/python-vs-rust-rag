"""Protocol defining the swappable hot-path boundary (Pure Python vs. Rust/PyO3)."""

from __future__ import annotations

from typing import Protocol

from rag_sandbox.schemas import Chunk, DocumentInput, GuardrailResult, SearchHit


class RagHotPathBackend(Protocol):
    """Interface for CPU-bound and security-sensitive RAG pipeline stages."""

    name: str

    def clean_text(self, text: str) -> str:
        """Normalize Unicode, strip invisible characters, and collapse excess whitespace."""
        ...

    def chunk_documents(
        self,
        docs: list[DocumentInput],
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[Chunk]:
        """Clean and split documents into overlapping chunks with exact char offsets."""
        ...

    def build_bm25_index(self, chunks: list[Chunk], k1: float, b: float) -> None:
        """Build or rebuild the sparse BM25 inverted index over the given chunks."""
        ...

    def search_bm25(self, query: str, tenant_id: str, top_k: int) -> list[SearchHit]:
        """Retrieve top_k BM25 hits strictly scoped to tenant_id."""
        ...

    def fuse_rrf(
        self,
        dense_hits: list[SearchHit],
        sparse_hits: list[SearchHit],
        rrf_k: int,
        alpha_dense: float,
        top_k: int,
    ) -> list[SearchHit]:
        """Combine dense and sparse rankings via weighted Reciprocal Rank Fusion."""
        ...

    def scan_input_guardrails(self, text: str, block_on_injection: bool) -> GuardrailResult:
        """Redact PII/secrets and detect prompt-injection patterns on user input."""
        ...

    def postprocess_output(
        self,
        answer: str,
        retrieved_chunks: list[SearchHit],
    ) -> tuple[str, list[str], list[str], GuardrailResult]:
        """Sanitize output PII and validate inline citations against retrieved chunks."""
        ...
