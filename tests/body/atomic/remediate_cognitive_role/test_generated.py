from __future__ import annotations

import asyncio

from body.atomic.remediate_cognitive_role import remediate_cognitive_role
from shared.governance_token import authorize_execution


# ID: 19ad3232-1578-4c9c-bc2b-679221cc72a0
def test_remediate_cognitive_role():
    # Failure path: missing file_path -> early return with ok=False
    with authorize_execution("remediate.cognitive_role"):
        result = asyncio.run(
            remediate_cognitive_role(
                file_path=None,
                rule="ai.cognitive_role.no_hardcoded_string",
            )
        )

    assert result.action_id == "remediate.cognitive_role"
    assert result.ok is False
    assert result.data == {
        "rule": "ai.cognitive_role.no_hardcoded_string",
        "error": "Missing required parameter: file_path",
    }
    assert "finding_to_post" not in result.data

    # Also failure for empty string (falsy) file_path
    with authorize_execution("remediate.cognitive_role"):
        empty_result = asyncio.run(
            remediate_cognitive_role(file_path="", rule="r.empty")
        )

    assert empty_result.ok is False
    assert empty_result.data == {
        "rule": "r.empty",
        "error": "Missing required parameter: file_path",
    }

    # Normal path
    with authorize_execution("remediate.cognitive_role"):
        ok_result = asyncio.run(
            remediate_cognitive_role(
                file_path="src/body/some_file.py",
                line_number=42,
                rule="ai.cognitive_role.no_hardcoded_string",
                prompt_text="You are a helpful assistant",
            )
        )

    assert ok_result.action_id == "remediate.cognitive_role"
    assert ok_result.ok is True
    assert ok_result.data["file_path"] == "src/body/some_file.py"
    assert ok_result.data["rule"] == "ai.cognitive_role.no_hardcoded_string"

    finding = ok_result.data["finding_to_post"]
    assert finding["artifact_type"] == "python"
    assert finding["sub_namespace"] == "prompt.artifact"
    assert finding["identity_key_value"] == "src/body/some_file.py"
    assert finding["payload"] == {
        "file_path": "src/body/some_file.py",
        "line_number": 42,
        "artifact_name": "cognitive_role_string",
        "rule": "ai.cognitive_role.no_hardcoded_string",
        "prompt_text": "You are a helpful assistant",
        "input_vars": [],
        "severity": "error",
    }

    # Default rule and optional line_number None
    with authorize_execution("remediate.cognitive_role"):
        default_result = asyncio.run(remediate_cognitive_role(file_path="a/b.py"))

    assert default_result.ok is True
    assert default_result.data["rule"] == "ai.cognitive_role.no_hardcoded_string"
    default_payload = default_result.data["finding_to_post"]["payload"]
    assert default_payload["line_number"] is None
    assert default_payload["prompt_text"] == ""
    assert default_payload["input_vars"] == []
    assert default_payload["severity"] == "error"
    assert default_payload["artifact_name"] == "cognitive_role_string"
