from __future__ import annotations

import json

import pytest

from shared.ai.prompt_model import PromptModel
from will.remediation.llm import PROMPT_NAME, build_prompt_context, parse_repair_reply
from will.remediation.models import _RemediationPlan


# ID: 80f8c532-3441-40b0-889c-a4c4c1408ed2
def test_prompt_context_fills_every_input_of_the_prompt() -> None:
    plan = _RemediationPlan(
        file_path="pkg/mod.py",
        original_source="def foo():\n    return {1: 2}\n",
        baseline_sha="sha",
        violations_summary="violates RULE-123",
        architectural_context={"role": "utility"},
        context_text="",
    )
    context = build_prompt_context(plan, "RULE-123")

    model = PromptModel.load(PROMPT_NAME)
    assert set(context) == set(model.manifest.required_inputs)
    prompt = model._artifact.user_template.format(**context)
    assert "return {1: 2}" in prompt
    assert prompt.count("(first attempt)") == 2


# ID: 998f72b4-6b0c-4b52-8a35-2f1f2b7c9a11
def test_parse_repair_reply_returns_the_code() -> None:
    code = "def foo():\n    return 42\n"
    assert parse_repair_reply(json.dumps({"code": code})) == code
    assert parse_repair_reply(f"```json\n{json.dumps({'code': code})}\n```") == code


@pytest.mark.parametrize(
    "reply", ["", "no json", "[1]", "{}", '{"code": 3}', '{"code": "def x(:"}']
)
# ID: 0c6b7f1e-55f0-4c1f-9a34-7a1c1f1f4c12
def test_parse_repair_reply_says_what_is_wrong(reply: str) -> None:
    with pytest.raises(ValueError, match=r"reply|code"):
        parse_repair_reply(reply)
