"""Unit tests for framework-independent pieces: event bus, UTC type, LLM providers."""

import math
from datetime import datetime

import pytest

from app.core.config import Settings
from app.core.events import WILDCARD, DomainEvent, EventBus
from app.core.types import UTCDateTime
from app.llm import ChatMessage, get_llm_provider
from app.llm.mock import MockLLMProvider


def test_event_bus_dispatches_specific_then_wildcard():
    bus, seen = EventBus(), []
    bus.subscribe("a.happened", lambda db, e: seen.append(("specific", e.name)))
    bus.subscribe(WILDCARD, lambda db, e: seen.append(("wildcard", e.name)))
    bus.publish(None, DomainEvent("a.happened", "thing", "1"))
    bus.publish(None, DomainEvent("b.happened", "thing", "2"))
    assert seen == [
        ("specific", "a.happened"),
        ("wildcard", "a.happened"),
        ("wildcard", "b.happened"),
    ]


def test_event_bus_subscribe_is_idempotent():
    bus, calls = EventBus(), []

    def handler(db, e):
        calls.append(e)

    bus.subscribe("x", handler)
    bus.subscribe("x", handler)
    bus.publish(None, DomainEvent("x", "t", "1"))
    assert len(calls) == 1


def test_utc_type_rejects_naive_datetimes():
    with pytest.raises(ValueError):
        UTCDateTime().process_bind_param(datetime(2030, 1, 1, 10), None)


def test_mock_llm_is_deterministic():
    llm = MockLLMProvider()
    msgs = [ChatMessage("system", "be brief"), ChatMessage("user", "How do I reschedule?")]
    assert llm.complete(msgs) == llm.complete(msgs) == "[mock-llm] How do I reschedule?"


def test_mock_embeddings_normalised_and_semantic_enough():
    llm = MockLLMProvider()
    a, b, c = llm.embed(
        [
            "appointment cancellation policy",
            "cancellation policy appointment",
            "parking garage hours",
        ]
    )

    def cos(x, y):
        return sum(i * j for i, j in zip(x, y, strict=True))

    assert math.isclose(math.sqrt(cos(a, a)), 1.0)
    assert cos(a, b) > 0.99  # bag of words: same words, any order -> same vector
    assert cos(a, c) < 0.5  # no shared words -> low similarity
    # Limitation (documented): synonyms are NOT similar under feature hashing.


def test_provider_factory():
    assert get_llm_provider(Settings(llm_provider="mock")).name == "mock"
    assert get_llm_provider(Settings(llm_provider="ollama")).name == "ollama"
    with pytest.raises(ValueError):
        get_llm_provider(Settings(llm_provider="nope"))


def test_production_requires_real_secret():
    with pytest.raises(ValueError):
        Settings(environment="production", jwt_secret="dev-only-insecure-secret-change-me")
