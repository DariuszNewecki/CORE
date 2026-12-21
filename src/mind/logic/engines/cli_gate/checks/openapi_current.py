# src/mind/logic/engines/cli_gate/checks/openapi_current.py

"""Verifies api.contract_current (ADR-087 D9): the committed OpenAPI document
equals what ``render_openapi_document`` renders from the audited tree's routes.

The committed ``docs/reference/openapi.json`` is CORE's public API contract.
A route is in the contract exactly when the code publishes it (FastAPI's
default); ``include_in_schema=False`` keeps it internal. Without this check a
new route joins the contract silently. With it, the audit fails until the
committed copy is regenerated, so every change to the contract shows up as a
diff of that file in the pull request that makes it.

Deterministic and shares one renderer with ``core-admin docs generate``.
It never passes on a comparison it did not make: when the importable API is
not the audited tree's (an editable install seen from a worktree or sandbox,
#965), the check returns one ENFORCEMENT_UNAVAILABLE finding.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mind.logic.engines.cli_gate.base_check import CliCheck
from shared.models import AuditFinding, AuditSeverity
from shared.path_resolver import PathResolver


_CHECK_ID = "cli_gate.openapi_current"
_API_MAIN_REL = Path("src") / "api" / "main.py"
_REMEDY = "Regenerate with `core-admin docs generate --write`."


# ID: bd95ad42-540c-4d2d-b1bd-23ab99e34455
def live_openapi_document() -> tuple[str, str]:
    """Render the importable API's contract; return (rel_path, document)."""
    # Deferred: importing the app pulls in every router, which engine
    # discovery must not trigger.
    from api.openapi_document import OPENAPI_DOCUMENT, render_openapi_document

    return OPENAPI_DOCUMENT, render_openapi_document()


def _imported_api_main() -> str | None:
    import api.main  # noqa: F401  (loads the module whose file we compare)

    return getattr(sys.modules.get("api.main"), "__file__", None)


# ID: c03a0367-2999-4c82-b390-1edc99ffd332
class OpenApiCurrentCheck(CliCheck):
    check_type = "openapi_current"

    # ID: 64a53472-27af-4cca-89ea-30f1af947ce7
    def __init__(
        self,
        path_resolver: PathResolver,
        render: Callable[[], tuple[str, str]] = live_openapi_document,
        imported_api_main: Callable[[], str | None] = _imported_api_main,
    ) -> None:
        self._path_resolver = path_resolver
        self._render = render
        self._imported_api_main = imported_api_main

    # ID: 085350e9-8431-49b6-9fab-94f9bf775877
    def verify(
        self, commands: list[dict[str, Any]], params: dict[str, Any]
    ) -> list[AuditFinding]:
        repo_root = self._path_resolver.repo_root
        own_api = repo_root / _API_MAIN_REL
        if not own_api.is_file():
            # The audited tree serves no API, so it has no contract to keep.
            return []

        imported = self._imported_api_main()
        if not imported or Path(imported).resolve() != own_api.resolve():
            return [self._not_audited(imported, own_api)]

        rel_path, expected = self._render()
        target = repo_root / rel_path
        if not target.is_file():
            message = f"The API contract {rel_path} is missing. {_REMEDY}"
        elif target.read_text(encoding="utf-8") != expected:
            message = (
                f"The API contract {rel_path} does not match the routes the "
                f"code publishes. {_REMEDY}"
            )
        else:
            return []
        return [
            AuditFinding(
                check_id=_CHECK_ID,
                severity=AuditSeverity.INFO,  # rule_executor maps from enforcement
                message=message,
                file_path=rel_path,
                context={"document": rel_path},
            )
        ]

    @staticmethod
    def _not_audited(imported: str | None, own_api: Path) -> AuditFinding:
        """Could not check is not clean (#965): one ENFORCEMENT_UNAVAILABLE."""
        return AuditFinding(
            check_id=_CHECK_ID,
            severity=AuditSeverity.BLOCK,  # rule_executor maps from enforcement
            message=(
                f"cli_gate openapi_current could not run against the audited "
                f"tree: the importable API is {imported}, not {own_api}. "
                "Compliance status UNKNOWN for this rule -- not a pass."
            ),
            file_path="none",
            context={
                "finding_type": "ENFORCEMENT_UNAVAILABLE",
                "reason": "api_not_audited_tree",
                "check_type": "openapi_current",
            },
        )
