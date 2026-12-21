# src/mind/logic/engines/cli_gate/engine.py

"""CLI Gate Engine.

Audits the Typer command registry as a single context-level surface.
Replaces the manual ``audit_cli_registry`` self-check path for the
seven registry-interrogating rules and adds source-AST verification of
``cli.discovery_strict`` against the CLI loader file. ``openapi_current``
compares the committed API contract with the routes the audited tree's API
publishes (``api.contract_current``); it does not walk the registry.

CONSTITUTIONAL ALIGNMENT:
- All eleven check_types are context-level (``is_context_level_for``
  returns True) — the substrate is the live Typer app, not a per-file
  walk, so the per-file dispatcher is never engaged.
- The Typer app import is deferred to ``verify_context`` so engine
  discovery at ``EngineRegistry.initialize`` time does NOT trigger the
  heavy module-level side effects in ``cli.admin_cli``.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, cast

from mind.logic.engines.base import BaseEngine, EngineResult, EvidenceClass
from mind.logic.engines.cli_gate.base_check import CliCheck
from mind.logic.engines.cli_gate.checks import (
    AsyncExecutionCheck,
    DangerousExplicitCheck,
    DiscoveryStrictCheck,
    DocsNoPhantomCommandsCheck,
    HelpRequiredCheck,
    NoDuplicatesCheck,
    NoLayerExposureCheck,
    OpenApiCurrentCheck,
    ReferenceCurrentCheck,
    ResourceFirstCheck,
    StandardVerbsCheck,
)
from shared.logger import getLogger
from shared.models import AuditFinding, AuditSeverity
from shared.path_resolver import PathResolver


if TYPE_CHECKING:
    from mind.governance.audit_context import AuditorContext

logger = getLogger(__name__)

# The audited tree's own CLI entry point; when it exists, the imported app
# must be this file or the registry describes some other tree (#965).
_ADMIN_CLI_REL = Path("src") / "cli" / "admin_cli.py"
# Reads the audited tree's source, not the imported app: valid either way.
_SOURCE_ONLY_CHECKS = frozenset({"discovery_strict"})
# Read the audited tree's API, not the CLI: they never walk the registry, and
# guard their own import against the same #965 mismatch.
_NO_REGISTRY_CHECKS = frozenset({"openapi_current"})


# ID: aed8de1d-e261-48e2-8d89-43cb90dcee55
class CliNotAuditedError(Exception):
    """The importable CLI is not the audited tree's CLI (#965)."""


# ID: dc55a68d-d7f9-4645-984a-c9c432c472d8
class CliGateEngine(BaseEngine):
    """Context-level auditor for the Typer command registry."""

    engine_id = "cli_gate"
    evidence_class = EvidenceClass.PROVEN  # ADR-113: deterministic verdict
    _context_check_types: ClassVar[frozenset[str]] = frozenset(
        {
            "resource_first",
            "no_layer_exposure",
            "standard_verbs",
            "dangerous_explicit",
            "async_execution",
            "discovery_strict",
            "help_required",
            "no_duplicates",
            # ADR-167: docs correspondence with the live CLIs.
            "reference_current",
            "docs_no_phantom_commands",
            # ADR-087 D9: the committed API contract matches the routes.
            "openapi_current",
        }
    )

    # ID: 31883c58-8573-48fa-b9c0-cb63c613f755
    def __init__(self, path_resolver: PathResolver) -> None:
        self._path_resolver = path_resolver

        check_instances: list[CliCheck] = [
            ResourceFirstCheck(),
            NoLayerExposureCheck(),
            StandardVerbsCheck(),
            DangerousExplicitCheck(),
            AsyncExecutionCheck(),
            HelpRequiredCheck(),
            NoDuplicatesCheck(),
            DiscoveryStrictCheck(path_resolver=path_resolver),
            ReferenceCurrentCheck(path_resolver=path_resolver),
            DocsNoPhantomCommandsCheck(path_resolver=path_resolver),
            OpenApiCurrentCheck(path_resolver=path_resolver),
        ]

        self._checks: dict[str, CliCheck] = {
            check.check_type: check for check in check_instances
        }

        logger.debug(
            "CliGateEngine initialized with %d check types: %s",
            len(self._checks),
            ", ".join(sorted(self._checks.keys())),
        )

    # ID: 934d1396-88a7-4ccd-991f-c9f198bed27d
    async def verify_context(
        self, context: AuditorContext, params: dict[str, Any]
    ) -> list[AuditFinding]:
        """Dispatch the requested check_type against the Typer command
        registry. The Typer app is imported lazily here, once per call,
        so engine discovery stays hermetic.
        """
        check_type = params.get("check_type")
        if not check_type:
            return [
                AuditFinding(
                    check_id="cli_gate.error",
                    severity=AuditSeverity.BLOCK,
                    message="Missing 'check_type' parameter in cli_gate mapping.",
                    file_path="none",
                )
            ]

        check_logic = self._checks.get(check_type)
        if not check_logic:
            return [
                AuditFinding(
                    check_id="cli_gate.error",
                    severity=AuditSeverity.BLOCK,
                    message=(
                        f"cli_gate has no implementation for check_type '{check_type}'"
                    ),
                    file_path="none",
                )
            ]

        if check_type in _NO_REGISTRY_CHECKS:
            try:
                return check_logic.verify([], params)
            except Exception as exc:
                logger.error(
                    "cli_gate check '%s' failed: %s", check_type, exc, exc_info=True
                )
                return [self._internal_error(check_type, exc)]

        try:
            commands = self._walk_registry()
        except CliNotAuditedError as exc:
            if check_type not in _SOURCE_ONLY_CHECKS:
                return [self._not_audited(check_type, str(exc))]
            commands = []
        except Exception as exc:
            logger.error(
                "cli_gate failed to walk Typer registry: %s", exc, exc_info=True
            )
            return [
                AuditFinding(
                    check_id=f"cli_gate.{check_type}.error",
                    severity=AuditSeverity.BLOCK,
                    message=(
                        f"cli_gate could not introspect the Typer registry: {exc}"
                    ),
                    file_path="none",
                )
            ]

        try:
            return check_logic.verify(commands, params)
        except Exception as exc:
            logger.error(
                "cli_gate check '%s' failed: %s", check_type, exc, exc_info=True
            )
            return [self._internal_error(check_type, exc)]

    @staticmethod
    def _internal_error(check_type: str, exc: Exception) -> AuditFinding:
        return AuditFinding(
            check_id=f"cli_gate.{check_type}.error",
            severity=AuditSeverity.BLOCK,
            message=f"Internal cli_gate error during {check_type}: {exc}",
            file_path="none",
        )

    # ID: df3b2825-4023-47f0-b55a-492f21ee2ba0
    def _walk_registry(self) -> list[dict[str, Any]]:
        """Lazily import the Typer app and walk it once.

        The import is deferred so that EngineRegistry's import-time
        discovery does not trigger ``cli.admin_cli``'s module-level
        ``create_core_context`` bootstrap. The first audit run pays
        the cost once; sys.modules caches the import for subsequent
        runs in the same process.

        Normalises ``cmd['file_path']`` to repo-relative before returning
        (#486). Commands whose source file lives outside the consumer's
        ``repo_root`` are dropped from the audit list (#547) — when
        ``core-runtime`` is pip-installed against a consumer repo, the
        ``from cli.admin_cli`` import resolves to the wheel under
        site-packages, and the rule's discipline applies to whatever
        CLI the consumer themselves authored, not to framework code
        they didn't write.
        """
        from cli.admin_cli import app as main_app
        from shared.cli.app_introspection import walk_typer_app
        from shared.protocols.typer_protocols import TyperAppLike

        repo_root = self._path_resolver.repo_root
        own_cli = repo_root / _ADMIN_CLI_REL
        imported = getattr(sys.modules.get("cli.admin_cli"), "__file__", None)
        if (
            own_cli.is_file()
            and imported
            and Path(imported).resolve() != own_cli.resolve()
        ):
            # A worktree or sandbox audit with an editable install imports
            # the main tree's CLI; every command would then be dropped as
            # out-of-repo below and the rules would pass on nothing (#965).
            raise CliNotAuditedError(
                f"the importable CLI is {imported}, not the audited tree's {own_cli}"
            )

        commands = walk_typer_app(
            cast(TyperAppLike, main_app), include_missing_handlers=True
        )
        filtered: list[dict[str, Any]] = []
        for cmd in commands:
            fp = cmd.get("file_path")
            if not fp or fp in ("none", "unknown"):
                # Registry-level entry without a resolved source file; keep
                # so registry-shape checks (no_duplicates, resource_first
                # against the command tree) still see it.
                filtered.append(cmd)
                continue
            p = Path(fp)
            if not p.is_absolute():
                # Already relative; trust the upstream walker.
                filtered.append(cmd)
                continue
            try:
                cmd["file_path"] = str(p.relative_to(repo_root))
                filtered.append(cmd)
            except ValueError:
                # Path outside the consumer's repo (e.g. pip-installed
                # core-runtime under site-packages). The rule applies to
                # the consumer's own CLI surface, not to framework code
                # vendored by the wheel — drop the entry rather than
                # surfacing a finding the consumer can't act on. See #547.
                logger.debug(
                    "cli_gate: dropping out-of-repo command %s (file_path=%s, repo_root=%s)",
                    cmd.get("command"),
                    fp,
                    repo_root,
                )
        return filtered

    @staticmethod
    def _not_audited(check_type: str, reason: str) -> AuditFinding:
        """Could not check is not clean (#965): one ENFORCEMENT_UNAVAILABLE."""
        return AuditFinding(
            check_id=f"cli_gate.{check_type}",
            severity=AuditSeverity.BLOCK,  # rule_executor maps from rule.enforcement
            message=(
                f"cli_gate {check_type} could not run against the audited tree: "
                f"{reason}. Compliance status UNKNOWN for this rule -- not a pass."
            ),
            file_path="none",
            context={
                "finding_type": "ENFORCEMENT_UNAVAILABLE",
                "reason": "cli_not_audited_tree",
                "check_type": check_type,
            },
        )

    # ID: 70dce438-c504-4819-8f1b-d4bdf3362cf6
    async def verify(self, file_path: Path, params: dict[str, Any]) -> EngineResult:
        """Required by BaseEngine, never reached: every cli_gate
        check_type is context-level, so the rule executor dispatches
        through verify_context instead of iterating files.
        """
        return EngineResult(
            ok=True,
            message="cli_gate is context-level; per-file verify is not used.",
            violations=[],
            engine_id=self.engine_id,
        )
