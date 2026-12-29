# tests/will/remediation/context/test_generated.py
"""The repair prompt shows what exists (#1690).

The old tests here used stand-ins that had every attribute asked of them, so they
stayed green while the code called two that CoreContext never had. These use the
real CoreContext, FileService and ServiceRegistry, on a copy of CORE's own source.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from body.infrastructure.bootstrap import build_context_service
from body.infrastructure.storage.file_handler import FileHandler
from body.services.file_service import FileService
from body.services.service_registry import ServiceRegistry
from cli.commands import daemon
from shared.context import CoreContext
from shared.infrastructure.bootstrap_registry import BootstrapRegistry
from shared.infrastructure.context.providers.available_code import (
    describe_available_code,
)
from shared.infrastructure.git_service import GitService
from will.remediation import RemediationCeremony, context
from will.remediation.blackboard import NullRemediationBlackboard
from will.remediation.llm import PROMPT_NAME, build_prompt_context


_ROOT = Path(__file__).resolve().parents[4]
_OWN_SESSION = "src/will/governance/audit_remediation_runner.py"
_DIRECT_WRITE = "src/will/self_healing/remediation_evidence_writer.py"

_IMPORT = "from shared.logger import getLogger\n"
_LOG = '        logger.info("Evidence written to: %s", evidence_path)\n'


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """CORE's source and law, with the two violations of #1684's files 3 and 4."""
    root = tmp_path_factory.mktemp("core")
    skip = shutil.ignore_patterns("__pycache__")
    for part in (".intent", "src/body", "src/mind", "src/shared", "src/will"):
        shutil.copytree(_ROOT / part, root / part, ignore=skip)

    planted = root / _OWN_SESSION
    text = planted.read_text(encoding="utf-8")
    assert _IMPORT in text
    planted.write_text(
        text.replace(
            _IMPORT,
            "from shared.infrastructure.database.session_manager import get_session\n"
            + _IMPORT,
        )
        + "\n\nasync def _own_session() -> None:\n"
        "    async with get_session() as fresh_session:\n"
        "        await fresh_session.commit()\n",
        encoding="utf-8",
    )
    planted = root / _DIRECT_WRITE
    text = planted.read_text(encoding="utf-8")
    assert _LOG in text
    planted.write_text(
        text.replace(
            _LOG,
            '        with (remediation_dir / "index.txt").open("a") as index:\n'
            "            index.write(evidence_path.name)\n" + _LOG,
        ),
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    return root


def _core_context(root: Path) -> CoreContext:
    return CoreContext(
        registry=ServiceRegistry(repo_path=root),
        git_service=GitService(root),
        knowledge_service=None,  # type: ignore[arg-type]
        file_handler=FileHandler(str(root)),
        file_service=FileService(root),
        context_service_factory=build_context_service,
    )


def _finding(path: str, rule: str, message: str, line: int | None = None) -> dict:
    return {
        "id": rule,
        "payload": {
            "rule": rule,
            "file_path": path,
            "line_number": line,
            "message": message,
        },
    }


async def _prompt(
    root: Path, path: str, findings: list[dict], ctx: CoreContext | None = None
) -> dict[str, str]:
    """What the ceremony would send to the AI, through its own planning step."""
    ceremony = RemediationCeremony(
        ctx or _core_context(root), "file-audit", NullRemediationBlackboard()
    )
    plan = await ceremony._plan_file(path, findings)
    assert plan is not None
    return build_prompt_context(plan, "file-audit")


async def test_own_session_is_shown_the_service_registrys(repo: Path) -> None:
    source = (repo / _OWN_SESSION).read_text(encoding="utf-8").splitlines()
    line = next(i for i, text in enumerate(source, 1) if "import get_session" in text)
    rule = "architecture.boundary.database_session_access"
    prompt = await _prompt(
        repo,
        _OWN_SESSION,
        [
            _finding(
                _OWN_SESSION,
                rule,
                f"{repo}/{_OWN_SESSION}:{line} - Forbidden import: 'get_session'",
            )
        ],
    )

    shown = prompt["context_package"]
    assert "service_registry.session()" in shown
    assert "import service_registry" in shown
    # The context's registry has a type now, and that type offers it.
    assert "registry: ServiceRegistry" in shown
    assert callable(ServiceRegistry.session)
    statement = json.loads(prompt["violations"])[0]["rule_statement"]
    assert "session" in statement


async def test_direct_write_is_shown_the_file_services_write(repo: Path) -> None:
    source = (repo / _DIRECT_WRITE).read_text(encoding="utf-8").splitlines()
    line = next(i for i, text in enumerate(source, 1) if '.open("a")' in text)
    prompt = await _prompt(
        repo,
        _DIRECT_WRITE,
        [
            _finding(
                _DIRECT_WRITE,
                "governance.mutation_surface.filehandler_required",
                f"Direct write detected: 'open' (line {line}). Use FileHandler.",
                line,
            )
        ],
    )

    shown = prompt["context_package"]
    assert "# body.services.file_service.FileService" in shown
    assert "def write(self, rel_path: str, content: str | bytes)" in shown
    assert "file_service.write(" in shown  # the approved example
    assert callable(FileService.write)


async def test_the_daemons_context_gives_the_repair_its_interfaces(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The repair runs in the daemon, which builds its own CoreContext (#1698)."""
    monkeypatch.setattr(BootstrapRegistry, "_repo_path", repo)
    ctx = daemon._build_core_context(ServiceRegistry(repo_path=repo))

    prompt = await _prompt(repo, _DIRECT_WRITE, [], ctx)

    source = (repo / _DIRECT_WRITE).read_text(encoding="utf-8")
    interfaces = describe_available_code(repo / "src", source)
    assert "# body.services.file_service.FileService" in interfaces
    assert interfaces in prompt["context_package"]


async def test_a_context_scoped_to_a_sandbox_reads_the_sandbox(
    repo: Path, tmp_path: Path
) -> None:
    (tmp_path / "src" / "shared").mkdir(parents=True)
    (tmp_path / "src/shared/only_here.py").write_text("class OnlyHere: ...\n")
    main = _core_context(repo)
    assert main.context_service.project_root == repo

    scoped = dataclasses.replace(main, git_service=SimpleNamespace(repo_path=tmp_path))

    importing = "from shared.only_here import OnlyHere\n"
    assert "class OnlyHere" in scoped.context_service.available_code(importing)
    assert main.context_service.available_code(importing) == ""


def test_the_prompt_forbids_looking_names_up() -> None:
    system = _ROOT / "src/shared/_prompts" / PROMPT_NAME / "system.txt"
    text = system.read_text(encoding="utf-8")
    assert "Never look a name up with `getattr` or `hasattr`" in text


async def test_an_audit_that_fails_is_a_warning_and_said_in_the_prompt(
    tmp_path: Path, monkeypatch, caplog
) -> None:
    async def _broken(*_: object) -> dict[str, list[str]]:
        raise RuntimeError("no law here")

    monkeypatch.setattr(context, "_clean_files", _broken)
    host = SimpleNamespace(_examples=context.ContextMixin._examples)
    with caplog.at_level(logging.WARNING):
        found = await host._examples(
            host, tmp_path, "src/will/x.py", "", [_finding("src/will/x.py", "r", "m")]
        )

    assert "no law here" in found["r"]
    assert "no law here" in caplog.text


async def test_a_rule_this_audit_cannot_judge_gives_no_example(
    tmp_path: Path, monkeypatch, caplog
) -> None:
    async def _nothing_known(*_: object) -> dict[str, list[str]]:
        return {}

    monkeypatch.setattr(context, "_clean_files", _nothing_known)
    host = SimpleNamespace(_examples=context.ContextMixin._examples)
    with caplog.at_level(logging.WARNING):
        found = await host._examples(
            host, tmp_path, "src/will/x.py", "", [_finding("src/will/x.py", "r", "m")]
        )

    assert found["r"].startswith("(no example:")
    assert "cannot be judged from the source alone" in caplog.text
