"""The Stop hook that holds a reply to the governor to 5 lines."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "infra" / "claude-hooks" / "core-chat-length.sh"


def _stop(
    tmp_path: Path, reply: str | None, *, active: bool = False
) -> subprocess.CompletedProcess[str]:
    # The transcript holds an older, long reply: the hook must judge
    # last_assistant_message, which Claude Code sends before the transcript
    # catches up, not the transcript.
    transcript = tmp_path / "t.jsonl"
    stale = {
        "type": "assistant",
        "message": {"content": [{"type": "text", "text": "x\n" * 20}]},
    }
    transcript.write_text(json.dumps(stale) + "\n")
    event: dict[str, object] = {
        "transcript_path": str(transcript),
        "stop_hook_active": active,
    }
    if reply is not None:
        event["last_assistant_message"] = reply
    return subprocess.run(
        ["sh", str(HOOK)], input=json.dumps(event), text=True, capture_output=True
    )


def test_a_short_reply_passes_whatever_the_transcript_holds(tmp_path: Path) -> None:
    done = _stop(tmp_path, "Merged #1560.\nNothing needed from you.")
    assert done.returncode == 0 and done.stdout == ""


def test_a_long_reply_is_sent_back_for_a_rewrite(tmp_path: Path) -> None:
    done = _stop(tmp_path, "\n".join(f"line {n}" for n in range(6)))
    assert done.returncode == 0
    out = json.loads(done.stdout)
    assert out["decision"] == "block" and "6 lines" in out["reason"]


def test_lines_inside_code_blocks_do_not_count(tmp_path: Path) -> None:
    reply = "Done.\n```\n" + "code\n" * 10 + "```\nNext: nothing."
    assert _stop(tmp_path, reply).stdout == ""


def test_a_forced_rewrite_is_never_blocked_again(tmp_path: Path) -> None:
    assert _stop(tmp_path, "x\n" * 9, active=True).stdout == ""


def test_an_event_without_the_final_reply_fails_loudly(tmp_path: Path) -> None:
    done = _stop(tmp_path, None)
    assert done.returncode == 1 and done.stdout == ""
    assert "last_assistant_message" in done.stderr


def test_the_hook_is_installed_as_a_stop_hook() -> None:
    settings = json.loads((REPO / "infra/claude-hooks/settings.json").read_text())
    commands = [h["command"] for s in settings["hooks"]["Stop"] for h in s["hooks"]]
    assert any("core-chat-length.sh" in c for c in commands)
