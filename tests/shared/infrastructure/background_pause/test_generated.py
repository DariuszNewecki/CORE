from __future__ import annotations

from shared.infrastructure.background_pause import pid_file_text


# ID: c787bba9-34b8-45ac-9f6b-4653edd4ab1f
def test_pid_file_text():
    assert pid_file_text(1234, "my-identity") == "1234\nmy-identity\n"


from pathlib import Path
from unittest.mock import patch

from shared.infrastructure.background_pause import paused_notice


# ID: dfbde88d-509f-4bfb-b3cd-9b9c50c19580
def test_paused_notice():
    with patch(
        "shared.infrastructure.background_pause._notice",
        return_value="Background work is paused.",
    ) as mock_notice:
        result = paused_notice(Path("/tmp/repo"))

    assert result == "Background work is paused."
    mock_notice.assert_called_once_with(Path("/tmp/repo"))
