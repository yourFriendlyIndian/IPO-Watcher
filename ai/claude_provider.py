"""Anthropic Claude provider implementation."""
from typing import Optional
import anthropic
from .base_provider import BaseAIProvider, AIMessage, AIResponse


class ClaudeProvider(BaseAIProvider):
    def __init__(self, api_key: str, model: str):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def complete(
        self,
        messages: list[AIMessage],
        system_prompt: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.3,
    ) -> AIResponse:
        kwargs = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        if system_prompt:
            kwargs["system"] = system_prompt

        response = self.client.messages.create(**kwargs)
        return AIResponse(
            content=response.content[0].text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            model=self.model,
            provider="claude",
        )

    def count_tokens(self, text: str) -> int:
        # Rough estimate: ~3 chars per token for mixed English/financial text
        return len(text) // 3
