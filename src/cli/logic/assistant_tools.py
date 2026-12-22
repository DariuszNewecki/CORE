# src/cli/logic/assistant_tools.py

"""The assistant surface's tools: one allowlist behind every face (ADR-168 D3, D4.3).

The CLI commands (``law``, ``decisions``, ``code verify``) and the MCP server
call ``invoke`` with the same name and arguments, so every face gives the same
answer from the same code. This is the parity half of the D2 amendment
(2026-10-06): one shared core, thin faces.

The allowlist is explicit. Nothing here reflects routes, registries or CLI
commands. The read tools are read-only: no database, no LLM, no writes.

ADR-168 Amendment 2026-10-10 A1 adds exactly one write: submitting a change
as a proposal, in two steps so the full check (minutes) never outlives a tool
call. ``validate_change`` asks CORE to check a patch in general mode;
``submit_change`` reads that run and, if it passed, asks CORE to create a
PENDING proposal. Both reach CORE only over its API (CORE does the writing,
as itself) and only on the routes in ``_SUBMIT_ROUTES``. None approves,
rejects or executes; none can record governor authority (D3).

``core_status`` reads CORE's state through its API (``GET
/v1/status/health``): read.state for the Governor and Producers, who never
read the database themselves (ADR-068 amendment 2026-10-15, rule 3). It
writes nothing; without a running CORE it says so.
"""

from __future__ import annotations

import getpass
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from api.cli.client import CoreApiClient
from mind.governance.fast_verdict import run_fast_verdict
from shared.infrastructure.assistant_surface.law_facts import LawFacts
from shared.infrastructure.intent.intent_repository import IntentRepository
from shared.path_resolver import PathResolver


Handler = Callable[[Path, dict[str, Any]], Awaitable[dict[str, Any]]]


# ID: f3cc4ff6-ee95-4367-982f-e175134f0b38
class ToolInputError(ValueError):
    """A tool was called with missing or invalid arguments."""


@dataclass(frozen=True)
# ID: e9ead535-b4fd-4a7a-a4c5-704fbd14f487
class AssistantTool:
    """One allowlisted operation, with the JSON Schema of its input.

    ``reads_only`` is False for the two tools that ask CORE's API to act
    (start a check run, record a pending proposal); clients must not treat
    them as read-only. ``reaches_core`` is True for a read tool that asks
    CORE's API rather than reading the repository.
    """

    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Handler
    reads_only: bool = True
    reaches_core: bool = False


def _text(arguments: dict[str, Any], key: str) -> str:
    value = arguments.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolInputError(f"'{key}' is required and must be a non-empty string.")
    return value.strip()


def _patch(arguments: dict[str, Any]) -> str:
    """The patch exactly as given — never stripped: git needs its final
    newline, and the validation run is bound to these exact bytes."""
    value = arguments.get("patch")
    if not isinstance(value, str) or not value.strip():
        raise ToolInputError("'patch' is required and must be a non-empty string.")
    return value


async def _law_rule(repo_root: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    return LawFacts(repo_root).rule(_text(arguments, "rule_id")).as_dict()


async def _law_rules(repo_root: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    match = arguments.get("match")
    if match is not None and not isinstance(match, str):
        raise ToolInputError("'match' must be a string when given.")
    return LawFacts(repo_root).rules(match or None).as_dict()


async def _law_can_write(repo_root: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    return LawFacts(repo_root).can_write(_text(arguments, "path")).as_dict()


async def _decision_adr(repo_root: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    return LawFacts(repo_root).adr(_text(arguments, "adr_id")).as_dict()


async def _decision_adrs(repo_root: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    status = arguments.get("status")
    if status is not None and not isinstance(status, str):
        raise ToolInputError("'status' must be a string when given.")
    return LawFacts(repo_root).adrs(status=status or None).as_dict()


async def _change_verdict(repo_root: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    files = arguments.get("files")
    if files is not None:
        if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
            raise ToolInputError("'files' must be a list of paths when given.")
        files = [_inside(repo_root, f) for f in files]
    intent_repo = IntentRepository(strict=True, root=repo_root / ".intent")
    intent_repo.initialize()
    return await run_fast_verdict(intent_repo, repo_root, files=files or None)


def _inside(repo_root: Path, path: str) -> str:
    """Repository-relative form of ``path``; refuses a path outside the root."""
    root = repo_root.resolve()
    candidate = Path(path)
    absolute = (candidate if candidate.is_absolute() else root / candidate).resolve()
    try:
        return absolute.relative_to(root).as_posix()
    except ValueError as exc:
        raise ToolInputError(f"'{path}' is outside this repository.") from exc


# Every API call the submit tools make: (method, path prefix). A test holds
# the tools to this list (ADR-168 D3 authority enumeration).
_SUBMIT_ROUTES: tuple[tuple[str, str], ...] = (
    ("POST", "/v1/fix/run/assisted.validate_diff"),
    ("GET", "/v1/fix/runs/"),
    ("POST", "/v1/proposals/submit"),
)


# Where a running CORE listens, in order (#1609). On a host with separate
# accounts the producers' socket; on a normal install the one install-core.sh
# makes in the checkout. A socket this account may not use is passed over.
_PRODUCER_SOCKET = Path("/run/core/api-producer/api.sock")
_CHECKOUT_SOCKET_NAME = "core-api.sock"


def _client(repo_root: Path) -> CoreApiClient:
    """A client for this host's CORE: ``CORE_API_URL`` when it is set, else
    the first socket above that this account may use, else the default.

    So one committed ``.mcp.json`` fits every host. The socket only carries
    the call; who the caller is, and what they may do, the API decides.
    """
    if os.environ.get("CORE_API_URL"):
        return CoreApiClient()
    checkout = PathResolver(repo_root.resolve()).run_dir / _CHECKOUT_SOCKET_NAME
    for path in (_PRODUCER_SOCKET, checkout):
        if os.access(path, os.R_OK | os.W_OK) and path.is_socket():
            return CoreApiClient(base_url=f"unix://{path}")
    return CoreApiClient()


async def _validate_change(
    repo_root: Path, arguments: dict[str, Any]
) -> dict[str, Any]:
    patch = _patch(arguments)
    dispatched = await _client(repo_root)._request(
        "POST",
        "/v1/fix/run/assisted.validate_diff",
        json={
            "target_files": [],
            "write": False,
            "params": {"patch": patch, "general": True},
        },
    )
    return {
        "validation_run_id": dispatched.get("run_id"),
        "status": dispatched.get("status", "pending"),
        "next": "call submit_change with this validation_run_id once it has completed "
        "(a full check takes a few minutes)",
    }


async def _submit_change(repo_root: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    run_id = _text(arguments, "validation_run_id")
    refs = arguments.get("anchor_refs")
    if (
        not isinstance(refs, list)
        or not all(isinstance(r, str) for r in refs)
        or not refs
    ):
        raise ToolInputError("'anchor_refs' must be a non-empty list of strings.")
    retires = arguments.get("retires") or []
    if not isinstance(retires, list) or not all(isinstance(r, str) for r in retires):
        raise ToolInputError("'retires' must be a list of strings when given.")
    client = _client(repo_root)
    run = await client._request("GET", f"/v1/fix/runs/{run_id}")
    status = run.get("status")
    if status not in ("completed", "failed"):
        return {
            "submitted": False,
            "validation_status": status,
            "next": "wait and call again",
        }
    result = run.get("result") or {}
    if status != "completed" or not result.get("ok"):
        data = result.get("data") or {}
        return {
            "submitted": False,
            "validation_status": status,
            "reason": "the change did not pass CORE's checks; nothing was submitted",
            "validation_results": data.get("validation_results"),
            "blocking_findings": data.get("blocking_findings"),
            "class_b": data.get("class_b"),
            "error": data.get("error")
            or data.get("audit_error")
            or result.get("error"),
        }
    # The producer as claimed, plus the account that actually ran this tool.
    producer = f"{_text(arguments, 'producer')} (account: {getpass.getuser()})"
    proposal = await client._request(
        "POST",
        "/v1/proposals/submit",
        json={
            "patch": _patch(arguments),
            "validation_run_id": run_id,
            "goal": _text(arguments, "goal"),
            "anchor_kind": _text(arguments, "anchor_kind"),
            "anchor_refs": refs,
            "producer": producer,
            "retires": retires,
        },
    )
    return {"submitted": True, **proposal}


async def _core_status(repo_root: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    try:
        health = await _client(repo_root)._request("GET", "/v1/status/health")
    except Exception as exc:
        return {
            "available": False,
            "reason": f"CORE's API could not be reached: {type(exc).__name__}: {exc}",
        }
    try:
        spend = await _client(repo_root)._request("GET", "/v1/status/spend?days=7")
    except Exception as exc:
        spend = {"error": f"{type(exc).__name__}: {exc}"}
    return {"available": True, **health, "spend_7_days": spend}


_STRING = {"type": "string"}

TOOLS: dict[str, AssistantTool] = {
    tool.name: tool
    for tool in (
        AssistantTool(
            name="law_rule",
            description=(
                "What a CORE rule says: statement, enforcement level, authority, "
                "and the mechanism that enforces it, with source files."
            ),
            input_schema={
                "type": "object",
                "properties": {"rule_id": _STRING},
                "required": ["rule_id"],
                "additionalProperties": False,
            },
            handler=_law_rule,
        ),
        AssistantTool(
            name="law_can_write",
            description=(
                "May a producer write this path? Answers what the law says and, "
                "separately, what actually enforces it; never one word."
            ),
            input_schema={
                "type": "object",
                "properties": {"path": _STRING},
                "required": ["path"],
                "additionalProperties": False,
            },
            handler=_law_can_write,
        ),
        AssistantTool(
            name="law_rules",
            description=(
                "Every rule declared in this project: id, enforcement (blocking, "
                "reporting ...), a one-line statement, the engine and check that "
                "run it, and its file. Optional 'match': a rule-id prefix (e.g. "
                "'starter.') or a pack id (e.g. 'core/starter-python')."
            ),
            input_schema={
                "type": "object",
                "properties": {"match": _STRING},
                "additionalProperties": False,
            },
            handler=_law_rules,
        ),
        AssistantTool(
            name="decision_adr",
            description=(
                "One architecture decision record (ADR): id, title, status and its "
                "decision headings, with its file. Accepts the ID with or without its 'ADR-' prefix."
            ),
            input_schema={
                "type": "object",
                "properties": {"adr_id": _STRING},
                "required": ["adr_id"],
                "additionalProperties": False,
            },
            handler=_decision_adr,
        ),
        AssistantTool(
            name="decision_adrs",
            description=(
                "Every ADR's id, title and status; optionally only those whose "
                "status begins with the given text (for example 'accepted')."
            ),
            input_schema={
                "type": "object",
                "properties": {"status": _STRING},
                "additionalProperties": False,
            },
            handler=_decision_adrs,
        ),
        AssistantTool(
            name="change_verdict",
            description=(
                "Fast verdict on the current change (every path that differs from "
                "HEAD, or the given files): BLOCKED, CLEAR_IN_SCOPE, NO_CHANGES or "
                "NOT_EVALUATED (nothing could be judged; see 'error'), naming the "
                "rules it evaluated, the non-blocking findings in scope, and every "
                "rule it did not evaluate. Producer feedback, never "
                "PASS: the full audit (CI) stays authoritative."
            ),
            input_schema={
                "type": "object",
                "properties": {"files": {"type": "array", "items": _STRING}},
                "additionalProperties": False,
            },
            handler=_change_verdict,
        ),
        AssistantTool(
            name="validate_change",
            description=(
                "Step 1 of submitting a change: ask "
                "CORE to check a unified diff in full (governed-text refusal, full "
                "blocking audit, test rules, tests). Returns a validation_run_id at "
                "once; the check takes a few minutes. Writes nothing to the tree."
            ),
            input_schema={
                "type": "object",
                "properties": {"patch": _STRING},
                "required": ["patch"],
                "additionalProperties": False,
            },
            handler=_validate_change,
            reads_only=False,
        ),
        AssistantTool(
            name="submit_change",
            description=(
                "Step 2: if the validation run passed, CORE creates a PENDING proposal "
                "for the same patch, with its anchor (issue | adr | governor_request), "
                "producer and what it retires. It answers with proposal_id, status "
                "(pending), approval_required, scope_files and step_zero (the report "
                "the governor sees before approving). Approval is always "
                "the governor's, typed at a terminal; this tool never approves. If "
                "the run is still going or failed, says so and submits nothing."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "patch": _STRING,
                    "validation_run_id": _STRING,
                    "goal": _STRING,
                    "anchor_kind": {
                        "type": "string",
                        "enum": ["issue", "adr", "governor_request"],
                    },
                    "anchor_refs": {"type": "array", "items": _STRING},
                    "producer": _STRING,
                    "retires": {"type": "array", "items": _STRING},
                },
                "required": [
                    "patch",
                    "validation_run_id",
                    "goal",
                    "anchor_kind",
                    "anchor_refs",
                    "producer",
                ],
                "additionalProperties": False,
            },
            handler=_submit_change,
            reads_only=False,
        ),
        AssistantTool(
            name="core_status",
            description=(
                "CORE's runtime state at a glance, read through its API: workers "
                "with heartbeat ages and liveness, open blackboard entries, the "
                "oldest open finding, stuck signals, live proposals, and findings "
                "created vs resolved in 7 days, with the ten rules that abandoned "
                "the most findings in those days, and LLM spend for the last 7 days "
                "(spend_7_days: per day, per role and model). Read-only; without a "
                "running CORE it answers available: false."
            ),
            input_schema={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
            handler=_core_status,
            reaches_core=True,
        ),
    )
}


# ID: a2643b7e-8f1f-4fb0-a1d6-badb189e4d01
async def invoke(
    name: str, arguments: dict[str, Any] | None, repo_root: Path
) -> dict[str, Any]:
    """Run allowlisted tool ``name`` against ``repo_root``. Raises
    ``ToolInputError`` for an unknown tool or invalid arguments."""
    tool = TOOLS.get(name)
    if tool is None:
        raise ToolInputError(f"No assistant tool named {name!r}.")
    return await tool.handler(Path(repo_root).resolve(), dict(arguments or {}))
