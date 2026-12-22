from __future__ import annotations

from unittest.mock import AsyncMock, patch

from shared.utils.subprocess_utils import run_vulture


# ID: b6361940-71f0-4bb8-93e7-805ad7d695fc
async def test_run_vulture():
    mock_result = object()
    with patch(
        "shared.utils.subprocess_utils.run_command_async",
        new=AsyncMock(return_value=mock_result),
    ) as mock_run:
        import sys

        result = await run_vulture(
            target="src",
            repo_root="/tmp/repo",
            confidence=90,
            ignore_decorators=["app.route"],
            ignore_names=["main"],
        )

        expected_cmd = [
            sys.executable,
            "-m",
            "vulture",
            "src",
            "--min-confidence",
            "90",
            "--ignore-decorators",
            "app.route",
            "--ignore-names",
            "main",
        ]
        mock_run.assert_awaited_once_with(expected_cmd, cwd="/tmp/repo")
        assert result is mock_result


from pathlib import Path
from unittest.mock import MagicMock

import pytest

from shared.utils.subprocess_utils import run_compose_command


@pytest.mark.asyncio
# ID: cde282eb-7d82-4d76-a7e6-ab7d8b75fa17
async def test_run_compose_command():
    mock_process = MagicMock()
    mock_process.communicate = AsyncMock(return_value=(b"  hello \n", b" warn \n"))
    mock_process.returncode = 0

    mock_create = AsyncMock(return_value=mock_process)

    with patch(
        "shared.utils.subprocess_utils.asyncio.create_subprocess_exec",
        mock_create,
    ):
        result = await run_compose_command(
            ["docker", "compose", "ps"], cwd=Path("/tmp"), env={"A": "1"}
        )

    mock_create.assert_awaited_once()
    mock_process.communicate.assert_awaited_once()

    assert result.stdout == "hello"
    assert result.stderr == "warn"
    assert result.returncode == 0


from shared.utils.subprocess_utils import compose_down_command


# ID: 5c60c35e-667d-4069-9d4d-456e93817fb8
def test_compose_down_command():
    """Happy path: builds a full `docker compose down` command list."""
    project_name = "my_project"
    compose_file = Path("/tmp/docker-compose.yml")

    result = compose_down_command(project_name, compose_file)

    assert result == [
        "docker",
        "compose",
        "-p",
        project_name,
        "-f",
        str(compose_file),
        "down",
        "--volumes",
        "--remove-orphans",
    ]
    assert isinstance(result, list)
    assert all(isinstance(part, str) for part in result)


from shared.utils.subprocess_utils import compose_up_command


# ID: 650ec671-13a7-4447-927f-f2396ca75cbe
def test_compose_up_command():
    result = compose_up_command("my-project", Path("/tmp/docker-compose.yml"))

    assert result == [
        "docker",
        "compose",
        "-p",
        "my-project",
        "-f",
        "/tmp/docker-compose.yml",
        "up",
        "-d",
        "--wait",
    ]


import pytest

from shared.utils.subprocess_utils import run_child_process


@pytest.mark.asyncio
# ID: 61f8d2f9-ebea-4586-a4f4-9b5c50cc926e
async def test_run_child_process():
    mock_process = AsyncMock()
    mock_process.wait = AsyncMock(return_value=0)

    with patch(
        "shared.utils.subprocess_utils.asyncio.create_subprocess_exec",
        new=AsyncMock(return_value=mock_process),
    ) as mock_exec:
        exit_code = await run_child_process(
            ["python", "scenario.py"],
            cwd="/tmp/demo",
            env={"PATH": "/usr/bin", "DEMO_DB_URL": "sqlite:///:memory:"},
        )

    assert exit_code == 0
    mock_exec.assert_awaited_once_with(
        "python",
        "scenario.py",
        cwd="/tmp/demo",
        env={"PATH": "/usr/bin", "DEMO_DB_URL": "sqlite:///:memory:"},
    )
    mock_process.wait.assert_awaited_once()


from shared.utils.subprocess_utils import list_all_processes


# ID: 637a1b7d-6736-4b92-bf04-80a82d306522
def test_list_all_processes():
    fake_result = MagicMock()
    fake_result.stdout = "  PID  PPID COMMAND\n  123   1  python\n"

    with patch(
        "shared.utils.subprocess_utils.subprocess.run", return_value=fake_result
    ) as mock_run:
        output = list_all_processes("pid,ppid,cmd")

    mock_run.assert_called_once_with(
        ["ps", "-eo", "pid,ppid,cmd"],
        capture_output=True,
        text=True,
    )
    assert output == fake_result.stdout


# ID: afd8bd71-6534-44e4-ba7b-5b214a5700e4
def test_run_systemctl():
    from shared.utils.subprocess_utils import run_systemctl

    with (
        patch(
            "shared.utils.subprocess_utils.systemctl_service_user", return_value=None
        ),
        patch("shared.utils.subprocess_utils.subprocess.run") as mock_run,
    ):
        mock_run.return_value = MagicMock(stdout=" active\n", stderr="", returncode=0)

        result = run_systemctl("is-active", "core.service")

        mock_run.assert_called_once_with(
            ["systemctl", "--user", "is-active", "core.service"],
            capture_output=True,
            text=True,
        )
        assert result.stdout == "active"
        assert result.stderr == ""
        assert result.returncode == 0


from shared.utils.subprocess_utils import systemctl_service_user


# ID: 13b41d39-b985-498a-9b9c-ae0f5b2c9892
def test_systemctl_service_user():
    with patch.dict("os.environ", {"CORE_SERVICE_USER": "coresvc"}, clear=False):
        with patch("os.geteuid", return_value=1000):
            with patch("pwd.getpwuid") as mock_getpwuid:
                mock_getpwuid.return_value.pw_name = "core"
                result = systemctl_service_user()
                assert result == "coresvc"


from shared.utils.subprocess_utils import run_direct_command


# ID: 54e1252d-f1b9-4fa2-b14e-e3c04a3c4850
def test_run_direct_command():
    fake_result = MagicMock()
    fake_result.returncode = 0
    fake_result.stdout = "ok\n"
    fake_result.stderr = ""

    with (
        patch(
            "shared.utils.subprocess_utils.shutil.which", return_value="/usr/bin/ruff"
        ) as mock_which,
        patch(
            "shared.utils.subprocess_utils.subprocess.run", return_value=fake_result
        ) as mock_run,
    ):
        result = run_direct_command(
            description="Running ruff",
            executable="ruff",
            args=["check", "."],
            cwd="/tmp/project",
            allowed_returncodes=(0, 1),
        )

    mock_which.assert_called_once_with("ruff")
    mock_run.assert_called_once_with(
        ["/usr/bin/ruff", "check", "."],
        check=False,
        text=True,
        capture_output=True,
        cwd="/tmp/project",
    )
    assert result.returncode == 0
    assert result.stdout == "ok\n"
    assert result.stderr == ""


from shared.utils.subprocess_utils import run_poetry_command


# ID: d5237e95-5fe6-4742-afb7-25f313eac06d
def test_run_poetry_command():
    fake_result = MagicMock()
    fake_result.stdout = "ok output\n"
    fake_result.stderr = ""
    fake_result.returncode = 0

    with (
        patch(
            "shared.utils.subprocess_utils.shutil.which", return_value="/usr/bin/poetry"
        ),
        patch(
            "shared.utils.subprocess_utils.subprocess.run", return_value=fake_result
        ) as mock_run,
    ):
        result = run_poetry_command(
            description="Running a test command",
            command=["ruff", "check", "."],
        )

    mock_run.assert_called_once_with(
        ["/usr/bin/poetry", "run", "ruff", "check", "."],
        check=False,
        text=True,
        capture_output=True,
        cwd=None,
    )
    assert result.stdout == "ok output\n"
    assert result.stderr == ""
    assert result.returncode == 0


from shared.utils.subprocess_utils import run_command


# ID: 33485daa-1d5f-4867-88bd-c8803483a99b
def test_run_command():
    mock_process = MagicMock()
    mock_process.communicate.return_value = ("  hello world  \n", "  some error  \n")
    mock_process.returncode = 0
    mock_process.__enter__.return_value = mock_process

    with patch(
        "shared.utils.subprocess_utils.subprocess.Popen", return_value=mock_process
    ) as mock_popen:
        result = run_command(
            ["echo", "hello"], cwd="/tmp", env={"PATH": "/usr/bin"}, timeout=5.0
        )

    mock_popen.assert_called_once_with(
        ["echo", "hello"],
        stdout=__import__("subprocess").PIPE,
        stderr=__import__("subprocess").PIPE,
        text=True,
        errors="replace",
        cwd="/tmp",
        env={"PATH": "/usr/bin"},
        start_new_session=True,
    )
    mock_process.communicate.assert_called_once_with(timeout=5.0)
    assert result.stdout == "hello world"
    assert result.stderr == "some error"
    assert result.returncode == 0


import asyncio

from shared.utils.subprocess_utils import run_command_async


# ID: 436d828e-33a2-44ae-b945-3daf1bc6094d
def test_run_command_async():
    async def _run():
        fake_process = MagicMock()
        fake_process.communicate = AsyncMock(return_value=(b"hello\n", b"warn\n"))
        fake_process.returncode = 0

        create_exec = AsyncMock(return_value=fake_process)

        with patch("asyncio.create_subprocess_exec", new=create_exec) as patched_exec:
            result = await run_command_async(["echo", "hi"], cwd=None)

        patched_exec.assert_awaited_once()
        call_args, call_kwargs = create_exec.await_args
        assert call_args == ("echo", "hi")
        assert call_kwargs["stdout"] == asyncio.subprocess.PIPE
        assert call_kwargs["stderr"] == asyncio.subprocess.PIPE
        assert call_kwargs["start_new_session"] is True

        assert result.stdout == "hello"
        assert result.stderr == "warn"
        assert result.returncode == 0

    asyncio.run(_run())


from shared.utils.subprocess_utils import SubprocessResult


# ID: 3acafd3a-11bd-483f-8f33-aad7a57bc42a
def test_SubprocessResult():
    result = SubprocessResult(stdout="hello", stderr="", returncode=0)

    assert result.stdout == "hello"
    assert result.stderr == ""
    assert result.returncode == 0


from shared.utils.subprocess_utils import SubprocessTimeoutError


# ID: cbd086d6-234e-46db-a22d-365127b178aa
def test_SubprocessTimeoutError():
    error = SubprocessTimeoutError("command timed out")

    assert isinstance(error, SubprocessTimeoutError)
    assert isinstance(error, TimeoutError)
    assert "command timed out" in str(error)


from shared.utils.subprocess_utils import SubprocessCommandError


# ID: 8b790ced-989b-4a6f-b17a-ede84fd3baf2
def test_SubprocessCommandError():
    err = SubprocessCommandError("command failed: ls exited with 1")
    assert isinstance(err, SubprocessCommandError)
    assert isinstance(err, Exception)
    assert str(err) == "command failed: ls exited with 1"
