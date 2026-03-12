"""Lightweight LLM provider helper for review agents.

Provides a simple ``call_llm()`` function that iterates through the
configured MODEL_TIERS and returns the first successful response.
"""

from __future__ import annotations

import logging

from app.providers.base import MODEL_TIERS, Message

logger = logging.getLogger(__name__)


async def call_llm(
    messages: list[Message],
    model_tier: str = "balanced",
    temperature: float = 0.0,
    max_tokens: int = 2048,
) -> str:
    """Call an LLM using the provider tier system.

    Tries each provider in the requested tier until one succeeds.
    Returns empty string if no provider is available.

    Args:
        messages: Conversation messages.
        model_tier: One of 'fast', 'balanced', 'powerful'.
        temperature: Sampling temperature.
        max_tokens: Max tokens in the response.

    Returns:
        The LLM response content string, or empty string on failure.
    """
    from app.config import settings

    tier_models = MODEL_TIERS.get(model_tier, MODEL_TIERS["fast"])

    for provider_name, model_id in tier_models:
        if provider_name not in settings.available_providers:
            continue

        try:
            provider = _get_provider(provider_name)
            if provider is None:
                continue
            response = await provider.complete(
                messages=messages,
                model=model_id,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return response.content
        except Exception:
            logger.warning(
                "Provider %s failed, trying next",
                provider_name,
                exc_info=True,
            )
            continue

    logger.error("No LLM provider available for tier %s", model_tier)
    return ""


def _get_provider(name: str):  # noqa: ANN201
    """Instantiate a provider by name."""
    from app.config import settings
    from app.providers.claude import ClaudeProvider
    from app.providers.gemini import GeminiProvider
    from app.providers.groq import GroqProvider
    from app.providers.mistral import MistralProvider
    from app.providers.openai import OpenAIProvider

    providers = {
        "claude": lambda: ClaudeProvider(api_key=settings.claude_api_key),
        "openai": lambda: OpenAIProvider(api_key=settings.openai_api_key),
        "gemini": lambda: GeminiProvider(api_key=settings.gemini_api_key),
        "mistral": lambda: MistralProvider(api_key=settings.mistral_api_key),
        "groq": lambda: GroqProvider(api_key=settings.groq_api_key),
    }
    factory = providers.get(name)
    if factory is None:
        return None
    try:
        p = factory()
        return p if p.is_configured() else None
    except Exception:
        return None
