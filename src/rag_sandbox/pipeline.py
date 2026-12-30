"""Core RAG pipeline orchestrator wiring backend, embedder, stores, reranker, and LLM."""

from __future__ import annotations

import time

from rag_sandbox.backends import PurePythonBackend, RagHotPathBackend
from rag_sandbox.config import ExperimentConfig
from rag_sandbox.embeddings import BaseEmbedder, create_embedder
from rag_sandbox.llm import BaseLLMClient, create_llm_client
from rag_sandbox.prompts import build_prompt
from rag_sandbox.reranker import BaseReranker, create_reranker
from rag_sandbox.schemas import (
    Chunk,
    DocumentInput,
    GuardrailResult,
    IngestResponse,
    QueryRequest,
    QueryResponse,
    SearchHit,
)
from rag_sandbox.timing import StageTimer
from rag_sandbox.vector_store import InMemoryVectorStore


def _create_backend(name: str) -> RagHotPathBackend:
    if name == "python":
        return PurePythonBackend()
    raise ValueError(f"Unsupported backend: {name}")


class RAGPipeline:
    """End-to-end instrumented RAG pipeline driven by ExperimentConfig."""

    def __init__(self, config: ExperimentConfig) -> None:
        self.config = config
        self.backend: RagHotPathBackend = _create_backend(config.backend)
        self.embedder: BaseEmbedder = create_embedder(config.embedding)
        self.vector_store = InMemoryVectorStore()
        self.reranker: BaseReranker = create_reranker(config.reranker)
        self.llm: BaseLLMClient = create_llm_client(config.llm)
        self._chunks: list[Chunk] = []

    @property
    def chunks_indexed(self) -> int:
        return len(self._chunks)

    def ingest(self, documents: list[DocumentInput], reset: bool = False) -> IngestResponse:
        """Clean, chunk, embed, and index documents in dense and BM25 stores."""
        t0 = time.perf_counter_ns()
        if reset:
            self._chunks = []
            self.vector_store.reset()

        new_chunks = self.backend.chunk_documents(
            docs=documents,
            chunk_size=self.config.chunking.chunk_size,
            chunk_overlap=self.config.chunking.chunk_overlap,
        )
        self._chunks.extend(new_chunks)

        if new_chunks:
            if reset or self.vector_store.count == 0:
                embeddings = self.embedder.embed_documents([c.text for c in self._chunks])
                self.vector_store.reset()
                self.vector_store.add(self._chunks, embeddings)
            else:
                new_embeddings = self.embedder.embed_documents([c.text for c in new_chunks])
                self.vector_store.add(new_chunks, new_embeddings)

        self.backend.build_bm25_index(
            chunks=self._chunks,
            k1=self.config.retrieval.bm25_k1,
            b=self.config.retrieval.bm25_b,
        )
        ingest_ms = round((time.perf_counter_ns() - t0) / 1_000_000.0, 4)
        return IngestResponse(
            documents_ingested=len(documents),
            chunks_created=len(new_chunks),
            ingest_ms=ingest_ms,
            backend=self.backend.name,
        )

    def query(self, request: QueryRequest) -> QueryResponse:
        """Execute one instrumented RAG query scoped strictly to request.tenant_id."""
        timer = StageTimer()
        top_k = request.top_k or self.config.retrieval.top_k
        candidate_k = max(top_k, self.config.retrieval.candidate_k)

        # 1. Input guardrails
        with timer.measure("guardrails_in_ms"):
            if self.config.guardrails.enabled:
                guardrail_in = self.backend.scan_input_guardrails(
                    request.query,
                    block_on_injection=self.config.guardrails.block_on_injection,
                )
            else:
                guardrail_in = GuardrailResult(sanitized_text=request.query)

        if guardrail_in.blocked:
            blocked_msg = "Request blocked by input security guardrails due to detected prompt injection."
            return QueryResponse(
                answer=blocked_msg,
                citations=[],
                valid_citations=[],
                retrieved_chunks=[],
                guardrail_in=guardrail_in,
                guardrail_out=GuardrailResult(sanitized_text=blocked_msg),
                timings_ms=timer.build_timings(),
                config_name=self.config.name,
                backend=self.backend.name,
            )

        clean_query = guardrail_in.sanitized_text
        mode = self.config.retrieval.mode

        # 2. Embedding + Retrieval
        dense_hits: list[SearchHit] = []
        bm25_hits: list[SearchHit] = []
        fetch_k = candidate_k if (mode == "hybrid" or self.config.reranker.provider != "none") else top_k

        if mode in ("dense", "hybrid"):
            with timer.measure("embed_ms"):
                q_vec = self.embedder.embed_query(clean_query)
            with timer.measure("retrieve_dense_ms"):
                dense_hits = self.vector_store.search(
                    query_vec=q_vec,
                    tenant_id=request.tenant_id,
                    top_k=fetch_k,
                )

        if mode in ("bm25", "hybrid"):
            with timer.measure("retrieve_bm25_ms"):
                bm25_hits = self.backend.search_bm25(
                    query=clean_query,
                    tenant_id=request.tenant_id,
                    top_k=fetch_k,
                )

        # 3. Fusion
        if mode == "hybrid":
            with timer.measure("fusion_ms"):
                candidates = self.backend.fuse_rrf(
                    dense_hits=dense_hits,
                    sparse_hits=bm25_hits,
                    rrf_k=self.config.retrieval.rrf_k,
                    alpha_dense=self.config.retrieval.alpha_dense,
                    top_k=fetch_k,
                )
        elif mode == "dense":
            candidates = dense_hits
        else:
            candidates = bm25_hits

        # 4. Reranking
        if self.config.reranker.provider != "none":
            with timer.measure("rerank_ms"):
                retrieved_chunks = self.reranker.rerank(clean_query, candidates, top_k=top_k)
        else:
            retrieved_chunks = candidates[:top_k]

        # 5. Prompt construction
        with timer.measure("prompt_build_ms"):
            system_prompt, user_prompt = build_prompt(
                query=clean_query,
                hits=retrieved_chunks,
                template=self.config.prompt.template,
                max_context_chars=self.config.prompt.max_context_chars,
            )

        # 6. Model generation
        llm_res = self.llm.generate(system_prompt=system_prompt, user_prompt=user_prompt)
        timer.set_ms("ttft_ms", llm_res.ttft_ms)
        timer.set_ms("decode_ms", llm_res.decode_ms)
        timer.set_ms("model_ms", llm_res.total_ms)

        # 7. Post-processing (output guardrails + citation verification)
        with timer.measure("guardrails_out_ms"):
            if self.config.guardrails.enabled:
                answer, all_citations, valid_citations, guardrail_out = self.backend.postprocess_output(
                    llm_res.text,
                    retrieved_chunks,
                )
            else:
                answer = llm_res.text
                all_citations = []
                valid_citations = []
                guardrail_out = GuardrailResult(sanitized_text=answer)

        # Measure citation verification explicitly as a light attribution slice
        with timer.measure("citation_verify_ms"):
            _ = len(valid_citations)

        return QueryResponse(
            answer=answer,
            citations=all_citations,
            valid_citations=valid_citations,
            retrieved_chunks=retrieved_chunks,
            guardrail_in=guardrail_in,
            guardrail_out=guardrail_out,
            timings_ms=timer.build_timings(),
            config_name=self.config.name,
            backend=self.backend.name,
        )
