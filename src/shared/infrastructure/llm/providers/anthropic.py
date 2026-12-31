# src/shared/infrastructure/llm/providers/anthropic.py

"""
Provides an AIProvider implementation for the Anthropic Messages API.
Uses httpx directly — no Anthropic SDK dependency required.
"""

from __future__ import annotations

from typing import Any

import httpx

from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger

from .base import WINDOW_TIMEOUT_SEC, AIProvider


logger = getLogger(__name__)

_DEFAULT_API_URL = "https://api.anthropic.com"
_ANTHROPIC_VERSION = "2023-06-01"
_DEFAULT_SYSTEM = "You are a helpful assistant."

# Models that take thinking {"type": "between_tools"} to turn off up-front
# thinking. Only Claude Sonnet 5.5 accepts it; every other model returns a 400
# (docs: build-with-claude/thinking-troubleshooting, "Thinking support ... by
# model"). On Sonnet 5.5 thinking otherwise runs by default and counts toward
# max_tokens, which these single-shot calls size for the answer alone.
_BETWEEN_TOOLS_PREFIXES = ("claude-sonnet-5-5",)


def _thinking_setting(model_name: str | None) -> dict[str, str] | None:
    """The ``thinking`` field for *model_name*, or None to send none."""
    if model_name and model_name.startswith(_BETWEEN_TOOLS_PREFIXES):
        return {"type": "between_tools"}
    return None


def _answer_text(data: dict[str, Any]) -> str:
    """The text of a Messages API response: every ``text`` block, in order.

    A response can open with ``thinking`` blocks (Claude 5 models think by
    default), so the first block is not necessarily the answer. A refusal or
    a response with no text block fails loudly, naming the stop reason.
    """
    stop_reason = data.get("stop_reason")
    if stop_reason == "refusal":
        raise RuntimeError(
            f"Anthropic model refused the request (stop_reason=refusal, "
            f"details={data.get('stop_details')!r})"
        )
    texts = [
        block.get("text", "")
        for block in data.get("content") or []
        if block.get("type") == "text"
    ]
    if not texts:
        raise RuntimeError(
            f"Anthropic response has no text block (stop_reason={stop_reason!r})"
        )
    return "".join(texts)


# ID: 2d8c99c4-d804-4e2a-82f0-ba59b0d73b65
class AnthropicProvider(AIProvider):
    """Provider for the Anthropic Messages API."""

    def _prepare_headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": _ANTHROPIC_VERSION,
        }
        if self.api_key:
            headers["x-api-key"] = self.api_key
        return headers

    async def _read_window(self) -> int | None:
        api_url = self.api_url if self.api_url else _DEFAULT_API_URL
        async with httpx.AsyncClient(timeout=WINDOW_TIMEOUT_SEC) as client:
            response = await client.get(
                f"{api_url}/v1/models/{self.model_name}", headers=self.headers
            )
            response.raise_for_status()
            return int(response.json().get("max_input_tokens") or 0)

    # ID: b9350148-e8e8-42f9-aacf-23b132b8004c
    async def chat_completion(
        self,
        prompt: str,
        user_id: str,
        system_prompt: str = "",
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
        usage_sink: dict[str, Any] | None = None,
    ) -> str:
        """
        Generates a chat completion using the Anthropic Messages API.

        Args:
            prompt: User-turn content.
            user_id: Audit identifier (not forwarded — Anthropic API has no user field).
            system_prompt: Constitutional system prompt. Falls back to a neutral
                           default when empty.
            max_tokens: Maximum tokens to generate. When None, falls back to the
                        operational default.
            response_format: Optional provider-agnostic structured-output contract.

                Currently ignored for Anthropic in this implementation.
                Anthropic structured output requires a different mapping model
                (typically tool use / constrained interfaces), so unsupported
                formats safely fall back to standard text generation.
        """
        if max_tokens is None:
            max_tokens = load_operational_config().llm.default_max_tokens
        if response_format:
            logger.debug(
                "AnthropicProvider received response_format type '%s' but will ignore it "
                "and fall back to standard text generation.",
                response_format.get("type"),
            )

        api_url = self.api_url if self.api_url else _DEFAULT_API_URL
        endpoint = f"{api_url}/v1/messages"
        effective_system = (
            system_prompt.strip() if system_prompt.strip() else _DEFAULT_SYSTEM
        )

        payload = {
            "model": self.model_name,
            "max_tokens": max_tokens,
            "system": effective_system,
            "messages": [
                {"role": "user", "content": prompt},
            ],
        }
        thinking = _thinking_setting(self.model_name)
        if thinking is not None:
            payload["thinking"] = thinking

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(endpoint, headers=self.headers, json=payload)
            response.raise_for_status()
            data = response.json()
            if usage_sink is not None:
                usage = data.get("usage") or {}
                if "input_tokens" in usage:
                    usage_sink["prompt_tokens"] = int(usage["input_tokens"])
                if "output_tokens" in usage:
                    usage_sink["completion_tokens"] = int(usage["output_tokens"])
                if "stop_reason" in data:
                    usage_sink["stop_reason"] = data["stop_reason"]
            return _answer_text(data)

    # ID: eb185ea3-e901-46c7-94ca-725a6ece1c25
    async def get_embedding(
        self,
        text: str,
        usage_sink: dict[str, Any] | None = None,
    ) -> list[float]:
        """Not supported — Anthropic does not offer an embeddings endpoint."""
        raise NotImplementedError(
            "AnthropicProvider does not support embeddings. "
            "Use OllamaProvider or OpenAIProvider for embedding generation."
        )
