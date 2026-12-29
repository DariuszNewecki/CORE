from __future__ import annotations

from shared.infrastructure.background_pause import pid_file_text


# ID: c787bba9-34b8-45ac-9f6b-4653edd4ab1f
def test_pid_file_text():
    assert pid_file_text(1234, "my-identity") == "1234\nmy-identity\n"
