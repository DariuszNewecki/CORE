from __future__ import annotations

import uuid

from shared.utils.common_knowledge import get_deterministic_id


# ID: 863392e9-ac17-49c3-aaa9-fb800681c9a6
def test_get_deterministic_id():
    text = "constitutional-test-text"

    result = get_deterministic_id(text)

    assert isinstance(result, str)
    assert result == str(uuid.uuid5(uuid.NAMESPACE_URL, text))
    # Deterministic: same input yields the same ID
    assert get_deterministic_id(text) == result


from shared.utils.common_knowledge import safe_truncate


# ID: 72444530-d9b7-4881-8e73-f76bbe0fedc0
def test_safe_truncate():
    # Text shorter than limit is returned unchanged
    assert safe_truncate("hello world", 50) == "hello world"

    # Text exactly at limit is returned unchanged
    assert safe_truncate("hello", 5) == "hello"

    # Text longer than limit is truncated at a word boundary with ellipsis
    # "hello world foo "[..12] == "hello world " -> rsplit(" ", 1)[0] == "hello world"
    result = safe_truncate("hello world foo bar", 12)
    assert result == "hello world…"

    # Truncated result preserves whole words
    result = safe_truncate("one two three four", 10)
    assert result == "one two…"
    assert len(result) <= 10


from shared.utils.common_knowledge import ensure_trailing_newline


# ID: 62d3470b-a583-4251-8c4f-d561566de740
def test_ensure_trailing_newline():
    assert ensure_trailing_newline("hello") == "hello\n"
    assert ensure_trailing_newline("hello\n") == "hello\n"
    assert ensure_trailing_newline("hello\n\n\n") == "hello\n"
    assert ensure_trailing_newline("") == "\n"


from shared.utils.common_knowledge import collapse_blank_lines


# ID: bab3d274-3d1f-4ecf-a7d8-19b4dd5b5ced
def test_collapse_blank_lines():
    text = "First paragraph\n\n\n\nSecond paragraph\n  \n\nThird line"
    result = collapse_blank_lines(text)
    assert result == "First paragraph\n\nSecond paragraph\n\nThird line"


from shared.utils.common_knowledge import normalize_whitespace


# ID: 4966b6aa-94a3-4f03-b77e-acf2f504316c
def test_normalize_whitespace():
    assert normalize_whitespace("hello   world") == "hello world"
    assert normalize_whitespace("a\t\n  b") == "a b"
    assert normalize_whitespace("  leading and trailing  ") == "leading and trailing"
    assert normalize_whitespace("single") == "single"
    assert normalize_whitespace("") == ""
