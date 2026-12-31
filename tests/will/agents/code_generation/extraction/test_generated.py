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


from unittest.mock import MagicMock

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
    assert tracer.record.call_args.kwargs["decision_type"] == "code_extraction"


def test_extract_code_constitutionally_refuses_when_there_is_no_code() -> None:
    result = extract_code_constitutionally("Sorry, I cannot.", "task", MagicMock())

    assert isinstance(result, RefusalResult)
