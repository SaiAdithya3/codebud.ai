"""OpenAI provider implementation."""

import httpx

from app.config import settings
from app.providers.base import BaseProvider, Message, ProviderResponse


class OpenAIProvider(BaseProvider):
    """AI provider for OpenAI models."""

    name = "openai"

    def __init__(self) -> None:
        """Initialize the OpenAI provider."""
        self.api_key = settings.openai_api_key
        self.base_url = "https://api.openai.com/v1"

    async def complete(
        self,
        messages: list[Message],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ProviderResponse:
        """Send a completion request to the OpenAI API.

        Args:
            messages: List of conversation messages.
            model: OpenAI model identifier.
            temperature: Sampling temperature.
            max_tokens: Maximum response tokens.

        Returns:
            Normalized provider response.
        """
        ...

    def is_configured(self) -> bool:
        """Check if OpenAI API key is set.

        Returns:
            True if API key is available.
        """
        return bool(self.api_key)
