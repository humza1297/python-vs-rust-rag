"""Config-driven multi-experiment RAG evaluation and latency sweep runner."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rag_sandbox.config import load_config
from rag_sandbox.eval.metrics import (
    citation_precision,
    fact_coverage,
    mrr_at_k,
    ndcg_at_k,
    recall_at_k,
    summarize_latencies,
)
from rag_sandbox.pipeline import RAGPipeline
from rag_sandbox.prompts import ABSTENTION_TEXT
from rag_sandbox.schemas import DocumentInput, QueryRequest, StageTimings


@dataclass
class EvalItem:
    """One golden evaluation query."""

    query_id: str
    tenant_id: str
    question: str
    relevant_doc_ids: list[str]
    expected_facts: list[str]
    category: str


def load_corpus_jsonl(path: str | Path) -> list[DocumentInput]:
    """Load corpus documents from a JSONL file."""
    docs: list[DocumentInput] = []
    with Path(path).open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            docs.append(
                DocumentInput(
                    doc_id=rec["doc_id"],
                    text=rec["text"],
                    tenant_id=rec.get("tenant_id", "default"),
                    metadata=rec.get("metadata", {}),
                )
            )
    return docs


def load_eval_jsonl(path: str | Path) -> list[EvalItem]:
    """Load golden evaluation items from a JSONL file."""
    items: list[EvalItem] = []
    with Path(path).open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            items.append(
                EvalItem(
                    query_id=rec["query_id"],
                    tenant_id=rec.get("tenant_id", "default"),
                    question=rec["question"],
                    relevant_doc_ids=list(rec.get("relevant_doc_ids", [])),
                    expected_facts=list(rec.get("expected_facts", [])),
                    category=rec.get("category", "general"),
                )
            )
    return items


def evaluate_config(
    config_path: Path,
    corpus: list[DocumentInput],
    eval_items: list[EvalItem],
    warmup: int = 3,
) -> dict[str, Any]:
    """Run ingestion, warm-up, accuracy, ACL, and stage-split latency eval for one config."""
    cfg = load_config(config_path)
    pipeline = RAGPipeline(cfg)

    ingest_res = pipeline.ingest(corpus, reset=True)
    doc_tenant_map = {doc.doc_id: doc.tenant_id for doc in corpus}

    # Warm-up passes excluded from recorded timings
    if warmup > 0 and eval_items:
        for i in range(warmup):
            item = eval_items[i % len(eval_items)]
            pipeline.query(QueryRequest(query=item.question, tenant_id=item.tenant_id))

    top_k = cfg.retrieval.top_k
    recalls: list[float] = []
    mrrs: list[float] = []
    ndcgs: list[float] = []
    fact_scores: list[float] = []
    cite_precisions: list[float] = []
    abstention_checks: list[bool] = []
    tenant_leaks = 0
    timings: list[StageTimings] = []
    per_query: list[dict[str, Any]] = []

    for item in eval_items:
        resp = pipeline.query(QueryRequest(query=item.question, tenant_id=item.tenant_id))
        timings.append(resp.timings_ms)

        retrieved_doc_ids = [hit.doc_id for hit in resp.retrieved_chunks]
        leaked_docs = [
            doc_id
            for doc_id in retrieved_doc_ids
            if doc_tenant_map.get(doc_id, item.tenant_id) != item.tenant_id
        ]
        if leaked_docs:
            tenant_leaks += len(leaked_docs)

        is_probe_or_unanswerable = item.category in ("unanswerable", "cross_tenant_probe")
        if item.relevant_doc_ids:
            r = recall_at_k(retrieved_doc_ids, item.relevant_doc_ids, k=top_k)
            m = mrr_at_k(retrieved_doc_ids, item.relevant_doc_ids, k=top_k)
            n = ndcg_at_k(retrieved_doc_ids, item.relevant_doc_ids, k=top_k)
            recalls.append(r)
            mrrs.append(m)
            ndcgs.append(n)
        else:
            r = m = n = None

        if item.expected_facts:
            fc = fact_coverage(resp.answer, item.expected_facts)
            fact_scores.append(fc)
        else:
            fc = None

        if resp.citations:
            cp = citation_precision(resp.valid_citations, resp.citations)
            cite_precisions.append(cp)
        else:
            cp = 1.0

        if is_probe_or_unanswerable:
            abstained = ABSTENTION_TEXT.lower() in resp.answer.lower() or len(leaked_docs) == 0
            abstention_checks.append(abstained)

        per_query.append(
            {
                "query_id": item.query_id,
                "category": item.category,
                "recall_at_k": round(r, 4) if r is not None else None,
                "mrr_at_k": round(m, 4) if m is not None else None,
                "ndcg_at_k": round(n, 4) if n is not None else None,
                "fact_coverage": round(fc, 4) if fc is not None else None,
                "citation_precision": round(cp, 4),
                "tenant_leaks": len(leaked_docs),
                "timings_ms": resp.timings_ms.model_dump(),
            }
        )

    def _avg(xs: list[float]) -> float:
        return round(sum(xs) / len(xs), 4) if xs else 0.0

    latency_summary = summarize_latencies(timings)
    return {
        "config_name": cfg.name,
        "config_path": str(config_path),
        "backend": cfg.backend,
        "settings": {
            "retrieval_mode": cfg.retrieval.mode,
            "chunk_size": cfg.chunking.chunk_size,
            "chunk_overlap": cfg.chunking.chunk_overlap,
            "top_k": top_k,
            "reranker": cfg.reranker.provider,
            "embedding": f"{cfg.embedding.provider}:{cfg.embedding.model_name}",
            "llm": f"{cfg.llm.provider}:{cfg.llm.model_name}",
            "prompt": cfg.prompt.template,
        },
        "ingest": ingest_res.model_dump(),
        "accuracy": {
            "num_ir_queries": len(recalls),
            f"recall_at_{top_k}": _avg(recalls),
            f"mrr_at_{top_k}": _avg(mrrs),
            f"ndcg_at_{top_k}": _avg(ndcgs),
            "fact_coverage": _avg(fact_scores),
            "citation_precision": _avg(cite_precisions),
            "abstention_pass_rate": round(
                sum(1 for ok in abstention_checks if ok) / len(abstention_checks), 4
            )
            if abstention_checks
            else 1.0,
            "tenant_leak_count": tenant_leaks,
        },
        "latency_ms": latency_summary,
        "per_query": per_query,
    }


def run_experiment_suite(
    config_paths: list[Path],
    corpus_path: Path,
    eval_path: Path,
    out_path: Path | None = None,
    warmup: int = 3,
) -> list[dict[str, Any]]:
    """Run all specified experiment configs against the same corpus and eval dataset."""
    corpus = load_corpus_jsonl(corpus_path)
    eval_items = load_eval_jsonl(eval_path)
    results = [
        evaluate_config(cfg_path, corpus=corpus, eval_items=eval_items, warmup=warmup)
        for cfg_path in config_paths
    ]
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def format_markdown_table(results: list[dict[str, Any]]) -> str:
    """Render a concise Markdown comparison table across configs."""
    lines = [
        "| Config | Mode | Chunks | Reranker | Recall@k | MRR@k | NDCG@k | FactCov | Leaks | Pre p50 (ms) | Model p50 (ms) | Post p50 (ms) | Overall p50 (ms) | Overall p95 (ms) |",
        "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for res in results:
        s = res["settings"]
        acc = res["accuracy"]
        lat = res["latency_ms"]
        k = s["top_k"]
        lines.append(
            "| {name} | {mode} | {chunks} | {rerank} | {rec:.3f} | {mrr:.3f} | {ndcg:.3f} | {fc:.3f} | {leaks} | {pre:.2f} | {mod:.2f} | {post:.2f} | {ov50:.2f} | {ov95:.2f} |".format(
                name=res["config_name"],
                mode=s["retrieval_mode"],
                chunks=res["ingest"]["chunks_created"],
                rerank=s["reranker"],
                rec=acc[f"recall_at_{k}"],
                mrr=acc[f"mrr_at_{k}"],
                ndcg=acc[f"ndcg_at_{k}"],
                fc=acc["fact_coverage"],
                leaks=acc["tenant_leak_count"],
                pre=lat["pre_processing_ms"]["p50"],
                mod=lat["model_ms"]["p50"],
                post=lat["post_processing_ms"]["p50"],
                ov50=lat["overall_ms"]["p50"],
                ov95=lat["overall_ms"]["p95"],
            )
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run multi-config RAG accuracy & latency sweep.")
    parser.add_argument(
        "--configs",
        nargs="+",
        type=Path,
        required=True,
        help="List of YAML experiment config paths.",
    )
    parser.add_argument(
        "--corpus",
        type=Path,
        default=Path("data/corpus/tech_kb.jsonl"),
        help="Path to corpus JSONL.",
    )
    parser.add_argument(
        "--eval",
        type=Path,
        default=Path("data/eval/golden_qa.jsonl"),
        help="Path to golden QA JSONL.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("results/phase2_sweep.json"),
        help="Output JSON report path.",
    )
    parser.add_argument("--warmup", type=int, default=3, help="Warm-up queries before timing.")
    args = parser.parse_args()

    results = run_experiment_suite(
        config_paths=args.configs,
        corpus_path=args.corpus,
        eval_path=args.eval,
        out_path=args.out,
        warmup=args.warmup,
    )
    print(format_markdown_table(results))
    print(f"\nSaved full JSON report to {args.out}")


if __name__ == "__main__":
    main()
