from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.intent.operational_mode import current_mode


# ID: 62645831-5610-43f8-b6a0-93a04e9d3753
def test_current_mode(monkeypatch):
    monkeypatch.setenv("CORE_OPERATIONAL_MODE", "dev")
    with patch("shared.infrastructure.intent.operational_mode.logger") as mock_logger:
        result = current_mode()
    assert result == "dev"
    mock_logger.info.assert_called_once()
