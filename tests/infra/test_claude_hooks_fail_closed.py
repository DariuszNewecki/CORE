"""The PreToolUse guard hooks refuse the call when they cannot run.

Claude Code treats a hook that cannot start, exits with anything but 0 or 2,
or times out as a non-blocking error and runs the command, unless the hook
sets "onFailure": "block" (Claude Code 2.1.295 or later).
"""

from __future__ import annotations

import json
from pathlib import Path


SETTINGS = Path(__file__).resolve().parents[2] / "infra/claude-hooks/settings.json"


def test_every_pretooluse_hook_blocks_when_it_fails() -> None:
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    hooks = [h for group in settings["hooks"]["PreToolUse"] for h in group["hooks"]]
    assert hooks
    open_hooks = [h["command"] for h in hooks if h.get("onFailure") != "block"]
    assert open_hooks == []
