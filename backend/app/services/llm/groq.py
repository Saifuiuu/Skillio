from __future__ import annotations

import json
from typing import Any

import httpx

from app.services.llm.base import LLMClient, LLMOutputError, LLMUnavailableError


class GroqClient(LLMClient):
    """Groq chat-completions client using JSON mode for structured output."""

    _API_URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
    ) -> None:
        if not api_key.strip():
            raise ValueError("Groq API key cannot be empty")
        if not model.strip():
            raise ValueError("Groq model cannot be empty")
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds

    @property
    def name(self) -> str:
        return f"groq:{self.model}"

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(
                    self._API_URL,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(
                f"Could not connect to Groq: {type(exc).__name__}"
            ) from exc

        if response.is_error:
            raise LLMUnavailableError(f"Groq returned HTTP {response.status_code}")
        try:
            result = response.json()
        except ValueError as exc:
            raise LLMOutputError("Groq returned an invalid JSON response") from exc
        if not isinstance(result, dict):
            raise LLMOutputError("Groq response must be a JSON object")
        return result

    def generate_json(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        system_with_schema = (
            f"{system}\n\nReturn JSON matching this schema:\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        response = self._post(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_with_schema},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0,
                "response_format": {"type": "json_object"},
            }
        )
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMOutputError("Groq response did not contain a choice")
        choice = choices[0]
        message = choice.get("message") if isinstance(choice, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content:
            raise LLMOutputError("Groq response did not contain message content")
        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMOutputError("Groq returned invalid JSON content") from exc
        if not isinstance(result, dict):
            raise LLMOutputError("Groq JSON output must be an object")
        return result
