"""FastAPI HTTP interface for the RAG evaluation sandbox."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from rag_sandbox.config import ExperimentConfig, load_config
from rag_sandbox.pipeline import RAGPipeline
from rag_sandbox.schemas import IngestRequest, IngestResponse, QueryRequest, QueryResponse

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "hybrid_rrf.yaml"


def create_app(config_path: str | Path | None = None) -> FastAPI:
    """Create a FastAPI app bound to a configured RAGPipeline."""
    resolved_path = config_path or os.getenv("RAG_CONFIG_PATH") or DEFAULT_CONFIG_PATH
    cfg: ExperimentConfig = load_config(resolved_path)
    pipeline = RAGPipeline(cfg)

    application = FastAPI(
        title="RAG Evaluation Sandbox",
        version="0.1.0",
        description="Instrumented Pure Python RAG service for accuracy, latency, and security evaluation.",
    )
    application.state.pipeline = pipeline

    @application.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "config_name": pipeline.config.name,
            "backend": pipeline.backend.name,
            "chunks_indexed": pipeline.chunks_indexed,
        }

    @application.get("/config")
    def get_config() -> dict[str, Any]:
        return pipeline.config.model_dump()

    @application.post("/ingest", response_model=IngestResponse)
    def ingest(payload: IngestRequest) -> IngestResponse:
        return pipeline.ingest(payload.documents, reset=payload.reset)

    @application.post("/query", response_model=QueryResponse)
    def query(payload: QueryRequest) -> QueryResponse:
        return pipeline.query(payload)

    return application


app = create_app()
