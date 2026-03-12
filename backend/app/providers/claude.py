"""Anthropic Claude provider implementation."""

import logging

import httpx

from app.config import settings
from app.providers.base import BaseProvider, Message, ProviderResponse

logger = logging.getLogger(__name__)

# Rough cost per token (USD) for common models
_COST_PER_1K: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-6": (0.003, 0.015),
    "claude-haiku-4-5-20251001": (0.0008, 0.004),
}


class ClaudeProvider(BaseProvider):
    """AI provider for Anthropic Claude models."""

    name = "claude"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or settings.claude_api_key
        self.base_url = "https://api.anthropic.com/v1"

    async def complete(
        self,
        messages: list[Message],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ProviderResponse:
        """Send a completion request to the Claude API."""
        # Separate system message from conversation messages
        system_text = ""
        api_messages: list[dict[str, str]] = []
        for msg in messages:
            if msg.role == "system":
                system_text += msg.content + "\n"
            else:
                api_messages.append({"role": msg.role, "content": msg.content})

        payload: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": api_messages,
        }
        if system_text.strip():
            payload["system"] = system_text.strip()

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{self.base_url}/messages",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        content = ""
        for block in data.get("content", []):
            if block.get("type") == "text":
                content += block["text"]

        input_tokens = data.get("usage", {}).get("input_tokens", 0)
        output_tokens = data.get("usage", {}).get("output_tokens", 0)

        # Estimate cost
        rates = _COST_PER_1K.get(model, (0.003, 0.015))
        cost = (input_tokens / 1000) * rates[0] + (output_tokens / 1000) * rates[1]

        return ProviderResponse(
            content=content,
            model=data.get("model", model),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=cost,
            metadata={"stop_reason": data.get("stop_reason")},
        )

    def is_configured(self) -> bool:
        return bool(self.api_key)
