from __future__ import annotations

import hashlib
import logging
import math
import time
from collections import OrderedDict
from threading import Lock
from typing import Protocol

import httpx

from app.core.config import settings
from app.services.llm import GeminiClient
from app.services.llm.base import LLMOutputError, LLMUnavailableError

logger = logging.getLogger(__name__)
_CACHE_SIZE = 2048
_CACHE_TTL_SECONDS = 3600
_embedding_cache: OrderedDict[str, tuple[float, list[float]]] = OrderedDict()
_cache_lock = Lock()


class EmbeddingProvider(Protocol):
    name: str

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...


class OllamaEmbeddingClient:
    def __init__(
        self, base_url: str, model: str, timeout_seconds: float
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds
        self.name = f"ollama-embedding:{self.model}"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not self.model:
            raise LLMUnavailableError("Ollama embedding model is not configured")
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": self.model, "input": texts},
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(
                f"Ollama embedding request failed: {type(exc).__name__}"
            ) from exc
        except ValueError as exc:
            raise LLMOutputError("Ollama returned invalid embedding JSON") from exc

        rows = payload.get("embeddings") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or len(rows) != len(texts):
            raise LLMOutputError("Ollama returned an unexpected embedding count")
        result: list[list[float]] = []
        for row in rows:
            if (
                not isinstance(row, list)
                or not row
                or any(
                    not isinstance(value, (int, float))
                    or not math.isfinite(float(value))
                    for value in row
                )
            ):
                raise LLMOutputError("Ollama returned an invalid embedding vector")
            result.append([float(value) for value in row])
        return result


def _configured_providers() -> list[EmbeddingProvider]:
    providers: list[EmbeddingProvider] = []
    for name in (p.strip().lower() for p in settings.LLM_PROVIDER_CHAIN.split(",")):
        if name == "gemini":
            if settings.GEMINI_API_KEY:
                providers.append(
                    GeminiClient(
                        api_key=settings.GEMINI_API_KEY,
                        model=settings.GEMINI_MODEL or "gemini-2.5-flash",
                        embedding_model=settings.GEMINI_EMBEDDING_MODEL,
                        timeout_seconds=settings.MATCH_EMBEDDING_TIMEOUT_SECONDS,
                    )
                )
        elif name == "ollama":
            providers.append(
                OllamaEmbeddingClient(
                    settings.OLLAMA_BASE_URL,
                    settings.OLLAMA_EMBEDDING_MODEL,
                    settings.MATCH_EMBEDDING_TIMEOUT_SECONDS,
                )
            )
    return providers


def _cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise LLMOutputError("Embedding provider returned vectors with mismatched sizes")
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return max(0.0, min(1.0, dot / (left_norm * right_norm)))


def _cache_key(provider_name: str, text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"{provider_name}:{digest}"


def _cached_embedding(key: str) -> list[float] | None:
    with _cache_lock:
        cached = _embedding_cache.get(key)
        if cached is None:
            return None
        expires_at, vector = cached
        if expires_at <= time.monotonic():
            del _embedding_cache[key]
            return None
        _embedding_cache.move_to_end(key)
        return vector


def _store_embeddings(keys: list[str], vectors: list[list[float]]) -> None:
    now = time.monotonic()
    with _cache_lock:
        for key, vector in zip(keys, vectors, strict=True):
            _embedding_cache[key] = (now + _CACHE_TTL_SECONDS, vector)
            _embedding_cache.move_to_end(key)
        while len(_embedding_cache) > _CACHE_SIZE:
            _embedding_cache.popitem(last=False)


def _scores_with_provider(
    provider: EmbeddingProvider, texts: list[str]
) -> list[float]:
    keys = [_cache_key(provider.name, text) for text in texts]
    vectors: list[list[float] | None] = [_cached_embedding(key) for key in keys]
    missing_indices = [i for i, vector in enumerate(vectors) if vector is None]
    if missing_indices:
        generated = provider.embed_texts([texts[i] for i in missing_indices])
        if len(generated) != len(missing_indices):
            raise LLMOutputError("Embedding provider returned an unexpected vector count")
        for index, vector in zip(missing_indices, generated, strict=True):
            vectors[index] = vector
        _store_embeddings([keys[i] for i in missing_indices], generated)

    resolved = [vector for vector in vectors if vector is not None]
    if len(resolved) != len(vectors):
        raise LLMOutputError("An embedding was not generated")
    candidate = resolved[0]
    return [_cosine(candidate, vector) for vector in resolved[1:]]


def semantic_similarity_scores(
    resume_text: str, job_texts: list[str]
) -> list[float | None]:
    if not job_texts:
        return []
    if not resume_text.strip():
        return [None] * len(job_texts)
    normalized_texts = [resume_text[:12000]] + [text[:6000] for text in job_texts]
    for provider in _configured_providers():
        try:
            return _scores_with_provider(provider, normalized_texts)
        except (LLMUnavailableError, LLMOutputError) as exc:
            logger.warning(
                "Semantic matching provider '%s' unavailable: %s",
                provider.name,
                exc,
            )
    return [None] * len(job_texts)
