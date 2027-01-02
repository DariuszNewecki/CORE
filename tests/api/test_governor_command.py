"""The close command in the inbox runs as pasted, from any account's shell."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import uvicorn

from api.governor_command import approve_command, close_command
from api.serve import main


_ID = "00000000-0000-0000-0000-000000000001"


def test_it_names_the_program_and_the_socket_in_full(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "executable", "/opt/core/current/venv/bin/python")
    monkeypatch.setenv("CORE_API_UDS", "/run/core/api/api.sock")
    assert close_command(_ID) == (
        "CORE_API_URL=unix:///run/core/api/api.sock"
        f" /opt/core/current/venv/bin/core-admin workers resolve {_ID}"
        ' --reason "closed by the governor"'
    )


def test_the_running_api_says_its_own_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _started(self: uvicorn.Server, sockets: list | None = None) -> None:
        self.started = True
        for sock in sockets or []:
            sock.close()

    monkeypatch.setattr(uvicorn.Server, "run", _started)
    monkeypatch.setenv("CORE_API_UDS", "")
    monkeypatch.chdir(tmp_path)
    main(["--uds", "a.sock", "--port", "0"], app=None)
    assert os.environ["CORE_API_UDS"] == str(tmp_path / "a.sock")
    assert f"unix://{tmp_path}/a.sock " in close_command(_ID)


def test_a_shell_with_an_empty_path_runs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stand-in program, in a folder with a space, prints what it was given."""
    folder = tmp_path / "a folder"
    folder.mkdir()
    program = folder / "core-admin"
    program.write_text('#!/bin/sh\nprintf "%s\\n" "$CORE_API_URL" "$@"\n')
    program.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(folder / "python"))
    monkeypatch.setenv("CORE_API_UDS", "/x/api.sock")
    line = close_command(_ID)
    ran = subprocess.run(
        ["/bin/sh", "-c", line], env={"PATH": ""}, capture_output=True, text=True
    )
    assert ran.stdout.splitlines() == ["unix:///x/api.sock", *shlex.split(line)[2:]]


def test_a_proposal_is_approved_with_the_other_program(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    monkeypatch.setenv("CORE_API_UDS", "/x/api.sock")
    assert approve_command(_ID) is None
    (tmp_path / "core").touch()
    assert approve_command(_ID) == (
        f"CORE_API_URL=unix:///x/api.sock {tmp_path}/core proposals approve {_ID}"
    )
