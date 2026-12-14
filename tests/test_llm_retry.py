"""Přerušené spojení uprostřed streamované odpovědi se zkusí znovu (výpadek 14. 12. 2026)."""

import httpx
import pytest

from decarbotracker import llm
from decarbotracker.llm import ClaudeClient, LLMError
from decarbotracker.models import KeyFinding


class _Usage:
    input_tokens = 10
    output_tokens = 5
    cache_creation_input_tokens = 0
    cache_read_input_tokens = 0


class _Block:
    type = "text"
    text = '{"item_id": "a", "title_cs": "T", "text_cs": "X"}'


class _Message:
    model = "claude-sonnet-5-5"
    usage = _Usage()
    stop_reason = "end_turn"
    content = [_Block()]


def _client(settings, monkeypatch, failures):
    settings.anthropic_api_key = "sk-ant-test"
    c = ClaudeClient(settings)
    calls = {"n": 0}

    def fake(kwargs, model, server_fallback):
        calls["n"] += 1
        if calls["n"] <= failures:
            raise httpx.RemoteProtocolError("peer closed connection without sending complete message body")
        return _Message()

    monkeypatch.setattr(c, "_stream_once", fake)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    return c, calls


def test_interrupted_stream_is_retried(settings, monkeypatch):
    c, calls = _client(settings, monkeypatch, failures=2)
    parsed, _ = c.structured(model="claude-sonnet-5-5", system="s", user="u", schema=KeyFinding, max_tokens=100)
    assert parsed.title_cs == "T" and calls["n"] == 3


def test_repeated_interruption_becomes_llm_error(settings, monkeypatch):
    c, calls = _client(settings, monkeypatch, failures=5)
    with pytest.raises(LLMError):
        c.structured(model="claude-sonnet-5-5", system="s", user="u", schema=KeyFinding, max_tokens=100)
    assert calls["n"] == llm.STREAM_ATTEMPTS
