"""High-resolution nanosecond stage timer for RAG request instrumentation."""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator

from rag_sandbox.schemas import StageTimings


class StageTimer:
    """Measures individual RAG stages and summarizes pre, model, post, and overall ms."""

    def __init__(self) -> None:
        self._start_ns = time.perf_counter_ns()
        self._stages_ms: dict[str, float] = {}

    @contextmanager
    def measure(self, stage_name: str) -> Iterator[None]:
        """Record elapsed wall-clock milliseconds for a named pipeline stage."""
        t0 = time.perf_counter_ns()
        try:
            yield
        finally:
            elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
            self._stages_ms[stage_name] = self._stages_ms.get(stage_name, 0.0) + elapsed_ms

    def set_ms(self, stage_name: str, value_ms: float) -> None:
        """Set a timing value measured directly by an external client (e.g. LLM TTFT)."""
        self._stages_ms[stage_name] = float(value_ms)

    def build_timings(self) -> StageTimings:
        """Finalize and return StageTimings including aggregate stage sums."""
        overall_ms = (time.perf_counter_ns() - self._start_ns) / 1_000_000.0

        guardrails_in = self._stages_ms.get("guardrails_in_ms", 0.0)
        embed = self._stages_ms.get("embed_ms", 0.0)
        retrieve_dense = self._stages_ms.get("retrieve_dense_ms", 0.0)
        retrieve_bm25 = self._stages_ms.get("retrieve_bm25_ms", 0.0)
        fusion = self._stages_ms.get("fusion_ms", 0.0)
        rerank = self._stages_ms.get("rerank_ms", 0.0)
        prompt_build = self._stages_ms.get("prompt_build_ms", 0.0)

        pre_processing = (
            guardrails_in
            + embed
            + retrieve_dense
            + retrieve_bm25
            + fusion
            + rerank
            + prompt_build
        )

        ttft = self._stages_ms.get("ttft_ms", 0.0)
        decode = self._stages_ms.get("decode_ms", 0.0)
        model_ms = self._stages_ms.get("model_ms", ttft + decode)

        guardrails_out = self._stages_ms.get("guardrails_out_ms", 0.0)
        citation_verify = self._stages_ms.get("citation_verify_ms", 0.0)
        post_processing = guardrails_out + citation_verify

        return StageTimings(
            guardrails_in_ms=round(guardrails_in, 4),
            embed_ms=round(embed, 4),
            retrieve_dense_ms=round(retrieve_dense, 4),
            retrieve_bm25_ms=round(retrieve_bm25, 4),
            fusion_ms=round(fusion, 4),
            rerank_ms=round(rerank, 4),
            prompt_build_ms=round(prompt_build, 4),
            pre_processing_ms=round(pre_processing, 4),
            ttft_ms=round(ttft, 4),
            decode_ms=round(decode, 4),
            model_ms=round(model_ms, 4),
            guardrails_out_ms=round(guardrails_out, 4),
            citation_verify_ms=round(citation_verify, 4),
            post_processing_ms=round(post_processing, 4),
            overall_ms=round(overall_ms, 4),
        )
