from __future__ import annotations

from will.agents.code_generation.extraction import repair_basic_syntax


# ID: dfc448da-9ad0-4ee3-a9f0-e6b98981b346
def test_repair_basic_syntax():
    valid_code = "def foo():\n    return 1\n"
    result = repair_basic_syntax(valid_code)
    assert result == valid_code

    invalid_code = "def foo():\nreturn 1"
    repaired = repair_basic_syntax(invalid_code)
    assert repaired == invalid_code


from will.agents.code_generation.extraction import fallback_extract_python


# ID: dbdde8a1-efcc-4171-b0d0-dbc51ac9b612
def test_fallback_extract_python():
    fence = "`" * 3
    lines = [
        "Here is the code you asked for:",
        fence + "python",
        "def add(a, b):",
        "    return a + b",
        fence,
    ]
    text = "\n".join(lines)

    result = fallback_extract_python(text)

    assert result is not None
    assert "def add(a, b):" in result
    assert "return a + b" in result

    assert fallback_extract_python("") is None


from unittest.mock import MagicMock, patch

from shared.models.refusal_result import RefusalResult
from will.agents.code_generation.extraction import extract_code_constitutionally


def test_extract_code_constitutionally() -> None:
    tracer = MagicMock()
    source = "def add(a, b):\n    return a + b"

    code = extract_code_constitutionally(
        f"Here:\n```python\n{source}\n```", "t", tracer
    )

    assert code.strip() == source
    tracer.record.assert_called_once()
    assert tracer.record.call_args.kwargs["context"]["method"] == "primary"


def test_extract_code_constitutionally_traces_the_fallback_as_a_guess() -> None:
    tracer = MagicMock()
    with (
        patch(
            "will.agents.code_generation.extraction.extract_python_code_from_response",
            return_value=None,
        ),
        patch(
            "will.agents.code_generation.extraction.fallback_extract_python",
            return_value="x = 1",
        ),
    ):
        code = extract_code_constitutionally("x = 1", "t", tracer)

    assert code == "x = 1"
    assumed, used = (call.kwargs for call in tracer.record.call_args_list)
    assert assumed["decision_type"] == "extraction_assumption"
    assert used["context"]["method"] == "fallback"
    assert used["confidence"] < 0.95


def test_extract_code_constitutionally_refuses_when_there_is_no_code() -> None:
    result = extract_code_constitutionally("Sorry, I cannot.", "task", MagicMock())

    assert isinstance(result, RefusalResult)
