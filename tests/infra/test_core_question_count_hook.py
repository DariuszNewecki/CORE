"""The Stop hook that counts questions to the governor (#1307)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "infra" / "claude-hooks" / "core-question-count.sh"


def _run(tmp_path: Path, event: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sh", str(HOOK)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        env={**os.environ, "HOME": str(tmp_path)},
    )


def _stop(tmp_path: Path, reply: str, *, active: bool = False) -> Path:
    # The transcript holds an older reply ending in "?": the hook must judge
    # last_assistant_message, which Claude Code sends before the transcript
    # catches up, not the transcript.
    transcript = tmp_path / "t.jsonl"
    stale = {
        "type": "assistant",
        "message": {"content": [{"type": "text", "text": "Older reply?"}]},
    }
    transcript.write_text(json.dumps(stale) + "\n")
    event = {
        "transcript_path": str(transcript),
        "stop_hook_active": active,
        "last_assistant_message": reply,
    }
    assert _run(tmp_path, event).returncode == 0
    return tmp_path / ".cache" / "governor-questions.log"


def test_a_reply_ending_with_a_question_adds_one_utc_line(tmp_path: Path) -> None:
    log = _stop(tmp_path, "Done.\nShall I move #1285 to 3.1?  \n")
    (line,) = log.read_text().splitlines()
    assert line.endswith("Z") and line[:4].isdigit() and "T" in line


def test_a_reply_without_a_question_adds_nothing(tmp_path: Path) -> None:
    assert not _stop(tmp_path, "Merged. Is it done? Yes, it is.").exists()


def test_a_forced_rewrite_is_not_counted_twice(tmp_path: Path) -> None:
    assert not _stop(tmp_path, "Approve it?", active=True).exists()


def test_an_event_without_the_final_reply_fails_loudly(tmp_path: Path) -> None:
    done = _run(tmp_path, {"transcript_path": str(tmp_path / "none.jsonl")})
    assert done.returncode == 1
    assert "last_assistant_message" in done.stderr
    assert not (tmp_path / ".cache" / "governor-questions.log").exists()


def test_the_hook_is_installed_as_a_stop_hook() -> None:
    settings = json.loads((REPO / "infra/claude-hooks/settings.json").read_text())
    commands = [h["command"] for s in settings["hooks"]["Stop"] for h in s["hooks"]]
    assert any("core-question-count.sh" in c for c in commands)
