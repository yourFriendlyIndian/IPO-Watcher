"""Abstract base class for all AI providers."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class AIMessage:
    role: str   # "user" or "assistant"
    content: str


@dataclass
class AIResponse:
    content: str
    input_tokens: int
    output_tokens: int
    model: str
    provider: str


class BaseAIProvider(ABC):
    @abstractmethod
    def complete(
        self,
        messages: list[AIMessage],
        system_prompt: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.3,
    ) -> AIResponse:
        """Run a chat completion and return a structured response."""

    @abstractmethod
    def count_tokens(self, text: str) -> int:
        """Estimate token count for the given text."""
