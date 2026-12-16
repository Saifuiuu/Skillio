from __future__ import annotations

import json
import math
from typing import Any
from urllib.parse import quote

import httpx

from app.services.llm.base import LLMClient, LLMOutputError, LLMUnavailableError


class GeminiClient(LLMClient):
    """Gemini REST client for structured text generation and embeddings."""

    _API_ROOT = "https://generativelanguage.googleapis.com/v1beta"
    _MAX_EMBEDDING_BATCH = 64

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        embedding_model: str = "gemini-embedding-2",
        timeout_seconds: float = 60.0,
    ) -> None:
        if not api_key.strip():
            raise ValueError("Gemini API key cannot be empty")
        if not model.strip():
            raise ValueError("Gemini model cannot be empty")
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.embedding_model = embedding_model.strip()
        self.timeout_seconds = timeout_seconds

    @property
    def name(self) -> str:
        return f"gemini:{self.model}"

    @staticmethod
    def _model_path(model: str) -> str:
        return quote(model.removeprefix("models/"), safe="-.")

    def _post(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(
                    url,
                    headers={"x-goog-api-key": self.api_key},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(
                f"Could not connect to Gemini: {type(exc).__name__}"
            ) from exc

        if response.is_error:
            raise LLMUnavailableError(
                f"Gemini returned HTTP {response.status_code}"
            )
        try:
            result = response.json()
        except ValueError as exc:
            raise LLMOutputError("Gemini returned an invalid JSON response") from exc
        if not isinstance(result, dict):
            raise LLMOutputError("Gemini response must be a JSON object")
        return result

    def generate_json(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        url = (
            f"{self._API_ROOT}/models/{self._model_path(self.model)}:generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            },
        }
        response = self._post(url, payload)
        candidates = response.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise LLMOutputError("Gemini response did not contain a candidate")
        candidate = candidates[0]
        if not isinstance(candidate, dict):
            raise LLMOutputError("Gemini candidate had an unexpected format")
        content = candidate.get("content", {})
        parts = content.get("parts", []) if isinstance(content, dict) else []
        text = "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        )
        if not text:
            raise LLMOutputError("Gemini candidate did not contain text")
        try:
            result = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMOutputError("Gemini returned invalid JSON content") from exc
        if not isinstance(result, dict):
            raise LLMOutputError("Gemini JSON output must be an object")
        return result

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not self.embedding_model:
            raise LLMUnavailableError("Gemini embedding model is not configured")
        embeddings: list[list[float]] = []
        model_path = self._model_path(self.embedding_model)
        url = f"{self._API_ROOT}/models/{model_path}:batchEmbedContents"

        for start in range(0, len(texts), self._MAX_EMBEDDING_BATCH):
            batch = texts[start : start + self._MAX_EMBEDDING_BATCH]
            payload = {
                "requests": [
                    {
                        "model": f"models/{model_path}",
                        "content": {"parts": [{"text": text}]},
                        "taskType": "SEMANTIC_SIMILARITY",
                    }
                    for text in batch
                ]
            }
            response = self._post(url, payload)
            rows = response.get("embeddings")
            if not isinstance(rows, list) or len(rows) != len(batch):
                raise LLMOutputError("Gemini returned an unexpected embedding count")
            for row in rows:
                values = row.get("values") if isinstance(row, dict) else None
                if (
                    not isinstance(values, list)
                    or not values
                    or any(
                        not isinstance(value, (int, float))
                        or not math.isfinite(float(value))
                        for value in values
                    )
                ):
                    raise LLMOutputError("Gemini returned an invalid embedding vector")
                embeddings.append([float(value) for value in values])
        return embeddings
