"""Pydantic schemas shared across the RAG pipeline, FastAPI surface, and eval harness."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class DocumentInput(BaseModel):
    """Raw input document submitted for ingestion."""

    doc_id: str
    text: str
    tenant_id: str = "default"
    metadata: dict[str, Any] = Field(default_factory=dict)


class Chunk(BaseModel):
    """Cleaned, indexed chunk derived from a source document."""

    chunk_id: str
    doc_id: str
    tenant_id: str
    text: str
    chunk_index: int
    start_char: int
    end_char: int
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchHit(BaseModel):
    """Retrieved or reranked chunk candidate."""

    chunk_id: str
    doc_id: str
    score: float
    text: str
    source: Literal["dense", "bm25", "hybrid", "reranked"]


class GuardrailResult(BaseModel):
    """Outcome of input or output sanitization and injection checks."""

    sanitized_text: str
    pii_redactions: int = 0
    injection_detected: bool = False
    matched_rules: list[str] = Field(default_factory=list)
    blocked: bool = False


class StageTimings(BaseModel):
    """High-resolution stage-split timings (milliseconds) for one query."""

    guardrails_in_ms: float = 0.0
    embed_ms: float = 0.0
    retrieve_dense_ms: float = 0.0
    retrieve_bm25_ms: float = 0.0
    fusion_ms: float = 0.0
    rerank_ms: float = 0.0
    prompt_build_ms: float = 0.0
    pre_processing_ms: float = 0.0
    ttft_ms: float = 0.0
    decode_ms: float = 0.0
    model_ms: float = 0.0
    guardrails_out_ms: float = 0.0
    citation_verify_ms: float = 0.0
    post_processing_ms: float = 0.0
    overall_ms: float = 0.0


class IngestRequest(BaseModel):
    """Batch ingestion request payload."""

    documents: list[DocumentInput]
    reset: bool = False


class IngestResponse(BaseModel):
    """Batch ingestion summary and timing."""

    documents_ingested: int
    chunks_created: int
    ingest_ms: float
    backend: str


class QueryRequest(BaseModel):
    """RAG query request scoped to a single tenant."""

    query: str
    tenant_id: str = "default"
    top_k: int | None = None


class QueryResponse(BaseModel):
    """Full RAG query response with citations, retrieved chunks, and stage timings."""

    answer: str
    citations: list[str]
    valid_citations: list[str]
    retrieved_chunks: list[SearchHit]
    guardrail_in: GuardrailResult
    guardrail_out: GuardrailResult
    timings_ms: StageTimings
    config_name: str
    backend: str
