"""Abstract base interface for AI model providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal


@dataclass
class Message:
    """A single message in a conversation with an AI model."""

    role: Literal["system", "user", "assistant"]
    content: str


@dataclass
class ProviderResponse:
    """Response from an AI model provider."""

    content: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
    metadata: dict = field(default_factory=dict)


class BaseProvider(ABC):
    """Abstract base class for AI model providers.

    Each provider implementation wraps a specific AI API (Claude, OpenAI, etc.)
    and normalizes the request/response format.
    """

    name: str
    """Human-readable provider name."""

    @abstractmethod
    async def complete(
        self,
        messages: list[Message],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ProviderResponse:
        """Send a completion request to the AI model.

        Args:
            messages: List of conversation messages.
            model: The model identifier to use.
            temperature: Sampling temperature (0.0 = deterministic).
            max_tokens: Maximum tokens in the response.

        Returns:
            Normalized provider response.
        """
        ...

    @abstractmethod
    def is_configured(self) -> bool:
        """Check if this provider has valid API credentials.

        Returns:
            True if the provider is ready to use.
        """
        ...


# Model tier mapping: tier -> [(provider_name, model_id), ...]
MODEL_TIERS: dict[str, list[tuple[str, str]]] = {
    "fast": [
        ("groq", "llama-3.3-70b-versatile"),
        ("mistral", "mistral-small-latest"),
        ("claude", "claude-haiku-4-5-20251001"),
    ],
    "balanced": [
        ("claude", "claude-sonnet-4-6"),
        ("openai", "gpt-4o-mini"),
        ("gemini", "gemini-2.0-flash"),
    ],
    "powerful": [
        ("claude", "claude-sonnet-4-6"),
        ("openai", "gpt-4o"),
        ("gemini", "gemini-2.5-pro"),
    ],
}
