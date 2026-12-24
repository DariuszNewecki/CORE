from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: dd78404a-2e3c-4feb-b781-946c87156936
def test_ActionLogger():
    from shared.action_logger import ActionLogger

    mock_settings = MagicMock()
    mock_settings.CORE_ACTION_LOG_PATH = "logs/action.log"
    mock_settings.REPO_PATH = MagicMock()

    mock_log_path = MagicMock()
    mock_settings.REPO_PATH.__truediv__ = MagicMock(return_value=mock_log_path)
    mock_parent = MagicMock()
    mock_log_path.parent = mock_parent

    mock_file = MagicMock()
    mock_log_path.open = MagicMock(return_value=mock_file)
    mock_file.__enter__ = MagicMock(return_value=mock_file)
    mock_file.__exit__ = MagicMock(return_value=False)

    with patch("shared.action_logger.settings", mock_settings):
        action_logger = ActionLogger()
        assert action_logger.log_path is mock_log_path

        action_logger.log_event("test.event", {"key": "value"})

    mock_parent.mkdir.assert_called_once_with(parents=True, exist_ok=True)
    mock_log_path.open.assert_called_once_with("a", encoding="utf-8")
    mock_file.write.assert_called_once()
