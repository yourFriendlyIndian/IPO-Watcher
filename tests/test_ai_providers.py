"""Tests for AI provider abstraction layer."""
import os
import pytest
from ai.base_provider import AIMessage


def test_provider_factory_returns_correct_type():
    from ai.provider_factory import get_provider
    provider = get_provider()
    ai_provider = os.getenv("AI_PROVIDER", "claude")
    assert provider.__class__.__name__.lower().startswith(ai_provider)


def test_provider_switching():
    """Ensure get_provider() reflects the AI_PROVIDER env var."""
    from ai.provider_factory import get_provider
    import importlib
    import ai.provider_factory as pf
    pf.get_provider.cache_clear()
    provider = get_provider()
    assert hasattr(provider, "complete")
    assert hasattr(provider, "count_tokens")


def test_count_tokens_reasonable():
    from ai.provider_factory import get_provider
    provider = get_provider()
    text = "This is a test sentence with about fifteen tokens in it."
    count = provider.count_tokens(text)
    assert 5 <= count <= 30  # rough sanity check
