from __future__ import annotations

import logging

from app.core.config import settings
from app.services.llm.base import (
    LLMClient,
    LLMError,
    LLMOutputError,
    LLMUnavailableError,
)
from app.services.llm.fallback import generate_with_fallback
from app.services.llm.gemini import GeminiClient
from app.services.llm.groq import GroqClient
from app.services.llm.ollama import OllamaClient

logger = logging.getLogger(__name__)


def get_llm_chain() -> list[LLMClient]:
    """Parse settings.LLM_PROVIDER_CHAIN and instantiate available providers in order.

    Providers without credentials are logged and skipped without crashing.
    """
    raw_chain = settings.LLM_PROVIDER_CHAIN or ""
    provider_names = [p.strip().lower() for p in raw_chain.split(",") if p.strip()]

    chain: list[LLMClient] = []

    for name in provider_names:
        if name == "ollama":
            chain.append(
                OllamaClient(
                    base_url=settings.OLLAMA_BASE_URL,
                    model=settings.OLLAMA_MODEL,
                    timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
                )
            )
        elif name == "gemini":
            if not settings.GEMINI_API_KEY:
                logger.warning(
                    "LLM provider 'gemini' skipped: missing GEMINI_API_KEY."
                )
            elif not settings.GEMINI_MODEL:
                logger.warning(
                    "LLM provider 'gemini' skipped: missing GEMINI_MODEL."
                )
            else:
                chain.append(
                    GeminiClient(
                        api_key=settings.GEMINI_API_KEY,
                        model=settings.GEMINI_MODEL,
                        embedding_model=settings.GEMINI_EMBEDDING_MODEL,
                        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
                    )
                )
        elif name == "groq":
            if not settings.GROQ_API_KEY:
                logger.warning(
                    "LLM provider 'groq' skipped: missing GROQ_API_KEY."
                )
            elif not settings.GROQ_MODEL:
                logger.warning(
                    "LLM provider 'groq' skipped: missing GROQ_MODEL."
                )
            else:
                chain.append(
                    GroqClient(
                        api_key=settings.GROQ_API_KEY,
                        model=settings.GROQ_MODEL,
                        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
                    )
                )
        else:
            logger.warning("Unrecognized LLM provider '%s' in chain; skipping.", name)

    if not chain:
        raise LLMUnavailableError(
            f"No valid LLM providers available in chain: '{settings.LLM_PROVIDER_CHAIN}'"
        )

    return chain


__all__ = [
    "GeminiClient",
    "GroqClient",
    "LLMClient",
    "LLMError",
    "LLMOutputError",
    "LLMUnavailableError",
    "OllamaClient",
    "generate_with_fallback",
    "get_llm_chain",
]
