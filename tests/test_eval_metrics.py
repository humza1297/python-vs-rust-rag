"""Unit tests for IR/groundedness metrics and end-to-end multi-config sweep."""

from __future__ import annotations

import math
from pathlib import Path

from rag_sandbox.eval.metrics import mrr_at_k, ndcg_at_k, percentile, recall_at_k
from rag_sandbox.eval.runner import run_experiment_suite


def test_ir_metrics_deduplicate_chunks_from_same_doc() -> None:
    # Two chunks from doc_a plus one from doc_b; relevant is {doc_a, doc_b}
    retrieved = ["doc_a", "doc_a", "doc_b", "doc_c"]
    relevant = ["doc_a", "doc_b"]

    assert recall_at_k(retrieved, relevant, k=2) == 1.0
    assert mrr_at_k(retrieved, relevant, k=3) == 1.0
    # After dedup: ["doc_a", "doc_b", "doc_c"] -> ideal DCG@2
    expected_ndcg = (1.0 + 1.0 / math.log2(3)) / (1.0 + 1.0 / math.log2(3))
    assert math.isclose(ndcg_at_k(retrieved, relevant, k=2), expected_ndcg, rel_tol=1e-9)


def test_percentile_interpolation() -> None:
    vals = [10.0, 20.0, 30.0, 40.0]
    assert percentile(vals, 50.0) == 25.0
    assert percentile(vals, 0.0) == 10.0
    assert percentile(vals, 100.0) == 40.0


def test_end_to_end_multi_config_sweep_on_golden_dataset(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    out_json = tmp_path / "sweep.json"
    results = run_experiment_suite(
        config_paths=[
            root / "configs" / "baseline_dense.yaml",
            root / "configs" / "hybrid_rrf.yaml",
            root / "configs" / "hybrid_rerank_small_chunks.yaml",
        ],
        corpus_path=root / "data" / "corpus" / "tech_kb.jsonl",
        eval_path=root / "data" / "eval" / "golden_qa.jsonl",
        out_path=out_json,
        warmup=1,
    )
    assert out_json.exists()
    assert len(results) == 3
    for res in results:
        acc = res["accuracy"]
        assert acc["tenant_leak_count"] == 0
        assert acc["recall_at_5"] > 0.75
        assert acc["abstention_pass_rate"] == 1.0
        assert res["latency_ms"]["overall_ms"]["p50"] > 0.0
