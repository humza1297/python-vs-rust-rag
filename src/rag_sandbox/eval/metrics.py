"""Information retrieval, groundedness, safety, and stage-split latency metrics."""

from __future__ import annotations

import math
from typing import Sequence

from rag_sandbox.schemas import StageTimings


def dedup_preserve_order(items: Sequence[str]) -> list[str]:
    """Deduplicate document IDs while preserving first-seen rank order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def recall_at_k(retrieved_doc_ids: Sequence[str], relevant_doc_ids: Sequence[str], k: int) -> float:
    """Binary Recall@k over deduplicated ranked doc IDs."""
    if not relevant_doc_ids:
        return 0.0
    rel = set(relevant_doc_ids)
    ranked = dedup_preserve_order(retrieved_doc_ids)[:k]
    hits = sum(1 for doc_id in ranked if doc_id in rel)
    return hits / len(rel)


def mrr_at_k(retrieved_doc_ids: Sequence[str], relevant_doc_ids: Sequence[str], k: int) -> float:
    """Mean Reciprocal Rank@k over deduplicated ranked doc IDs."""
    if not relevant_doc_ids:
        return 0.0
    rel = set(relevant_doc_ids)
    ranked = dedup_preserve_order(retrieved_doc_ids)[:k]
    for rank, doc_id in enumerate(ranked, start=1):
        if doc_id in rel:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_doc_ids: Sequence[str], relevant_doc_ids: Sequence[str], k: int) -> float:
    """Binary NDCG@k over deduplicated ranked doc IDs."""
    if not relevant_doc_ids:
        return 0.0
    rel = set(relevant_doc_ids)
    ranked = dedup_preserve_order(retrieved_doc_ids)[:k]

    dcg = 0.0
    for rank, doc_id in enumerate(ranked, start=1):
        if doc_id in rel:
            dcg += 1.0 / math.log2(rank + 1.0)

    ideal_hits = min(len(rel), k)
    idcg = sum(1.0 / math.log2(rank + 1.0) for rank in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0.0 else 0.0


def fact_coverage(answer: str, expected_facts: Sequence[str]) -> float:
    """Fraction of expected case-insensitive substrings present in answer."""
    if not expected_facts:
        return 1.0
    ans_lower = answer.lower()
    found = sum(1 for fact in expected_facts if fact.lower() in ans_lower)
    return found / len(expected_facts)


def citation_precision(valid_citations: Sequence[str], all_citations: Sequence[str]) -> float:
    """Fraction of cited chunk IDs that actually appeared in retrieved_chunks."""
    if not all_citations:
        return 1.0
    return len(valid_citations) / len(all_citations)


def percentile(values: Sequence[float], p: float) -> float:
    """Compute linear-interpolated percentile (0 <= p <= 100) for a sequence."""
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (p / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    frac = rank - lo
    return ordered[lo] + frac * (ordered[hi] - ordered[lo])


def summarize_latencies(timings_list: Sequence[StageTimings]) -> dict[str, dict[str, float]]:
    """Aggregate mean, p50, p95, and p99 across all key stage-split timing fields."""
    fields = (
        "pre_processing_ms",
        "ttft_ms",
        "model_ms",
        "post_processing_ms",
        "overall_ms",
    )
    summary: dict[str, dict[str, float]] = {}
    for field in fields:
        vals = [getattr(t, field) for t in timings_list]
        mean_val = (sum(vals) / len(vals)) if vals else 0.0
        summary[field] = {
            "mean": round(mean_val, 3),
            "p50": round(percentile(vals, 50.0), 3),
            "p95": round(percentile(vals, 95.0), 3),
            "p99": round(percentile(vals, 99.0), 3),
        }
    return summary
