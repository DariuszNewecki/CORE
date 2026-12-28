from __future__ import annotations

import json
import logging

from shared.logger import JsonFormatter


# ID: e66baccf-5201-4ac1-b522-9818ed8f440e
def test_JsonFormatter():
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname="/tmp/test.py",
        lineno=42,
        msg="hello %s",
        args=("world",),
        exc_info=None,
    )
    record.module = "test"
    record.custom_field = "custom_value"
    record.activity = "unit_test"

    result = formatter.format(record)
    data = json.loads(result)

    assert data["level"] == "INFO"
    assert data["message"] == "hello world"
    assert data["logger"] == "test.logger"
    assert data["module"] == "test"
    assert data["line"] == 42
    assert data["activity"] == "unit_test"
    assert data["custom_field"] == "custom_value"
    assert "timestamp" in data


from unittest.mock import MagicMock


# ID: ac6f6cc6-8904-49ac-b5cd-129073fef88c
def test_JsonFormatter_format():
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="my.logger",
        level=logging.INFO,
        pathname="/path/to/module.py",
        lineno=42,
        msg="hello %s",
        args=("world",),
        exc_info=None,
    )
    mock_format_exception = MagicMock(return_value="Traceback...")
    formatter.formatException = mock_format_exception

    result = formatter.format(record)

    data = json.loads(result)
    assert data["level"] == "INFO"
    assert data["message"] == "hello world"
    assert data["logger"] == "my.logger"
    assert data["module"] == "module"
    assert data["line"] == 42
    assert "timestamp" in data
    assert "run_id" not in data
    assert "exception" not in data
    mock_format_exception.assert_not_called()
