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


from datetime import UTC, datetime

from shared.logger import HumanFormatter


# ID: 60ccff2b-e22f-43ae-b833-aa67b387d20a
def test_HumanFormatter():
    formatter = HumanFormatter()

    record = logging.LogRecord(
        name="my.logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello world",
        args=(),
        exc_info=None,
    )
    record.created = datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC).timestamp()
    record.msecs = 123.0

    output = formatter.format(record)
    assert output == "2024-01-02T03:04:05.123Z INFO my.logger: hello world"

    # Explicit datefmt uses strftime path.
    assert formatter.formatTime(record, "%Y/%m/%d") == "2024/01/02"


from shared.logger import SdDaemonPrefixFormatter


# ID: 089e09cb-f61b-4dbe-9388-50893bccfd92
def test_SdDaemonPrefixFormatter():
    inner = MagicMock(spec=logging.Formatter)
    inner.format.return_value = "first line\nsecond line"

    formatter = SdDaemonPrefixFormatter(inner)

    record = logging.LogRecord(
        name="shared.logger",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="boom",
        args=(),
        exc_info=None,
    )

    result = formatter.format(record)

    assert result == "<3>first line\n<3>second line"
    inner.format.assert_called_once_with(record)


# ID: b7af64bb-691b-4056-8339-a1e873133059
def test_SdDaemonPrefixFormatter_format():
    inner = MagicMock(spec=logging.Formatter)
    inner.format.return_value = "first line\nsecond line"

    formatter = SdDaemonPrefixFormatter(inner)

    record = logging.LogRecord(
        name="test.logger",
        level=logging.ERROR,
        pathname=__file__,
        lineno=42,
        msg="something went wrong",
        args=(),
        exc_info=None,
    )

    result = formatter.format(record)

    assert result == "<3>first line\n<3>second line"
    inner.format.assert_called_once_with(record)


from unittest.mock import patch

from shared.logger import getLogger


# ID: 54b9dbf2-7d0c-41c0-a64f-385b92b12e15
def test_getLogger():
    sentinel = logging.getLogger("test_sentinel")

    with patch("shared.logger.logging.getLogger") as mock_get_logger:
        mock_get_logger.return_value = sentinel

        result = getLogger("my_logger")

        assert result is sentinel
        mock_get_logger.assert_called_once_with("my_logger")


from shared.logger import apply_log_level


# ID: bc841bca-4c07-48c3-9555-0eb8e2db0ab0
def test_apply_log_level():
    with patch("shared.logger._configure_root_logger") as mock_configure:
        apply_log_level("DEBUG")

    mock_configure.assert_called_once_with(level="DEBUG")


import asyncio

from shared.logger import reconfigure_log_level


# ID: 3090172b-7c3e-4590-a2d3-1394c3df2690
def test_reconfigure_log_level():
    with (
        patch("shared.atomic_action.verify_authorization"),
        patch("shared.logger.apply_log_level") as mock_apply,
    ):
        result = asyncio.run(reconfigure_log_level("debug"))

        mock_apply.assert_called_once_with("debug")
        assert result.ok is True
        assert result.action_id == "logging.reconfigure"
        assert result.data["new_level"] == "DEBUG"


# ID: aefb860a-2e52-4ba3-84bc-fe3a4c442279
def test_HumanFormatter_formatTime():
    from shared.logger import HumanFormatter

    formatter = HumanFormatter()

    timestamp = 1700000000.123
    record = MagicMock(spec=logging.LogRecord)
    record.created = timestamp
    record.msecs = 123.0

    result = formatter.formatTime(record)
    expected_stamp = datetime.fromtimestamp(timestamp, tz=UTC)
    expected = f"{expected_stamp.strftime(formatter.default_time_format)}.123Z"
    assert result == expected

    custom = formatter.formatTime(record, datefmt="%Y-%m-%d")
    assert custom == expected_stamp.strftime("%Y-%m-%d")
