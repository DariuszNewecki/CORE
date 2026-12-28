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
