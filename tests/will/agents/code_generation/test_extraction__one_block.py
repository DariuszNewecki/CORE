# tests/will/agents/code_generation/test_extraction__one_block.py
"""Only what is in the one code block becomes the file (#1739)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from shared.models.refusal_result import RefusalResult
from will.agents.code_generation.extraction import extract_code_constitutionally


_CODE = "import os\n\n\ndef test_x():\n    assert os.sep"


def _take(answer: str) -> str | RefusalResult:
    return extract_code_constitutionally(answer, "step", MagicMock())


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("", ""),
        ("", "\n</invoke>\n"),  # run ddf0d6d7 ended with this line
        ("Here is the file: it imports os.\n", "\nNote: import sys if needed.\n"),
        ("", "\n```"),
    ],
)
def test_text_around_the_block_never_reaches_the_file(before: str, after: str) -> None:
    assert _take(f"{before}```python\n{_CODE}\n```{after}") == _CODE


def test_a_file_that_holds_fences_itself_is_taken_whole() -> None:
    code = _CODE + '\n\n\nTEXT = """\n```\nx\n```\n</invoke>\n"""\nLAST = 1'
    assert _take(f"```python\n{code}\n```\nDone.") == code


def test_an_answer_that_is_python_as_a_whole_is_taken() -> None:
    assert _take(_CODE + "\n") == _CODE


def test_code_with_an_error_goes_on_untouched_to_the_check() -> None:
    broken = "def f(:\n    pass\n</invoke>"
    assert _take(f"```python\n{broken}\n```") == broken


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        (_CODE + "\n</invoke>", "no ```python block"),
        (f"```python\n{_CODE}", "not closed"),
        (f"```python\n{_CODE}\n```\nor\n```python\nx = 1\n```", "more than one"),
        ("```python\n```", "empty"),
        ("", "no ```python block"),
    ],
)
def test_an_answer_in_another_shape_is_refused_with_the_reason(
    answer: str, why: str
) -> None:
    result = _take(answer)
    assert isinstance(result, RefusalResult)
    assert why in result.reason
