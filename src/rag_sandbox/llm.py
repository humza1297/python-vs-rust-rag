"""LLM clients with accurate TTFT and decode timing instrumentation."""

from __future__ import annotations

import json
import os
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from rag_sandbox.config import LLMConfig
from rag_sandbox.prompts import ABSTENTION_TEXT

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD_RE = re.compile(r"[a-z0-9]+(?:[._:-][a-z0-9]+)*")
_CHUNK_HEADER_RE = re.compile(r"^\[([A-Za-z0-9_.:-]+::c\d+)\]\s*(.+)$", re.S)


@dataclass
class LLMResult:
    """Generated text and separate TTFT / decode timing breakdown."""

    text: str
    ttft_ms: float
    decode_ms: float
    total_ms: float


class BaseLLMClient(ABC):
    """Abstract generator LLM interface."""

    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str) -> LLMResult:
        """Generate an answer from system and user prompts."""


class MockLLMClient(BaseLLMClient):
    """Deterministic extractive mock LLM for reproducible non-LLM benchmarking.

    Simulates configurable TTFT + decode delays (0 ms by default) and constructs a
    grounded answer strictly from the retrieved context blocks passed in user_prompt.
    """

    def __init__(self, mock_ttft_ms: float = 0.0, mock_decode_ms: float = 0.0) -> None:
        self.mock_ttft_ms = mock_ttft_ms
        self.mock_decode_ms = mock_decode_ms

    def generate(self, system_prompt: str, user_prompt: str) -> LLMResult:
        t0 = time.perf_counter_ns()
        if self.mock_ttft_ms > 0:
            time.sleep(self.mock_ttft_ms / 1000.0)
        t_first = time.perf_counter_ns()

        answer = self._extractive_answer(user_prompt)

        if self.mock_decode_ms > 0:
            time.sleep(self.mock_decode_ms / 1000.0)
        t_end = time.perf_counter_ns()

        ttft_ms = (t_first - t0) / 1_000_000.0
        decode_ms = (t_end - t_first) / 1_000_000.0
        total_ms = (t_end - t0) / 1_000_000.0
        return LLMResult(text=answer, ttft_ms=ttft_ms, decode_ms=decode_ms, total_ms=total_ms)

    def _extractive_answer(self, user_prompt: str) -> str:
        # Extract context section & question from either v1 or v2 prompt
        if "<untrusted_retrieved_context>" in user_prompt:
            ctx_part = user_prompt.split("<untrusted_retrieved_context>", 1)[1]
            ctx_body, _, rest = ctx_part.partition("</untrusted_retrieved_context>")
            question = rest.split("User Question:", 1)[-1].split("Grounded Answer:", 1)[0].strip()
        else:
            ctx_body = user_prompt.split("Context:", 1)[-1].split("Question:", 1)[0]
            question = user_prompt.split("Question:", 1)[-1].split("Answer:", 1)[0].strip()

        ctx_body = ctx_body.strip()
        if not ctx_body:
            return ABSTENTION_TEXT

        q_tokens = set(_WORD_RE.findall(question.lower()))
        # Filter ultra-common English question words so abstention check is meaningful
        stopwords = {"what", "how", "why", "when", "where", "which", "who", "is", "are", "the", "a", "an", "in", "of", "to", "for", "and", "or", "does", "do", "can", "between", "vs"}
        content_q_tokens = q_tokens - stopwords or q_tokens

        candidate_sentences: list[tuple[int, float, str, str]] = []
        for block in ctx_body.split("\n\n"):
            m = _CHUNK_HEADER_RE.match(block.strip())
            if not m:
                continue
            cid, body = m.group(1), m.group(2)
            for sent in _SENTENCE_SPLIT_RE.split(body):
                sent_clean = sent.strip()
                if len(sent_clean) < 12:
                    continue
                s_tokens = set(_WORD_RE.findall(sent_clean.lower()))
                overlap = len(content_q_tokens & s_tokens)
                ratio = overlap / max(1, len(content_q_tokens))
                if overlap > 0:
                    candidate_sentences.append((overlap, ratio, cid, sent_clean))

        if not candidate_sentences:
            return ABSTENTION_TEXT

        candidate_sentences.sort(key=lambda item: (-item[0], -item[1], item[2]))
        best_overlap = candidate_sentences[0][0]
        if best_overlap == 0:
            return ABSTENTION_TEXT

        selected: list[str] = []
        seen_text: set[str] = set()
        for _, _, cid, sent_clean in candidate_sentences[:3]:
            if sent_clean not in seen_text:
                seen_text.add(sent_clean)
                selected.append(f"{sent_clean} [{cid}]")

        return " ".join(selected) if selected else ABSTENTION_TEXT


class OllamaLLMClient(BaseLLMClient):
    """Streaming Ollama /api/chat client capturing exact TTFT and decode latency."""

    def __init__(
        self,
        model_name: str,
        base_url: str = "http://localhost:11434",
        temperature: float = 0.0,
        max_tokens: int = 256,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client = httpx.Client(timeout=120.0)

    def generate(self, system_prompt: str, user_prompt: str) -> LLMResult:
        t0 = time.perf_counter_ns()
        first_token_ns: int | None = None
        chunks: list[str] = []

        payload = {
            "model": self.model_name,
            "stream": True,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with self._client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                token = data.get("message", {}).get("content", "")
                if token:
                    if first_token_ns is None:
                        first_token_ns = time.perf_counter_ns()
                    chunks.append(token)
                if data.get("done"):
                    break

        t_end = time.perf_counter_ns()
        if first_token_ns is None:
            first_token_ns = t_end

        ttft_ms = (first_token_ns - t0) / 1_000_000.0
        decode_ms = (t_end - first_token_ns) / 1_000_000.0
        total_ms = (t_end - t0) / 1_000_000.0
        return LLMResult(
            text="".join(chunks).strip(),
            ttft_ms=ttft_ms,
            decode_ms=decode_ms,
            total_ms=total_ms,
        )


class OpenAICompatLLMClient(BaseLLMClient):
    """Streaming OpenAI-compatible /v1/chat/completions client (supports gateway proxy)."""

    def __init__(
        self,
        model_name: str,
        base_url: str,
        temperature: float = 0.0,
        max_tokens: int = 256,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._api_key = os.getenv("OPENAI_API_KEY", "sandbox-proxy-key")
        self._client = httpx.Client(timeout=120.0)

    def generate(self, system_prompt: str, user_prompt: str) -> LLMResult:
        t0 = time.perf_counter_ns()
        first_token_ns: int | None = None
        chunks: list[str] = []

        headers = {"Authorization": f"Bearer {self._api_key}"}
        payload = {
            "model": self.model_name,
            "stream": True,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with self._client.stream(
            "POST", f"{self.base_url}/v1/chat/completions", headers=headers, json=payload
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line or not line.startswith("data: "):
                    continue
                raw = line[len("data: ") :].strip()
                if raw == "[DONE]":
                    break
                event = json.loads(raw)
                delta = event["choices"][0].get("delta", {}).get("content", "")
                if delta:
                    if first_token_ns is None:
                        first_token_ns = time.perf_counter_ns()
                    chunks.append(delta)

        t_end = time.perf_counter_ns()
        if first_token_ns is None:
            first_token_ns = t_end

        ttft_ms = (first_token_ns - t0) / 1_000_000.0
        decode_ms = (t_end - first_token_ns) / 1_000_000.0
        total_ms = (t_end - t0) / 1_000_000.0
        return LLMResult(
            text="".join(chunks).strip(),
            ttft_ms=ttft_ms,
            decode_ms=decode_ms,
            total_ms=total_ms,
        )


def create_llm_client(cfg: LLMConfig) -> BaseLLMClient:
    """Instantiate configured LLM client."""
    if cfg.provider == "mock":
        return MockLLMClient(
            mock_ttft_ms=cfg.mock_ttft_ms,
            mock_decode_ms=cfg.mock_decode_ms,
        )
    if cfg.provider == "ollama":
        return OllamaLLMClient(
            model_name=cfg.model_name,
            base_url=cfg.base_url,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
        )
    if cfg.provider == "openai_compat":
        return OpenAICompatLLMClient(
            model_name=cfg.model_name,
            base_url=cfg.base_url,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
        )
    raise ValueError(f"Unsupported LLM provider: {cfg.provider}")
