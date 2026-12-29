# src/will/remediation/llm.py
"""
What RemediationCeremony sends to RemoteCoder, and how it reads the reply.

The call itself, and asking again after a refused fix, belong to
PromptModelIterativeAgent (#1684). No file writes. No Blackboard writes.
"""

from __future__ import annotations

import ast
import json
from typing import Any

from shared.ai.response_parser import extract_json

from .models import _RemediationPlan


PROMPT_NAME = "violation_remediator"

_FIRST_ATTEMPT = "(first attempt)"


# ID: ec3cb865-1457-4410-b10c-96b1dcbb60d7
def build_prompt_context(
    plan: _RemediationPlan, target_rule: str | None
) -> dict[str, Any]:
    """The inputs of the ``violation_remediator`` prompt for the first attempt.

    architectural_context is advisory evidence: it describes the detected file
    role and candidate strategies. It is NOT a planning directive. The fix
    must satisfy the violated rule; the context informs, not commands.
    """
    return {
        "file_path": plan.file_path,
        "source_code": plan.original_source,
        "context_package": plan.context_text or "(no additional context)",
        "violations": plan.violations_summary,
        "architectural_context": json.dumps(plan.architectural_context, indent=2),
        "rule_id": target_rule,
        "previous_code": _FIRST_ATTEMPT,
        "violations_summary": _FIRST_ATTEMPT,
    }


# ID: f225bd9e-e9c4-4497-8305-7fd1db7d5a3b
def parse_repair_reply(reply: str) -> str:
    """The repaired file from the reply's ``code`` field. Raises ValueError,
    worded for the model, when the reply holds no valid Python file."""
    try:
        parsed = extract_json(reply)
    except ValueError as exc:  # json.JSONDecodeError is one
        raise ValueError(f"The reply is not a valid JSON object: {exc}") from exc

    code = parsed.get("code") if isinstance(parsed, dict) else None
    if not isinstance(code, str) or not code.strip():
        raise ValueError(
            'The reply has no "code" field with the complete Python file in it.'
        )
    try:
        ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f'The "code" field is not valid Python: {exc}') from exc
    return code
