from __future__ import annotations

from shared.processors.yaml_processor import YAMLProcessor


# ID: fc6be5d6-98ab-43cf-9489-c9864ae5a824
def test_YAMLProcessor_dump_yaml():
    processor = YAMLProcessor.__new__(YAMLProcessor)
    data = {"name": "test", "values": [1, 2, 3]}
    result = YAMLProcessor.dump_yaml(processor, data)
    assert (
        result == '{\n  "name": "test",\n  "values": [\n    1,\n    2,\n    3\n  ]\n}'
    )


import io
import json


# ID: ae27d413-e160-4520-bf8e-e735cb9fdab3
def test_YAMLProcessor():
    """Test YAMLProcessor happy path for deserialize, validate, format name, and dump."""
    # Create a partial mock to bypass the abstract BaseProcessor constructor contract
    processor = YAMLProcessor.__new__(YAMLProcessor)

    # _format_name returns "YAML"
    assert processor._format_name() == "YAML"

    # _deserialize parses YAML content from a file handle
    yaml_content = "name: test\ncount: 42\n"
    file_handle = io.StringIO(yaml_content)
    result = processor._deserialize(file_handle)
    assert result == {"name": "test", "count": 42}

    # _validate_data accepts YAML-serializable data
    assert processor._validate_data({"name": "test", "count": 42}) is True

    # _validate_data rejects non-serializable data
    assert processor._validate_data(object()) is False

    # dump_yaml returns a JSON string with the expected formatting
    data = {"name": "test", "count": 42}
    dumped = processor.dump_yaml(data)
    assert json.loads(dumped) == data
    assert dumped == json.dumps(data, indent=2, ensure_ascii=False)
