# tests/shared/infrastructure/llm/test_prompt_fits_the_model.py
"""A prompt that does not fit the model is never sent, and never cut (#1762).

The stand-in server answers as Ollama 0.40.2 did when it was tried: 6,020 tokens
in its default window of 4,096 gave HTTP 200 after reading 2,050 of them. With
``truncate: false`` it gave HTTP 400 and both numbers.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from shared.exceptions import PromptTooLongError
from shared.infrastructure.llm.client import LLMClient
from shared.infrastructure.llm.fallback_client import FallbackAwareLLMClient
from shared.infrastructure.llm.providers.anthropic import AnthropicProvider
from shared.infrastructure.llm.providers.base import AIProvider
from shared.infrastructure.llm.providers.ollama import OllamaProvider
from shared.infrastructure.llm.providers.openai import OpenAIProvider


class _Server:
    """Counts one token for every *chars* characters."""

    def __init__(self, window: int | None, chars: float = 4) -> None:
        self.window, self.chars = window, chars
        self.chats: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if "/v1/models/" in request.url.path:
            return httpx.Response(200, json={"max_input_tokens": self.window})
        if request.url.path == "/api/show":
            if self.window is None:
                return httpx.Response(500)
            info = {"general.architecture": "q", "q.context_length": self.window}
            return httpx.Response(200, json={"model_info": info})
        body = json.loads(request.content)
        self.chats.append(body)
        tokens = int(sum(len(m["content"]) for m in body["messages"]) / self.chars)
        room = min(body["options"].get("num_ctx", 4096), self.window or 10**9)
        if tokens > room:
            if body.get("truncate") is False:
                text = (
                    f"request ({tokens} tokens) exceeds the available context size "
                    f"({room} tokens), try increasing it"
                )
                return httpx.Response(400, json={"error": text})
            tokens = room // 2
        answer = {"message": {"content": "ok"}, "prompt_eval_count": tokens}
        return httpx.Response(200, json=answer)


@pytest.fixture
def connect(monkeypatch: pytest.MonkeyPatch):
    real = httpx.AsyncClient

    def _connect(provider: AIProvider, server: _Server) -> LLMClient:
        monkeypatch.setattr(
            httpx,
            "AsyncClient",
            lambda **kw: real(transport=httpx.MockTransport(server), **kw),
        )
        config = MagicMock(get_rate_limit=AsyncMock(return_value=0))
        client = LLMClient(provider, config)
        client._semaphore = asyncio.Semaphore(1)
        return client

    return _connect


def _ollama() -> OllamaProvider:
    return OllamaProvider("http://ollama.test", "small-model")


async def _ask(client: Any, size: int) -> str:
    return await client.make_request_with_system_async(
        prompt="x" * size, system_prompt="the rules", max_tokens=1000
    )


async def test_a_prompt_that_is_too_long_never_reaches_the_model(connect) -> None:
    server = _Server(window=8192)
    with pytest.raises(PromptTooLongError) as stopped:
        await _ask(connect(_ollama(), server), 30_000)
    assert server.chats == []
    text = str(stopped.value)
    assert "needs about 11004 tokens" in text  # how much is needed
    assert "small-model has 8192" in text  # how much the model has
    assert "--chat-model" in text  # what to do


async def test_ollama_is_asked_for_the_window_that_is_needed(connect) -> None:
    server = _Server(window=32768)
    assert await _ask(connect(_ollama(), server), 37_500) == "ok"
    (chat,) = server.chats
    assert chat["options"]["num_ctx"] == 16384
    assert chat["truncate"] is False


async def test_a_window_is_never_asked_above_the_models_own(connect) -> None:
    server = _Server(window=12000)
    await _ask(connect(_ollama(), server), 30_000)
    assert server.chats[0]["options"]["num_ctx"] == 12000


async def test_when_the_server_counts_more_it_is_stopped_and_not_tried_again(
    connect,
) -> None:
    """The estimate is not exact; Ollama's own count then decides."""
    server = _Server(window=None, chars=1)
    with (
        patch("shared.infrastructure.llm.client.asyncio.sleep", AsyncMock()),
        pytest.raises(PromptTooLongError) as stopped,
    ):
        await _ask(connect(_ollama(), server), 30_000)
    assert len(server.chats) == 1
    assert (stopped.value.needed, stopped.value.window) == (31_009, 16384)


@pytest.mark.parametrize(
    ("provider", "window"),
    [
        (_ollama(), 8192),
        (AnthropicProvider("https://claude.test", "claude-x"), 1_000_000),
        (OpenAIProvider("https://openai.test/v1", "gpt-x"), None),
    ],
)
async def test_the_window_is_what_the_server_says_or_unknown(
    connect, provider: AIProvider, window: int | None
) -> None:
    client = connect(provider, _Server(window=window or 5))
    assert await client.model_window() == (provider.model_name, window)


async def test_an_unknown_window_does_not_refuse(connect) -> None:
    server = _Server(window=None)
    assert await _ask(connect(_ollama(), server), 200_000) == "ok"


async def test_the_window_of_a_role_is_that_of_the_model_used_next(connect) -> None:
    client = connect(_ollama(), _Server(window=8192))
    role = FallbackAwareLLMClient([AsyncMock(return_value=client)], ["a"])
    assert await role.model_window() == ("small-model", 8192)
    assert role.served_model is None
