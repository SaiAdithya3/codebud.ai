"""Mistral AI provider implementation."""

import httpx

from app.config import settings
from app.providers.base import BaseProvider, Message, ProviderResponse


class MistralProvider(BaseProvider):
    """AI provider for Mistral AI models."""

    name = "mistral"

    def __init__(self) -> None:
        """Initialize the Mistral provider."""
        self.api_key = settings.mistral_api_key
        self.base_url = "https://api.mistral.ai/v1"

    async def complete(
        self,
        messages: list[Message],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ProviderResponse:
        """Send a completion request to the Mistral API.

        Args:
            messages: List of conversation messages.
            model: Mistral model identifier.
            temperature: Sampling temperature.
            max_tokens: Maximum response tokens.

        Returns:
            Normalized provider response.
        """
        ...

    def is_configured(self) -> bool:
        """Check if Mistral API key is set.

        Returns:
            True if API key is available.
        """
        return bool(self.api_key)
