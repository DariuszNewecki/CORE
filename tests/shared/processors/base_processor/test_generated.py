from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from shared.processors.base_processor import BaseProcessor


# ID: 985c3b50-0f65-4b00-b5cc-369d7399a785
def test_BaseProcessor_load_strict():
    # ID: b6cdd1fd-c712-404d-8f60-4d1ae229017f
    class ConcreteProcessor(BaseProcessor):
        def _deserialize(self, content):
            return {}

        def _format_name(self):
            return "test"

        def _validate_data(self, data):
            return True

    processor = ConcreteProcessor()
    expected = {"key": "value"}
    with patch.object(BaseProcessor, "load", return_value=expected) as mock_load:
        result = processor.load_strict(Path("/tmp/schema.intent/"))

    mock_load.assert_called_once_with(Path("/tmp/schema.intent/"))
    assert result == expected
