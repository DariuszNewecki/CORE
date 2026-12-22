# tests/will/autonomy/test_solo_mode_change_path.py
"""A normal install, start to finish: validate, submit, approve, commit (#1609).

One OS account, a principals file that says ``mode: solo``, and no sandbox
service. Proof run 14 found that no change could get past the first step
there; the pre-approval run would have stopped it at the third.

Real against core_test: the check run (hermetic worktree, the change's own
engine and tests in the local sandbox, the ``core.fix_runs`` row), the
submission, the pre-approval run, the approval, the executor, git, and the
principals file with its loader. Two things are not: the audited project is a
tiny one whose engine always passes (CORE's own takes minutes), and it has no
law, so FileHandler's path guard is off.
"""

from __future__ import annotations

import os
import pwd
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from body.atomic.executor import ActionExecutor
from body.infrastructure.storage.file_handler import FileHandler
from body.sandbox import evidence
from body.services.service_registry import service_registry
from shared.context import CoreContext
from shared.infrastructure.bootstrap_registry import BootstrapRegistry
from shared.infrastructure.database.session_manager import get_session
from shared.infrastructure.git_service import GitService
from shared.infrastructure.principal_binding import load_principal_binding
from will.autonomy.pending_proposal_gate import screen_pending_proposals
from will.autonomy.producer_submission import submit_producer_change
from will.autonomy.proposal_executor import ProposalExecutor
from will.autonomy.proposal_service import ProposalService
from will.governance.fix_runner import run_and_persist_fix
from will.workers.violation_executor import ViolationExecutorWorker


pytestmark = [pytest.mark.integration]

# What the sandbox's bootstrap imports from the audited project itself.
_ENGINE = {
    "mind/__init__.py": "",
    "mind/governance/__init__.py": "",
    "mind/governance/stateless_audit.py": (
        "async def run_stateless_audit(intent_repo, repo_path):\n"
        "    return {'verdict': 'PASS', 'findings': [], 'skipped_rules': []}\n"
    ),
    "mind/governance/audit_context.py": (
        "def _include_matches(path, glob):\n    return False\n"
    ),
    "mind/governance/enforcement_loader.py": (
        "class EnforcementMappingLoader:\n"
        "    def __init__(self, root):\n        pass\n\n"
        "    def load_all_mappings(self):\n        return {}\n"
    ),
    "body/__init__.py": "",
    "body/governance/__init__.py": "",
    "body/governance/intent_pattern_validators.py": "class PatternValidators:\n    pass\n",
    "shared/__init__.py": "",
    "shared/infrastructure/__init__.py": "",
    "shared/infrastructure/intent/__init__.py": "",
    "shared/infrastructure/intent/law_roots.py": (
        "def intent_root_for(tree):\n    return tree / '.intent'\n"
    ),
    "shared/infrastructure/intent/intent_repository.py": (
        "class IntentRepository:\n"
        "    def __init__(self, strict, root):\n        pass\n\n"
        "    def initialize(self):\n        pass\n"
    ),
}

_PATCH = (
    "diff --git a/src/app.py b/src/app.py\n"
    "--- a/src/app.py\n"
    "+++ b/src/app.py\n"
    "@@ -1 +1 @@\n"
    "-ANSWER = 41\n"
    "+ANSWER = 42\n"
    "diff --git a/tests/test_app.py b/tests/test_app.py\n"
    "--- a/tests/test_app.py\n"
    "+++ b/tests/test_app.py\n"
    "@@ -2,4 +2,4 @@\n"
    " \n"
    " \n"
    " def test_answer():\n"
    "-    assert app.ANSWER == 41\n"
    "+    assert app.ANSWER == 42\n"
)


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The project CORE runs on, on a host in solo mode."""
    service_registry.prime(get_session)
    monkeypatch.delenv("CORE_SANDBOX_MODE", raising=False)

    etc = tmp_path / "etc"
    etc.mkdir(mode=0o755)
    principals = etc / "principals.yaml"
    account = pwd.getpwuid(os.getuid()).pw_name
    principals.write_text(
        f"mode: solo\nprincipals:\n  {account}: principal.governor\n",
        encoding="utf-8",
    )
    principals.chmod(0o644)
    monkeypatch.setattr(
        evidence,
        "load_principal_binding",
        lambda: load_principal_binding(principals, trusted_owner_uid=os.getuid()),
    )

    repo = tmp_path / "repo"
    files = {f"src/{rel}": body for rel, body in _ENGINE.items()} | {
        "src/app.py": "ANSWER = 41\n",
        "tests/test_app.py": (
            "import app\n\n\ndef test_answer():\n    assert app.ANSWER == 41\n"
        ),
        "pyproject.toml": "[tool.pytest.ini_options]\naddopts = ''\n",
        ".gitignore": "var/\n",
        ".intent/README": "no law\n",
        ".specs/DECISIONS.md": "# Decisions\n",
    }
    for rel, body in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "owner@test.invalid")
    _git(repo, "config", "user.name", "owner")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    monkeypatch.setattr(BootstrapRegistry, "_repo_path", repo)
    monkeypatch.setattr(FileHandler, "_guard_paths", lambda *a, **k: None)
    return repo


def _context(repo: Path) -> CoreContext:
    ctx = CoreContext(
        registry=service_registry,
        git_service=GitService(repo),
        knowledge_service=MagicMock(),
        file_handler=FileHandler(str(repo)),
        file_service=MagicMock(),
    )
    ctx.action_executor = ActionExecutor(ctx)
    return ctx


async def _new_run(session: AsyncSession) -> str:
    """The pending row POST /v1/fix/run/assisted.validate_diff writes."""
    run_id = (
        await session.execute(
            text(
                "INSERT INTO core.fix_runs (kind, fix_id, write, status, requested_by)"
                " VALUES ('atomic', 'assisted.validate_diff', false, 'pending', 'test')"
                " RETURNING id"
            )
        )
    ).scalar_one()
    await session.commit()
    return run_id


async def _run_result(session: AsyncSession, run_id: str) -> dict:
    row = (
        await session.execute(
            text("SELECT status, result FROM core.fix_runs WHERE id = :rid"),
            {"rid": run_id},
        )
    ).one()
    assert row.status == "completed" and row.result["ok"], row.result
    return row.result["data"]


async def test_a_change_goes_from_validation_to_a_commit_on_a_normal_install(
    install: Path, db_session: AsyncSession
) -> None:
    ctx = _context(install)
    base = _git(install, "rev-parse", "HEAD")
    worker = ViolationExecutorWorker(core_context=ctx)
    await worker._register()

    # 1. validate_change
    run_id = await _new_run(db_session)
    try:
        await run_and_persist_fix(
            ctx,
            db_session,
            run_id=run_id,
            fix_id="assisted.validate_diff",
            target_files=[],
            write=False,
            params={"patch": _PATCH, "general": True},
        )
        data = await _run_result(db_session, run_id)
        assert all(data["validation_results"].values()), data
        assert data["tests_run"] == ["tests/test_app.py"]
        assert data["isolation"] == "local"
        assert "owner's account" in data["isolation_note"]

        # 2. submit_change
        submitted = await submit_producer_change(
            patch=_PATCH,
            validation_run_id=str(run_id),
            goal="the answer is 42",
            anchor_kind="governor_request",
            anchor_refs=["make the answer 42"],
            producer="assistant",
        )
    finally:
        await db_session.execute(
            text("DELETE FROM core.fix_runs WHERE id = :rid"), {"rid": run_id}
        )
        await db_session.commit()
    pid = submitted["proposal_id"]
    assert submitted["isolation_note"] == data["isolation_note"]

    # 3. The daemon's pre-approval run; only then is it listed and approvable.
    outcome = await screen_pending_proposals(ctx, worker._worker_uuid)
    assert outcome.passed == [pid], outcome
    async with ProposalService.open() as service:
        ready, _, _ = await service.list_pending_approval_paginated()
        shown = next(p for p in ready if p.proposal_id == pid).to_dict()
        assert data["isolation_note"] in shown["risk"]["risk_factors"]
        assert shown["constitutional_constraints"]["isolation"] == "local"
        assert shown["approval_required"] is True
        assert _git(install, "rev-parse", "HEAD") == base
        await service.approve(
            pid, approved_by="governor", approval_authority="principal.governor"
        )

    # 4. The daemon executes it.
    result = await ProposalExecutor(ctx).execute(
        pid, claimed_by=worker._worker_uuid, write=True
    )
    assert result["ok"] is True and result["lifecycle_status"] == "completed", result
    assert _git(install, "rev-parse", "HEAD~1") == base
    changed = _git(install, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert changed == ["src/app.py", "tests/test_app.py"]
    assert (install / "src/app.py").read_text() == "ANSWER = 42\n"
    assert _git(install, "status", "--porcelain") == ""
