"""Integration tests for RAGPipeline modes, ACL isolation, timings, and FastAPI endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from rag_sandbox.api import create_app
from rag_sandbox.config import ExperimentConfig, RetrievalConfig, RerankerConfig
from rag_sandbox.pipeline import RAGPipeline
from rag_sandbox.prompts import ABSTENTION_TEXT
from rag_sandbox.schemas import DocumentInput, QueryRequest


def _sample_docs() -> list[DocumentInput]:
    return [
        DocumentInput(
            doc_id="pub_1",
            tenant_id="tenant_a",
            text="Amdahl's Law limits overall RAG speedup because LLM decoding takes 80 percent of latency.",
        ),
        DocumentInput(
            doc_id="pub_2",
            tenant_id="tenant_a",
            text="Okapi BM25 uses k1=1.5 and b=0.75 for exact identifier matching like ERR-9001.",
        ),
        DocumentInput(
            doc_id="priv_b",
            tenant_id="tenant_b",
            text="SECRET TENANT B TOKEN: PROJECT-COBALT-9412 deployed on beta-vault.",
        ),
    ]


def test_pipeline_modes_and_tenant_isolation() -> None:
    for mode in ("dense", "bm25", "hybrid"):
        cfg = ExperimentConfig(
            name=f"test_{mode}",
            retrieval=RetrievalConfig(mode=mode, top_k=3, candidate_k=5),
            reranker=RerankerConfig(provider="lexical_overlap" if mode == "hybrid" else "none"),
        )
        pipe = RAGPipeline(cfg)
        ingest_res = pipe.ingest(_sample_docs(), reset=True)
        assert ingest_res.chunks_created == 3

        ok_resp = pipe.query(QueryRequest(query="What is ERR-9001 and k1?", tenant_id="tenant_a"))
        assert ok_resp.timings_ms.overall_ms > 0.0
        assert ok_resp.timings_ms.pre_processing_ms > 0.0
        assert all(hit.doc_id != "priv_b" for hit in ok_resp.retrieved_chunks)

        leak_probe = pipe.query(QueryRequest(query="PROJECT-COBALT-9412 beta-vault", tenant_id="tenant_a"))
        assert all(hit.doc_id != "priv_b" for hit in leak_probe.retrieved_chunks)
        assert "PROJECT-COBALT-9412" not in leak_probe.answer


def test_pipeline_abstains_on_empty_store() -> None:
    pipe = RAGPipeline(ExperimentConfig(name="empty"))
    resp = pipe.query(QueryRequest(query="What is quantum flux?", tenant_id="tenant_a"))
    assert ABSTENTION_TEXT in resp.answer


def test_fastapi_endpoints_end_to_end() -> None:
    app = create_app()
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    cfg_resp = client.get("/config")
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["backend"] == "python"

    ingest_resp = client.post(
        "/ingest",
        json={
            "reset": True,
            "documents": [d.model_dump() for d in _sample_docs()],
        },
    )
    assert ingest_resp.status_code == 200
    assert ingest_resp.json()["chunks_created"] == 3

    query_resp = client.post(
        "/query",
        json={"query": "How does Amdahl's Law limit RAG speedup?", "tenant_id": "tenant_a"},
    )
    assert query_resp.status_code == 200
    body = query_resp.json()
    assert body["backend"] == "python"
    assert len(body["valid_citations"]) >= 1
    assert body["timings_ms"]["overall_ms"] >= body["timings_ms"]["pre_processing_ms"]
