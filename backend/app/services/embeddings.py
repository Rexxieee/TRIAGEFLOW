"""Embedding provider abstraction with Gemini (`google-genai`) and deterministic Mock implementations."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol, runtime_checkable

from google import genai
from google.genai import types

from app.core.config import Settings, get_settings

DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_EMBEDDING_DIMENSIONS = 768

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _l2_normalize(vector: list[float]) -> list[float]:
    """Return an L2 unit-normalized copy of `vector`."""
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        raise ValueError("Cannot normalize a zero-norm embedding vector.")
    return [v / norm for v in vector]


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol implemented by all embedding backends."""

    async def embed_text(self, text: str) -> list[float]:
        """Embed a single text string into a dense vector."""
        ...

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed a sequence of text strings into dense vectors."""
        ...


class GeminiEmbeddingProvider:
    """Google GenAI embedding provider backed by `gemini-embedding-001`."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_EMBEDDING_MODEL,
        output_dimensionality: int = DEFAULT_EMBEDDING_DIMENSIONS,
        batch_size: int = 100,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required when using GeminiEmbeddingProvider.")
        if output_dimensionality <= 0:
            raise ValueError("output_dimensionality must be positive.")
        if batch_size <= 0:
            raise ValueError("batch_size must be positive.")

        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._dimensions = output_dimensionality
        self._batch_size = batch_size

    async def embed_text(self, text: str) -> list[float]:
        if not text or not text.strip():
            raise ValueError("Cannot embed empty text.")
        vectors = await self.embed_batch([text])
        return vectors[0]

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not item or not item.strip() for item in texts):
            raise ValueError("Cannot embed empty text in batch.")

        config = types.EmbedContentConfig(output_dimensionality=self._dimensions)
        all_vectors: list[list[float]] = []

        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            response = await self._client.aio.models.embed_content(
                model=self._model,
                contents=batch,
                config=config,
            )
            embeddings = response.embeddings or []
            if len(embeddings) != len(batch):
                raise RuntimeError(
                    f"Gemini returned {len(embeddings)} embeddings for batch of {len(batch)} texts."
                )

            for emb in embeddings:
                values = list(emb.values or [])
                if len(values) != self._dimensions:
                    raise RuntimeError(
                        f"Expected {self._dimensions}-dim embedding, got {len(values)}."
                    )
                all_vectors.append(_l2_normalize(values))

        return all_vectors


class MockEmbeddingProvider:
    """Deterministic offline embedding provider producing normalized 768-dim vectors.

    Uses SHA-256 feature hashing over normalized word unigrams and bigrams so identical
    texts produce identical vectors and lexically similar texts yield high cosine
    similarity—ideal for offline unit and integration tests.
    """

    def __init__(self, dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive.")
        self._dimensions = dimensions

    def _embed_sync(self, text: str) -> list[float]:
        if not text or not text.strip():
            raise ValueError("Cannot embed empty text.")

        tokens = _TOKEN_RE.findall(text.lower())
        features: list[tuple[str, float]] = []

        if tokens:
            for token in tokens:
                features.append((f"u:{token}", 1.0))
            for idx in range(len(tokens) - 1):
                features.append((f"b:{tokens[idx]}_{tokens[idx + 1]}", 0.5))
        else:
            features.append((f"raw:{text.strip()}", 1.0))

        vector = [0.0] * self._dimensions
        for feature, weight in features:
            digest = hashlib.sha256(feature.encode("utf-8")).digest()
            # Project each feature across 4 deterministic signed buckets to minimize collisions.
            for slot in range(4):
                offset = slot * 4
                bucket_seed = int.from_bytes(digest[offset : offset + 4], "big")
                bucket = bucket_seed % self._dimensions
                sign = 1.0 if (digest[16 + slot] & 1) == 0 else -1.0
                vector[bucket] += sign * weight

        # Fallback if hash collisions cancelled out to an exact zero vector.
        if all(v == 0.0 for v in vector):
            fallback_digest = hashlib.sha256(text.encode("utf-8")).digest()
            idx = int.from_bytes(fallback_digest[:4], "big") % self._dimensions
            vector[idx] = 1.0

        return _l2_normalize(vector)

    async def embed_text(self, text: str) -> list[float]:
        return self._embed_sync(text)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_sync(item) for item in texts]


def get_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    """Instantiate the configured EmbeddingProvider from application settings."""
    cfg = settings or get_settings()
    if cfg.embedding_provider == "mock":
        return MockEmbeddingProvider(dimensions=cfg.embedding_dimensions)
    return GeminiEmbeddingProvider(
        api_key=cfg.gemini_api_key,
        model=cfg.embedding_model,
        output_dimensionality=cfg.embedding_dimensions,
    )
