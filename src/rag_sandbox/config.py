"""YAML-driven experiment configuration schemas and loader."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator


class ChunkingConfig(BaseModel):
    """Document chunking parameters."""

    chunk_size: int = Field(default=512, gt=0)
    chunk_overlap: int = Field(default=64, ge=0)

    @model_validator(mode="after")
    def _validate_overlap(self) -> ChunkingConfig:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be strictly smaller than chunk_size")
        return self


class EmbeddingConfig(BaseModel):
    """Dense embedding model configuration."""

    provider: Literal["hash_tfidf", "sentence_transformers", "ollama"] = "hash_tfidf"
    model_name: str = "hash-tfidf-384"
    dim: int = Field(default=384, gt=0)
    ollama_base_url: str = "http://localhost:11434"


class RetrievalConfig(BaseModel):
    """Dense, sparse, and hybrid RRF retrieval parameters."""

    mode: Literal["dense", "bm25", "hybrid"] = "hybrid"
    top_k: int = Field(default=5, gt=0)
    candidate_k: int = Field(default=20, gt=0)
    rrf_k: int = Field(default=60, gt=0)
    alpha_dense: float = Field(default=0.5, ge=0.0, le=1.0)
    bm25_k1: float = Field(default=1.5, gt=0.0)
    bm25_b: float = Field(default=0.75, ge=0.0, le=1.0)


class RerankerConfig(BaseModel):
    """Second-stage reranker configuration."""

    provider: Literal["none", "lexical_overlap", "cross_encoder"] = "none"
    model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class PromptConfig(BaseModel):
    """Prompt template and context budget settings."""

    template: Literal["v1_baseline", "v2_grounded_hardened"] = "v2_grounded_hardened"
    max_context_chars: int = Field(default=6000, gt=0)


class GuardrailConfig(BaseModel):
    """Input/output guardrail toggles."""

    enabled: bool = True
    block_on_injection: bool = False


class LLMConfig(BaseModel):
    """Generator LLM configuration."""

    provider: Literal["mock", "ollama", "openai_compat"] = "mock"
    model_name: str = "mock-extractive-v1"
    base_url: str = "http://localhost:11434"
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=256, gt=0)
    mock_ttft_ms: float = Field(default=0.0, ge=0.0)
    mock_decode_ms: float = Field(default=0.0, ge=0.0)


class ExperimentConfig(BaseModel):
    """Top-level configuration describing one RAG experiment variant."""

    name: str
    description: str = ""
    backend: Literal["python"] = "python"
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    reranker: RerankerConfig = Field(default_factory=RerankerConfig)
    prompt: PromptConfig = Field(default_factory=PromptConfig)
    guardrails: GuardrailConfig = Field(default_factory=GuardrailConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)


def load_config(path: str | Path) -> ExperimentConfig:
    """Load and validate an ExperimentConfig from a YAML file."""
    cfg_path = Path(path)
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Expected YAML mapping in {cfg_path}")
    return ExperimentConfig.model_validate(raw)
