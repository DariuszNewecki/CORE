from __future__ import annotations

from shared.ai.response_parser import extract_json


# ID: ee4d316c-b20a-43b6-bac0-36637447b002
def test_extract_json():
    # Direct JSON parse
    assert extract_json('{"key": "value"}') == {"key": "value"}

    # Fenced JSON block
    fenced = 'Here is the result:\n```json\n{"a": 1}\n```'
    assert extract_json(fenced) == {"a": 1}

    # Balanced JSON embedded in prose
    embedded = 'Sure! {"b": [1, 2, 3]} hope that helps.'
    assert extract_json(embedded) == {"b": [1, 2, 3]}


from shared.ai.response_parser import extract_json_safe


# ID: 2b0527e8-2604-4eec-bae2-bdf593475c49
def test_extract_json_safe():
    result = extract_json_safe('here is json: {"key": "value", "num": 3}')
    assert result == {"key": "value", "num": 3}
