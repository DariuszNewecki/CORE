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


from unittest.mock import MagicMock


# ID: ee91c40e-2acb-4af8-a9bf-d742a687c0fb
def test_BaseProcessor_load():
    # ID: ea3d4a94-ef64-4b54-a24f-6d16c8abe7bf
    class ConcreteProcessor(BaseProcessor):
        def _format_name(self) -> str:
            return "intent"

        def _deserialize(self, f):
            return {"id": "test", "name": "demo"}

        def _validate_data(self, data):
            return True

    processor = ConcreteProcessor()

    mock_file = MagicMock()
    mock_file.__enter__.return_value = mock_file
    mock_file.__exit__.return_value = False

    mock_path = MagicMock(spec=Path)
    mock_path.exists.return_value = True
    mock_path.open.return_value = mock_file

    result = processor.load(mock_path)

    assert result == {"id": "test", "name": "demo"}
    mock_path.exists.assert_called_once()
    mock_path.open.assert_called_once_with("r", encoding="utf-8")


from typing import Any


# ID: 514ca386-7792-4f67-bc26-f3c0e1d7fd30
def test_BaseProcessor(tmp_path):
    # ID: 6b2f9bbc-a8e8-4f98-9078-8377788c598f
    class DummyProcessor(BaseProcessor):
        def _deserialize(self, file_handle: Any) -> dict[str, Any] | None:
            return {"key": "value"}

        def _validate_data(self, data: Any) -> bool:
            return isinstance(data, dict)

        def _format_name(self) -> str:
            return "DUMMY"

    processor = DummyProcessor()

    # Happy path: existing file with valid dict content
    file_path = tmp_path / "sample.intent"
    file_path.write_text('{"key": "value"}', encoding="utf-8")

    result = processor.load(file_path)
    assert result == {"key": "value"}

    # Non-existent file returns None
    missing_path = tmp_path / "missing.intent"
    assert processor.load(missing_path) is None

    # Strict load returns content for existing file
    assert processor.load_strict(file_path) == {"key": "value"}
