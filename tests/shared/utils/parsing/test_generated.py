from __future__ import annotations

from unittest.mock import patch

from shared.utils.parsing import extract_python_code_from_response


# ID: dbe3ad57-0592-4e20-8331-8a504d1c4e0d
def test_extract_python_code_from_response():
    response = (
        "Here is the code you asked for:\n"
        "```python\n"
        "def test_example():\n"
        "    import pytest\n"
        "    assert True\n"
        "```\n"
        "Thanks!"
    )

    with (
        patch("shared.utils.parsing._is_valid_python_block", return_value=True),
        patch(
            "shared.utils.parsing._normalize_python_snippet", side_effect=lambda s: s
        ) as mock_normalize,
    ):
        result = extract_python_code_from_response(response)

    assert result is not None
    assert "def test_example():" in result
    assert result.startswith("def test_example():")
    mock_normalize.assert_called_once()
