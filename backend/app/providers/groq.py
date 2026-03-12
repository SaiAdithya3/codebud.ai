"""Groq provider implementation."""

import httpx

from app.config import settings
from app.providers.base import BaseProvider, Message, ProviderResponse


class GroqProvider(BaseProvider):
    """AI provider for Groq inference (OpenAI-compatible API)."""

    name = "groq"

    def __init__(self) -> None:
        """Initialize the Groq provider."""
        self.api_key = settings.groq_api_key
        self.base_url = "https://api.groq.com/openai/v1"

    async def complete(
        self,
        messages: list[Message],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ProviderResponse:
        """Send a completion request to the Groq API.

        Args:
            messages: List of conversation messages.
            model: Groq model identifier.
            temperature: Sampling temperature.
            max_tokens: Maximum response tokens.

        Returns:
            Normalized provider response.
        """
        ...

    def is_configured(self) -> bool:
        """Check if Groq API key is set.

        Returns:
            True if API key is available.
        """
        return bool(self.api_key)
