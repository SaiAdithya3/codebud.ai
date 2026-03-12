"""Google Gemini provider implementation."""

import logging

import httpx

from app.config import settings
from app.providers.base import BaseProvider, Message, ProviderResponse

logger = logging.getLogger(__name__)

# Rough cost per 1k tokens (USD): (input, output)
_COST_PER_1K: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.00015, 0.0006),
    "gemini-2.5-pro": (0.00125, 0.01),
    "gemini-2.0-flash": (0.0001, 0.0004),
}


class GeminiProvider(BaseProvider):
    """AI provider for Google Gemini models."""

    name = "gemini"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or settings.gemini_api_key
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"

    async def complete(
        self,
        messages: list[Message],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> ProviderResponse:
        """Send a completion request to the Gemini API."""
        system_text = ""
        contents: list[dict] = []
        for msg in messages:
            if msg.role == "system":
                system_text += msg.content + "\n"
            else:
                role = "model" if msg.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": msg.content}]})

        payload: dict = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_text.strip():
            payload["systemInstruction"] = {"parts": [{"text": system_text.strip()}]}

        url = f"{self.base_url}/models/{model}:generateContent?key={self.api_key}"

        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        content = ""
        try:
            candidates = data.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                for part in parts:
                    content += part.get("text", "")
        except (IndexError, KeyError, TypeError):
            logger.warning("Unexpected Gemini response structure")

        usage = data.get("usageMetadata", {})
        input_tokens = usage.get("promptTokenCount", 0)
        output_tokens = usage.get("candidatesTokenCount", 0)

        rates = _COST_PER_1K.get(model, (0.00015, 0.0006))
        cost = (input_tokens / 1000) * rates[0] + (output_tokens / 1000) * rates[1]

        return ProviderResponse(
            content=content,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=cost,
            metadata={"finish_reason": data.get("candidates", [{}])[0].get("finishReason") if data.get("candidates") else None},
        )

    def is_configured(self) -> bool:
        return bool(self.api_key)
