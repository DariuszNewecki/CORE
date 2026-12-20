from __future__ import annotations

from unittest.mock import patch

from shared.workers.launch import resolve_launch


# ID: e47af6ab-f13a-475c-b662-551814ace374
def test_resolve_launch():
    with patch(
        "shared.workers.launch.get_enum_members",
        return_value={"daemon", "in_process"},
    ):
        declaration = {
            "implementation": {"launch": "in_process"},
            "metadata": {"id": "my-worker"},
        }
        assert resolve_launch(declaration) == "in_process"
