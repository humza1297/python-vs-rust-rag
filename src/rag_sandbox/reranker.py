"""Second-stage reranking providers (NoOp, LexicalOverlap, CrossEncoder)."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod

from rag_sandbox.config import RerankerConfig
from rag_sandbox.schemas import SearchHit

_WORD_RE = re.compile(r"[a-z0-9]+(?:[._:-][a-z0-9]+)*")


class BaseReranker(ABC):
    """Abstract second-stage reranker."""

    @abstractmethod
    def rerank(self, query: str, hits: list[SearchHit], top_k: int) -> list[SearchHit]:
        """Re-score candidate hits for a query and return top_k."""


class NoOpReranker(BaseReranker):
    """Pass-through reranker returning top_k hits unchanged."""

    def rerank(self, query: str, hits: list[SearchHit], top_k: int) -> list[SearchHit]:
        return hits[:top_k]


class LexicalOverlapReranker(BaseReranker):
    """Lightweight pure-Python query-term coverage + bigram overlap reranker."""

    def rerank(self, query: str, hits: list[SearchHit], top_k: int) -> list[SearchHit]:
        if not hits:
            return []

        q_tokens = _WORD_RE.findall(query.lower())
        q_set = set(q_tokens)
        q_bigrams = set(zip(q_tokens, q_tokens[1:])) if len(q_tokens) > 1 else set()
        q_lower = query.lower().strip()

        scored: list[tuple[float, SearchHit]] = []
        for idx, hit in enumerate(hits):
            text_lower = hit.text.lower()
            d_tokens = _WORD_RE.findall(text_lower)
            d_set = set(d_tokens)
            overlap = (len(q_set & d_set) / len(q_set)) if q_set else 0.0

            d_bigrams = set(zip(d_tokens, d_tokens[1:])) if len(d_tokens) > 1 else set()
            bigram_overlap = (len(q_bigrams & d_bigrams) / len(q_bigrams)) if q_bigrams else 0.0

            exact_bonus = 0.15 if q_lower and q_lower in text_lower else 0.0
            rank_prior = 1.0 / (idx + 1.0)
            blended = 0.55 * overlap + 0.20 * bigram_overlap + exact_bonus + 0.25 * rank_prior
            scored.append((blended, hit))

        scored.sort(key=lambda item: (-item[0], item[1].chunk_id))
        return [
            SearchHit(
                chunk_id=hit.chunk_id,
                doc_id=hit.doc_id,
                score=round(score, 6),
                text=hit.text,
                source="reranked",
            )
            for score, hit in scored[:top_k]
        ]


class CrossEncoderReranker(BaseReranker):
    """Neural cross-encoder reranker via sentence-transformers (requires [ml] extra)."""

    def __init__(self, model_name: str) -> None:
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise RuntimeError(
                "CrossEncoderReranker requires the [ml] extra: pip install -e '.[ml]'"
            ) from exc
        self._model = CrossEncoder(model_name)

    def rerank(self, query: str, hits: list[SearchHit], top_k: int) -> list[SearchHit]:
        if not hits:
            return []
        pairs = [(query, h.text) for h in hits]
        scores = self._model.predict(pairs)
        scored = sorted(
            zip(scores, hits),
            key=lambda item: (-float(item[0]), item[1].chunk_id),
        )
        return [
            SearchHit(
                chunk_id=hit.chunk_id,
                doc_id=hit.doc_id,
                score=round(float(score), 6),
                text=hit.text,
                source="reranked",
            )
            for score, hit in scored[:top_k]
        ]


def create_reranker(cfg: RerankerConfig) -> BaseReranker:
    """Instantiate configured reranker."""
    if cfg.provider == "none":
        return NoOpReranker()
    if cfg.provider == "lexical_overlap":
        return LexicalOverlapReranker()
    if cfg.provider == "cross_encoder":
        return CrossEncoderReranker(model_name=cfg.model_name)
    raise ValueError(f"Unsupported reranker provider: {cfg.provider}")
