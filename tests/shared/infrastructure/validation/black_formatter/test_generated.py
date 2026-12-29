from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.infrastructure.validation.black_formatter import format_code_with_black


# ID: e4e27c9a-e81b-41b2-8632-2cf7398eb48e
def test_format_code_with_black() -> None:
    code = "x=1\n"
    expected = "x = 1\n"

    mock_file_mode = MagicMock()
    with patch("shared.infrastructure.validation.black_formatter.black") as mock_black:
        mock_black.FileMode.return_value = mock_file_mode
        mock_black.format_str.return_value = expected

        result = format_code_with_black(code)

    assert result == expected
    mock_black.FileMode.assert_called_once_with()
    mock_black.format_str.assert_called_once_with(code, mode=mock_file_mode)
