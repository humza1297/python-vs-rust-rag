"""Embedding providers: deterministic offline hash-TFIDF, SentenceTransformers, and Ollama."""

from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod
from collections import Counter

import httpx
import numpy as np

from rag_sandbox.config import EmbeddingConfig

_WORD_RE = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*")


def _l2_normalize(matrix: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    """Deterministically L2-normalize rows of a float32 2D array."""
    arr = np.asarray(matrix, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.maximum(norms, eps)
    return (arr / norms).astype(np.float32)


class BaseEmbedder(ABC):
    """Abstract embedder interface returning L2-normalized float32 embeddings."""

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> np.ndarray:
        """Embed a batch of document chunks into an (N, D) float32 array."""

    @abstractmethod
    def embed_query(self, text: str) -> np.ndarray:
        """Embed a single query into a (D,) float32 vector."""


class HashTfidfEmbedder(BaseEmbedder):
    """Deterministic zero-download hashed word + char n-gram TF-IDF embedder.

    Uses blake2b feature hashing over unigrams and character 3-5 grams so dense
    retrieval captures morphological/semantic overlap offline while remaining distinct
    from exact-term Okapi BM25.
    """

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim
        self._idf: np.ndarray | None = None

    def _featurize(self, text: str) -> Counter[int]:
        tokens = _WORD_RE.findall(text.lower())
        counts: Counter[int] = Counter()
        for tok in tokens:
            counts[self._bucket(f"w:{tok}")] += 1
            if len(tok) >= 4:
                padded = f"<{tok}>"
                for n in (3, 4):
                    for i in range(len(padded) - n + 1):
                        counts[self._bucket(f"c:{padded[i:i+n]}")] += 1
        return counts

    def _bucket(self, feature: str) -> int:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        return int.from_bytes(digest, "little") % self.dim

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)

        doc_features = [self._featurize(t) for t in texts]
        df = np.zeros(self.dim, dtype=np.float32)
        for feats in doc_features:
            for idx in feats:
                df[idx] += 1.0

        n_docs = float(len(texts))
        self._idf = np.log((n_docs + 1.0) / (df + 1.0)) + 1.0

        mat = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, feats in enumerate(doc_features):
            for col_idx, tf in feats.items():
                mat[row_idx, col_idx] = (1.0 + math.log(tf)) * float(self._idf[col_idx])

        return _l2_normalize(mat)

    def embed_query(self, text: str) -> np.ndarray:
        vec = np.zeros((1, self.dim), dtype=np.float32)
        feats = self._featurize(text)
        idf = self._idf if self._idf is not None else np.ones(self.dim, dtype=np.float32)
        for col_idx, tf in feats.items():
            vec[0, col_idx] = (1.0 + math.log(tf)) * float(idf[col_idx])
        return _l2_normalize(vec)[0]


class SentenceTransformerEmbedder(BaseEmbedder):
    """Local Hugging Face SentenceTransformer embedder (requires [ml] optional extra)."""

    def __init__(self, model_name: str) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "SentenceTransformerEmbedder requires the [ml] extra: "
                "pip install -e '.[ml]'"
            ) from exc
        self._model = SentenceTransformer(model_name)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        vecs = self._model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return np.asarray(vecs, dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        vec = self._model.encode([text], normalize_embeddings=True, convert_to_numpy=True)
        return np.asarray(vec[0], dtype=np.float32)


class OllamaEmbedder(BaseEmbedder):
    """HTTP client embedder calling local Ollama /api/embed."""

    def __init__(self, model_name: str, base_url: str = "http://localhost:11434") -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(timeout=60.0)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        resp = self._client.post(
            f"{self.base_url}/api/embed",
            json={"model": self.model_name, "input": texts},
        )
        resp.raise_for_status()
        embeddings = resp.json()["embeddings"]
        return _l2_normalize(np.asarray(embeddings, dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        resp = self._client.post(
            f"{self.base_url}/api/embed",
            json={"model": self.model_name, "input": [text]},
        )
        resp.raise_for_status()
        embeddings = resp.json()["embeddings"]
        return _l2_normalize(np.asarray(embeddings, dtype=np.float32))[0]


def create_embedder(cfg: EmbeddingConfig) -> BaseEmbedder:
    """Instantiate the configured embedder."""
    if cfg.provider == "hash_tfidf":
        return HashTfidfEmbedder(dim=cfg.dim)
    if cfg.provider == "sentence_transformers":
        return SentenceTransformerEmbedder(model_name=cfg.model_name)
    if cfg.provider == "ollama":
        return OllamaEmbedder(model_name=cfg.model_name, base_url=cfg.ollama_base_url)
    raise ValueError(f"Unsupported embedding provider: {cfg.provider}")
