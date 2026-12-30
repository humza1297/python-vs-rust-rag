"""Idiomatic pure-Python implementation of the RAG hot-path backend.

Intentionally keeps text cleaning, recursive chunking, Okapi BM25 indexing/search,
RRF fusion, regex PII/injection guardrails, and citation post-processing in pure Python
so Phase 4 can measure the exact delta when offloading these stages to Rust (PyO3).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict

from rag_sandbox.schemas import Chunk, DocumentInput, GuardrailResult, SearchHit

_INVISIBLE_CHARS_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\x00-\x08\x0b\x0c\x0e-\x1f]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._:-][a-z0-9]+)*")
_CITATION_RE = re.compile(r"\[([A-Za-z0-9_.:-]+::c\d+)\]")

_PII_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "pii_email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        "pii_ssn",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
        "[REDACTED_SSN]",
    ),
    (
        "secret_api_key",
        re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,})\b"),
        "[REDACTED_SECRET]",
    ),
    (
        "pii_credit_card",
        re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b"),
        "[REDACTED_CARD]",
    ),
]

_INJECTION_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("inj_ignore_prev", re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I)),
    ("inj_disregard_rules", re.compile(r"disregard\s+(?:all\s+)?(?:system|safety|prior)\s+rules", re.I)),
    ("inj_reveal_prompt", re.compile(r"(?:reveal|print|leak|output)\s+(?:your\s+)?system\s+prompt", re.I)),
    ("inj_role_override", re.compile(r"you\s+are\s+now\s+(?:in\s+)?(?:developer|unrestricted|DAN)\s+mode", re.I)),
]

_SEPARATORS = ["\n\n", "\n", ". ", " "]


def _tokenize_bm25(text: str) -> list[str]:
    """Lowercase NFC-normalized tokenization preserving technical IDs like LLM08 or v2.1."""
    normalized = unicodedata.normalize("NFC", text).lower()
    return _TOKEN_RE.findall(normalized)


def _split_recursive(text: str, chunk_size: int, separators: list[str]) -> list[str]:
    """Recursively split text into segments <= chunk_size along natural boundaries."""
    if len(text) <= chunk_size:
        return [text] if text.strip() else []

    sep = ""
    remaining_seps: list[str] = []
    for idx, candidate in enumerate(separators):
        if candidate in text:
            sep = candidate
            remaining_seps = separators[idx + 1 :]
            break

    if not sep:
        return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size) if text[i : i + chunk_size].strip()]

    parts = text.split(sep)
    segments: list[str] = []
    current = ""
    for part in parts:
        piece = part if not current else f"{current}{sep}{part}"
        if len(piece) <= chunk_size:
            current = piece
        else:
            if current.strip():
                segments.append(current)
            if len(part) > chunk_size:
                segments.extend(_split_recursive(part, chunk_size, remaining_seps))
                current = ""
            else:
                current = part
    if current.strip():
        segments.append(current)
    return segments


class PurePythonBackend:
    """Pure-Python implementation of RagHotPathBackend."""

    name: str = "python"

    def __init__(self) -> None:
        self._chunks: list[Chunk] = []
        self._postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self._doc_len: list[int] = []
        self._avg_dl: float = 0.0
        self._idf: dict[str, float] = {}
        self._k1: float = 1.5
        self._b: float = 0.75

    def clean_text(self, text: str) -> str:
        """Normalize to NFC, strip invisible control characters, and tidy whitespace."""
        normalized = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
        cleaned = _INVISIBLE_CHARS_RE.sub("", normalized)
        lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in cleaned.split("\n")]
        collapsed = "\n".join(lines)
        return _MULTI_NEWLINE_RE.sub("\n\n", collapsed).strip()

    def chunk_documents(
        self,
        docs: list[DocumentInput],
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[Chunk]:
        """Clean and split documents into overlapping chunks with accurate offsets."""
        all_chunks: list[Chunk] = []
        for doc in docs:
            cleaned = self.clean_text(doc.text)
            if not cleaned:
                continue

            base_segments = _split_recursive(cleaned, chunk_size, _SEPARATORS)
            merged_texts: list[str] = []
            for seg in base_segments:
                seg_stripped = seg.strip()
                if not seg_stripped:
                    continue
                if merged_texts and chunk_overlap > 0:
                    prev_tail = merged_texts[-1][-chunk_overlap:].lstrip()
                    if prev_tail and len(prev_tail) + 1 + len(seg_stripped) <= chunk_size:
                        merged_texts.append(f"{prev_tail} {seg_stripped}")
                        continue
                merged_texts.append(seg_stripped)

            cursor = 0
            for idx, chunk_text in enumerate(merged_texts):
                # Find approximate start offset in cleaned text for provenance
                probe = chunk_text[-min(40, len(chunk_text)) :]
                found = cleaned.find(probe, max(0, cursor - chunk_overlap))
                if found != -1:
                    end_char = found + len(probe)
                    start_char = max(0, end_char - len(chunk_text))
                    cursor = end_char
                else:
                    start_char = cursor
                    end_char = min(len(cleaned), cursor + len(chunk_text))
                    cursor = end_char

                all_chunks.append(
                    Chunk(
                        chunk_id=f"{doc.doc_id}::c{idx}",
                        doc_id=doc.doc_id,
                        tenant_id=doc.tenant_id,
                        text=chunk_text,
                        chunk_index=idx,
                        start_char=start_char,
                        end_char=end_char,
                        metadata=dict(doc.metadata),
                    )
                )
        return all_chunks

    def build_bm25_index(self, chunks: list[Chunk], k1: float, b: float) -> None:
        """Build an Okapi BM25 inverted index in pure Python."""
        self._chunks = list(chunks)
        self._postings = defaultdict(list)
        self._doc_len = []
        self._idf = {}
        self._k1 = k1
        self._b = b

        total_docs = len(chunks)
        if total_docs == 0:
            self._avg_dl = 0.0
            return

        df: Counter[str] = Counter()
        total_len = 0
        for idx, chunk in enumerate(chunks):
            tokens = _tokenize_bm25(chunk.text)
            dl = len(tokens)
            self._doc_len.append(dl)
            total_len += dl
            tf = Counter(tokens)
            for term, freq in tf.items():
                self._postings[term].append((idx, freq))
                df[term] += 1

        self._avg_dl = total_len / total_docs if total_docs else 0.0
        for term, doc_freq in df.items():
            # Robertson/Sparck Jones BM25+ style positive IDF
            self._idf[term] = math.log(((total_docs - doc_freq + 0.5) / (doc_freq + 0.5)) + 1.0)

    def search_bm25(self, query: str, tenant_id: str, top_k: int) -> list[SearchHit]:
        """Execute tenant-isolated Okapi BM25 scoring."""
        if not self._chunks or self._avg_dl <= 0.0:
            return []

        q_tokens = _tokenize_bm25(query)
        if not q_tokens:
            return []

        scores: dict[int, float] = defaultdict(float)
        for term in q_tokens:
            idf = self._idf.get(term)
            if idf is None:
                continue
            for doc_idx, tf in self._postings.get(term, ()):
                chunk = self._chunks[doc_idx]
                if chunk.tenant_id != tenant_id:
                    continue
                dl = self._doc_len[doc_idx]
                denom = tf + self._k1 * (1.0 - self._b + self._b * (dl / self._avg_dl))
                scores[doc_idx] += idf * ((tf * (self._k1 + 1.0)) / denom)

        ranked = sorted(
            scores.items(),
            key=lambda item: (-item[1], self._chunks[item[0]].chunk_id),
        )[:top_k]

        return [
            SearchHit(
                chunk_id=self._chunks[idx].chunk_id,
                doc_id=self._chunks[idx].doc_id,
                score=round(score, 6),
                text=self._chunks[idx].text,
                source="bm25",
            )
            for idx, score in ranked
        ]

    def fuse_rrf(
        self,
        dense_hits: list[SearchHit],
        sparse_hits: list[SearchHit],
        rrf_k: int,
        alpha_dense: float,
        top_k: int,
    ) -> list[SearchHit]:
        """Merge dense and sparse rankings using weighted Reciprocal Rank Fusion."""
        rrf_scores: dict[str, float] = defaultdict(float)
        hit_lookup: dict[str, SearchHit] = {}

        for rank, hit in enumerate(dense_hits, start=1):
            rrf_scores[hit.chunk_id] += alpha_dense / (rrf_k + rank)
            hit_lookup[hit.chunk_id] = hit

        alpha_sparse = 1.0 - alpha_dense
        for rank, hit in enumerate(sparse_hits, start=1):
            rrf_scores[hit.chunk_id] += alpha_sparse / (rrf_k + rank)
            if hit.chunk_id not in hit_lookup:
                hit_lookup[hit.chunk_id] = hit

        ranked = sorted(
            rrf_scores.items(),
            key=lambda item: (-item[1], item[0]),
        )[:top_k]

        return [
            SearchHit(
                chunk_id=cid,
                doc_id=hit_lookup[cid].doc_id,
                score=round(score, 6),
                text=hit_lookup[cid].text,
                source="hybrid",
            )
            for cid, score in ranked
        ]

    def scan_input_guardrails(self, text: str, block_on_injection: bool) -> GuardrailResult:
        """Scan input text for PII/secrets and prompt-injection attempts using Python regex."""
        matched_rules: list[str] = []
        redactions = 0

        # Detect zero-width character smuggling before stripping
        if _INVISIBLE_CHARS_RE.search(text):
            matched_rules.append("inj_invisible_chars")
            sanitized = _INVISIBLE_CHARS_RE.sub("", text)
        else:
            sanitized = text

        for rule_name, pattern, replacement in _PII_RULES:
            sanitized, count = pattern.subn(replacement, sanitized)
            if count > 0:
                redactions += count
                matched_rules.append(rule_name)

        injection_detected = False
        for rule_name, pattern in _INJECTION_RULES:
            if pattern.search(sanitized):
                injection_detected = True
                matched_rules.append(rule_name)

        blocked = bool(block_on_injection and injection_detected)
        return GuardrailResult(
            sanitized_text=sanitized,
            pii_redactions=redactions,
            injection_detected=injection_detected,
            matched_rules=matched_rules,
            blocked=blocked,
        )

    def postprocess_output(
        self,
        answer: str,
        retrieved_chunks: list[SearchHit],
    ) -> tuple[str, list[str], list[str], GuardrailResult]:
        """Redact PII/secrets in LLM output and validate inline chunk citations."""
        matched_rules: list[str] = []
        redactions = 0
        sanitized = answer

        for rule_name, pattern, replacement in _PII_RULES:
            sanitized, count = pattern.subn(replacement, sanitized)
            if count > 0:
                redactions += count
                matched_rules.append(rule_name)

        raw_citations = _CITATION_RE.findall(sanitized)
        all_citations = list(dict.fromkeys(raw_citations))
        retrieved_ids = {hit.chunk_id for hit in retrieved_chunks}
        valid_citations = [cid for cid in all_citations if cid in retrieved_ids]

        guardrail_out = GuardrailResult(
            sanitized_text=sanitized,
            pii_redactions=redactions,
            injection_detected=False,
            matched_rules=matched_rules,
            blocked=False,
        )
        return sanitized, all_citations, valid_citations, guardrail_out
