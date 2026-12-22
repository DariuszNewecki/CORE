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


from shared.utils.parsing import parse_write_blocks


# ID: 10e6696c-1e51-4a73-b925-13137ba8398b
def test_parse_write_blocks():
    text = (
        "some preamble\n"
        "[[write:src/app.py]]\n"
        "print('hello')\n"
        "[[/write]]\n"
        "more text\n"
        "[[write:README.md]]\n"
        "# Title\n"
        "Body text\n"
        "[[/write]]\n"
    )

    result = parse_write_blocks(text)

    assert result == {
        "src/app.py": "print('hello')",
        "README.md": "# Title\nBody text",
    }


from shared.utils.parsing import extract_json_from_response


# ID: 1ce88e42-610e-418e-9b87-276cd7b2e14a
def test_extract_json_from_response():
    # Happy path: raw JSON object embedded in text (no markdown block)
    with patch("shared.utils.parsing._extract_from_markdown", return_value=None):
        with patch(
            "shared.utils.parsing._extract_raw_json",
            return_value={"key": "value"},
        ):
            result = extract_json_from_response('Here is the JSON: {"key": "value"}')

    assert result == {"key": "value"}
