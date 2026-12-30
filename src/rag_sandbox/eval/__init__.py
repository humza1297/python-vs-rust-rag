"""Evaluation metrics and multi-config sweep runner for the RAG sandbox."""

from rag_sandbox.eval.metrics import (
    citation_precision,
    dedup_preserve_order,
    fact_coverage,
    mrr_at_k,
    ndcg_at_k,
    percentile,
    recall_at_k,
    summarize_latencies,
)

__all__ = [
    "citation_precision",
    "dedup_preserve_order",
    "fact_coverage",
    "mrr_at_k",
    "ndcg_at_k",
    "percentile",
    "recall_at_k",
    "summarize_latencies",
]
