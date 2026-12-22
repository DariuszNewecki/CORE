"""#1609 -- install-core.sh turns approvals on in one sudo step, or says they are off.

The real installer runs with the fakes of test_install_core_llm.py plus a fake
sudo that records its command and runs it as this account. PRINCIPALS_FILE is
pointed into the test's directory by rewriting the installer's copy: the real
script offers no way to redirect it, on purpose.
"""

from __future__ import annotations

import getpass
import os
import pty
import select
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

from tests.infra.test_install_core_llm import BOTH_MODELS, _run, _workspace


OFF = "Approvals stay OFF"
_SUDO = (
    "#!/bin/bash\n"
    'printf "sudo %s\\n" "$*" >> "$CALL_LOG"\n'
    '[ -n "${FAKE_SUDO_DENIED:-}" ] && exit 1\n'
    'exec "$@"\n'
)
# The check itself is tested in tests/shared/infrastructure/test_principal_binding.py;
# here CORE accepts any solo file that exists and gives a reason otherwise.
_CHECK = (
    '  "run python -c"*principal_binding*)\n'
    '    grep -q "^mode: solo" "$FAKE_PRINCIPALS" 2>/dev/null || printf "not a solo file"\n'
    "    exit 0 ;;\n"
)


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    workspace = _workspace(tmp_path)
    script = workspace / "install-core.sh"
    text = script.read_text("utf-8")
    line = 'PRINCIPALS_FILE="/etc/core/principals.yaml"'
    assert text.count(line) == 1
    script.write_text(text.replace(line, f'PRINCIPALS_FILE="{_file(tmp_path)}"'))
    sudo = tmp_path / "bin" / "sudo"
    sudo.write_text(_SUDO, "utf-8")
    sudo.chmod(0o755)
    poetry = tmp_path / "bin" / "poetry"
    fake = poetry.read_text("utf-8")
    marker = '  "run python -"*)'
    assert fake.count(marker) == 1
    poetry.write_text(fake.replace(marker, _CHECK + marker), "utf-8")
    # The fake docker drains its stdin; at a terminal that would wait forever.
    docker = tmp_path / "bin" / "docker"
    text = docker.read_text("utf-8")
    assert text.count("cat >/dev/null;") == 1
    docker.write_text(text.replace("cat >/dev/null;", "[ -t 0 ] || cat >/dev/null;"))
    return workspace


def _file(tmp_path: Path) -> Path:
    return tmp_path / "etc" / "core" / "principals.yaml"


def _at_terminal(ws: Path, answer: str, **env: str) -> tuple[int, str, list[str]]:
    """Run the installer with a terminal on stdin and type *answer* when asked."""
    log = ws.parent / "calls.log"
    master, slave = pty.openpty()
    proc = subprocess.Popen(
        ["bash", str(ws / "install-core.sh")],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        cwd=ws,
        env={
            **{k: v for k, v in os.environ.items() if k != "DATABASE_URL"},
            "PATH": f"{ws.parent / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
            "CALL_LOG": str(log),
            "FAKE_TAGS": BOTH_MODELS,
            "FAKE_PRINCIPALS": str(_file(ws.parent)),
            "REAL_PYTHON": sys.executable,
            **env,
        },
    )
    os.close(slave)
    out, typed, deadline = b"", False, time.monotonic() + 20
    while time.monotonic() < deadline:
        if select.select([master], [], [], 0.2)[0]:
            try:
                chunk = os.read(master, 4096)
            except OSError:  # the installer closed the terminal
                break
            if not chunk:
                break
            out += chunk
        elif proc.poll() is not None:
            break
        if not typed and b"[y/N]" in out:
            os.write(master, f"{answer}\n".encode())
            typed = True
    os.close(master)
    if proc.poll() is None and time.monotonic() >= deadline:
        proc.kill()
    code = proc.wait(timeout=10)
    calls = log.read_text("utf-8").splitlines() if log.exists() else []
    return code, out.decode("utf-8", "replace").replace("\r\n", "\n"), calls


def _sudo(calls: list[str]) -> list[str]:
    return [c for c in calls if c.startswith("sudo ")]


def test_yes_writes_the_file_in_one_sudo_command(ws: Path, tmp_path: Path) -> None:
    code, out, calls = _at_terminal(ws, "y")
    assert code == 0, out
    assert len(_sudo(calls)) == 1
    assert yaml.safe_load(_file(tmp_path).read_text("utf-8")) == {
        "mode": "solo",
        "principals": {getpass.getuser(): "principal.governor"},
    }
    assert _file(tmp_path).stat().st_mode & 0o777 == 0o644
    assert "approvals are on" in out
    assert out.index("owned by root") < out.index("[y/N]")  # why, before asking
    assert OFF not in out


@pytest.mark.parametrize("answer", ["n", "", "maybe"])
def test_anything_but_yes_finishes_the_install_with_approvals_off(
    ws: Path, tmp_path: Path, answer: str
) -> None:
    code, out, calls = _at_terminal(ws, answer)
    assert code == 0, out
    assert _sudo(calls) == []
    assert not _file(tmp_path).exists()
    assert OFF in out
    assert "CORE is installed and running" in out


def test_refused_sudo_finishes_the_install_with_approvals_off(
    ws: Path, tmp_path: Path
) -> None:
    code, out, _ = _at_terminal(ws, "y", FAKE_SUDO_DENIED="1")
    assert code == 0, out
    assert not _file(tmp_path).exists()
    assert OFF in out
    assert "CORE is installed and running" in out


def test_without_a_terminal_it_never_asks_or_uses_sudo(
    ws: Path, tmp_path: Path
) -> None:
    code, out, calls = _run(ws, FAKE_PRINCIPALS=str(_file(tmp_path)))
    assert code == 0, out
    assert _sudo(calls) == []
    assert OFF in out


@pytest.mark.parametrize(
    ("text", "expected"),
    [("mode: solo\n", "approvals are on"), ("principals:\n  x: y\n", OFF)],
)
def test_an_existing_file_is_never_changed(
    ws: Path, tmp_path: Path, text: str, expected: str
) -> None:
    _file(tmp_path).parent.mkdir(parents=True)
    _file(tmp_path).write_text(text, "utf-8")
    code, out, calls = _run(ws, FAKE_PRINCIPALS=str(_file(tmp_path)))
    assert code == 0, out
    assert _sudo(calls) == []
    assert _file(tmp_path).read_text("utf-8") == text
    assert expected in out


def test_the_file_cannot_be_redirected_from_the_environment() -> None:
    script = (Path(__file__).parents[2] / "install-core.sh").read_text("utf-8")
    assert 'PRINCIPALS_FILE="/etc/core/principals.yaml"' in script
    assert "PRINCIPALS_FILE:-" not in script


def test_every_start_of_the_api_opens_the_socket() -> None:
    script = (Path(__file__).parents[2] / "install-core.sh").read_text("utf-8")
    assert "uvicorn src.api" not in script
    assert script.count("python -m api.serve") == 2  # the installer and start.sh
    assert script.count("--uds") == 2
