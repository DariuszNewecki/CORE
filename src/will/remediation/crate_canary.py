# src/will/remediation/crate_canary.py
"""
Crate/Canary ceremony helpers for RemediationCeremony.

Responsibility: pack Crate, align staged file, run Canary, generate patch.
No LLM calls. No Blackboard writes.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from body.atomic.tool_runner import ToolRunner
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger
from shared.models import AuditFinding, AuditSeverity
from shared.path_resolver import PathResolver
from shared.utils.subprocess_utils import run_command_async

from ._host import HostBase


logger = getLogger(__name__)

_CFG = load_operational_config().workers.violation_remediator


# The checks CrateProcessingService reports when the trial itself did not run.
_INFRA_PREFIX = "infra."


@dataclass(frozen=True)
# ID: 49c92e25-f432-434f-afbf-e8d8ff1481ad
class CanaryVerdict:
    """The canary's answer, with what it found (#1684).

    ``ran`` is False when the trial broke down: then ``blocking`` says why,
    and nothing was learned about the change.
    """

    passed: bool
    blocking: list[Any] = field(default_factory=list)
    ran: bool = True


# ID: 9a5ed353-7e72-46cb-a892-01a913e49844
class CrateCanaryMixin(HostBase):
    """
    Mixin providing Crate/Canary ceremony methods for RemediationCeremony.

    Requires self._ctx and self._target_rule to be set by the host class.
    """

    async def _pack_crate(self, file_path: str, fixed_source: str) -> str | None:
        """Pack the fixed file into a CODE_MODIFICATION Crate via ActionExecutor."""
        try:
            executor = self._ctx.action_executor
            if executor is None:
                raise RuntimeError("this process has no action executor")
            result = await executor.execute(
                "crate.create",
                write=True,
                intent=(
                    f"Fix {self._target_rule} violations in {file_path} "
                    f"via autonomous remediation"
                ),
                payload_files={file_path: fixed_source},
            )
            if not result.ok:
                logger.warning(
                    "RemediationCeremony: Crate creation failed - %s",
                    result.data,
                )
                return None
            return result.data["crate_id"]
        except Exception as exc:
            logger.warning("RemediationCeremony: Crate error - %s", exc)
            return None

    async def _align_staged_file(self, crate_id: str, file_path: str) -> None:
        """Best-effort formatting alignment on the staged crate file.

        Runs black and ruff isort fix on the staged file so that Canary
        does not trip on trivial style issues. Failures are logged but
        never raised — Canary will catch anything that remains.
        """
        staged = (
            PathResolver(self._ctx.git_service.repo_path).workflows_dir
            / "crates"
            / "inbox"
            / crate_id
            / file_path
        )
        if not staged.exists():
            logger.warning(
                "RemediationCeremony: staged file not found for alignment - %s",
                staged,
            )
            return

        staged_str = str(staged)

        for label, cmd in (
            # The running interpreter's own tools: the release runtime has no
            # Poetry, and its venv is not necessarily first on PATH.
            ("black", [sys.executable, "-m", "black", staged_str]),
            (
                "ruff-isort",
                [
                    sys.executable,
                    "-m",
                    "ruff",
                    "check",
                    "--select",
                    "I",
                    "--fix",
                    staged_str,
                ],
            ),
        ):
            try:
                proc = await asyncio.wait_for(
                    run_command_async(cmd), timeout=_CFG.ceremony_timeout_sec
                )
                if proc.returncode == 0:
                    logger.info(
                        "RemediationCeremony: %s aligned %s",
                        label,
                        file_path,
                    )
                else:
                    logger.warning(
                        "RemediationCeremony: %s returned %d for %s - %s",
                        label,
                        proc.returncode,
                        file_path,
                        (proc.stderr or "")[:300],
                    )
            except Exception as exc:
                logger.warning(
                    "RemediationCeremony: %s failed for %s - %s",
                    label,
                    file_path,
                    exc,
                )

    async def _run_canary(self, crate_id: str) -> CanaryVerdict:
        """Run canary validation on the crate; the verdict and its reasons."""
        try:
            from body.services.crate_processing_service import CrateProcessingService

            service = CrateProcessingService(self._ctx)
            passed, findings = await service.validate_crate_by_id(crate_id)
            if not passed:
                logger.warning(
                    "RemediationCeremony: Canary FAILED for %s (%d findings)",
                    crate_id,
                    len(findings),
                )
            return CanaryVerdict(
                passed=passed,
                blocking=[f for f in findings if f.severity == AuditSeverity.BLOCK],
                ran=not any(f.check_id.startswith(_INFRA_PREFIX) for f in findings),
            )
        except Exception as exc:
            logger.warning("RemediationCeremony: Canary error - %s", exc)
            return CanaryVerdict(
                passed=False,
                blocking=[
                    AuditFinding(
                        check_id=f"{_INFRA_PREFIX}canary_error",
                        severity=AuditSeverity.BLOCK,
                        message=str(exc),
                    )
                ],
                ran=False,
            )

    async def _generate_patch(
        self, file_path: str, crate_id: str, baseline_sha: str
    ) -> str | None:
        """Generate a unified diff from *baseline_sha* to the aligned staged bytes.

        Reads the staged crate file at ``crate.path / file_path`` — the exact
        same on-disk path ``_run_canary`` reads from (via
        ``CrateProcessingService.validate_crate_by_id``) and the exact same
        path ``apply_and_finalize_crate`` reads from when applying to
        production. ``_align_staged_file`` already rewrote that path in place
        before Canary ran, so this method never touches the raw LLM
        ``proposed_fix`` string — it reads the identical bytes Canary
        validated, guaranteeing the generated patch represents exactly what
        was validated, not a separately-reconstructed approximation (ADR-154
        D1).

        Uses a hermetic worktree pinned to *baseline_sha* (never floating
        ``HEAD``) so the patch's base commit is the same commit
        ``assisted.validate_diff`` is told to validate against — see that
        action's ``base_sha`` parameter. Generating against a drifted HEAD
        could let ``git apply`` succeed on different surrounding content than
        Canary actually validated.

        Returns None if the staged file is missing, if *file_path* does not
        exist at *baseline_sha* (ceremony only ever remediates pre-existing
        files, so this should not occur in practice), or if git fails: the
        patch could not be made. Returns ``""`` when the fix changes no byte,
        which is the author's mistake and not a broken tool (#1684).
        """
        staged = (
            PathResolver(self._ctx.git_service.repo_path).workflows_dir
            / "crates"
            / "inbox"
            / crate_id
            / file_path
        )
        if not staged.exists():
            logger.warning(
                "RemediationCeremony: staged file not found for patch generation - %s",
                staged,
            )
            return None

        aligned_bytes = staged.read_text(encoding="utf-8")
        worktree = self._ctx.git_service.create_worktree(baseline_sha)
        try:
            wt_path = Path(worktree.repo_path)
            target = wt_path / file_path
            if not target.exists():
                logger.warning(
                    "RemediationCeremony: %s missing at baseline %s in patch worktree",
                    file_path,
                    baseline_sha,
                )
                return None
            # governance.mutation_surface.filehandler_required: all
            # filesystem writes route through FileHandler, never a raw
            # Path.write_text — the worktree sandbox lives under this
            # repo's var/tmp/ (GitService.create_worktree roots it at
            # PathResolver(repo_path).tmp_dir), so it resolves as a normal
            # repo-relative path. ephemeral-scratch classification means no
            # source-shape transforms; the only change applied is
            # ensure_trailing_newline, which is idempotent for the
            # already-newline-terminated bytes _align_staged_file produces
            # (proven byte-equivalent by
            # test_generate_patch_reproduces_aligned_bytes_via_git_apply).
            file_handler = self._ctx.file_handler
            rel_target = str(target.relative_to(file_handler.repo_path))
            write_result = file_handler.write_runtime_text(rel_target, aligned_bytes)
            if write_result.status != "success":
                logger.warning(
                    "RemediationCeremony: failed to stage aligned bytes into "
                    "patch worktree for %s - %s",
                    file_path,
                    write_result.detail,
                )
                return None
            result = ToolRunner.run_git(wt_path, "diff", "--", file_path)
            if result.returncode != 0:
                logger.warning(
                    "RemediationCeremony: git diff failed for %s - %s",
                    file_path,
                    (result.stderr or "")[:300],
                )
                return None
            return result.stdout
        finally:
            worktree.cleanup()
