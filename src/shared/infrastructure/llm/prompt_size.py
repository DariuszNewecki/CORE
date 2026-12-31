# src/shared/infrastructure/llm/prompt_size.py
"""How many tokens a prompt and its answer need (#1762).

CORE has no tokenizer for the models it can be connected to, so this is an
estimate, on the safe side: source code and English take three to four
characters a token.
"""

from __future__ import annotations


_CHARS_PER_TOKEN = 3


# ID: dd9437b3-7703-4069-89bb-5f19139ed324
def tokens_needed(prompt: str, system_prompt: str, answer: int) -> int:
    """The estimate for both texts, plus the *answer* the model may write."""
    return (len(prompt) + len(system_prompt)) // _CHARS_PER_TOKEN + 1 + answer
