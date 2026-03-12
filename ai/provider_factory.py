"""Returns the configured AI provider. Change AI_PROVIDER in .env to switch."""
from functools import lru_cache
from .base_provider import BaseAIProvider


@lru_cache(maxsize=1)
def get_provider() -> BaseAIProvider:
    from config import config
    config.validate_ai_provider()

    if config.AI_PROVIDER == "claude":
        from .claude_provider import ClaudeProvider
        return ClaudeProvider(api_key=config.ANTHROPIC_API_KEY, model=config.CLAUDE_MODEL)

    if config.AI_PROVIDER == "openai":
        from .openai_provider import OpenAIProvider
        return OpenAIProvider(api_key=config.OPENAI_API_KEY, model=config.OPENAI_MODEL)

    raise ValueError(f"Unknown AI_PROVIDER: {config.AI_PROVIDER}")
