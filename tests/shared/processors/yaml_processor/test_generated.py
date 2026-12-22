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


# ID: 53bd313d-e633-4292-9ad8-d197acd250d7
def test_YAMLProcessor():
    processor = YAMLProcessor()

    assert processor._format_name() == "YAML"

    deserialized = processor._deserialize(io.StringIO("key: value\nnumber: 1\n"))
    assert deserialized == {"key": "value", "number": 1}

    dumped = processor.dump_yaml({"key": "value", "name": "café"})
    assert json.loads(dumped) == {"key": "value", "name": "café"}
    assert "\n" in dumped
