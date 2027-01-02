# src/will/autonomy/waiting_list.py
"""One list of everything that waits for the governor (CORE-REQ-004, #1580).

Pure: what each source holds goes in, the list comes out. What waits is decided
where it is known: the inbox (``body.services.governor_inbox``), the gate for
proposals (``ProposalService``), the record of orders (``OrderStoryService``)
and core-pipeline's status file. A source that cannot be read is named, and the
list is then not ``complete``: unread never looks like "nothing waits".
"""

from __future__ import annotations

import textwrap
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from shared.logger import getLogger


logger = getLogger(__name__)

KINDS = ("finding", "proposal", "order", "promotion")

NOT_INCLUDED = [
    {
        "what": "pull requests that change the law and wait for your approval",
        "where": "on GitHub, among the open pull requests into main",
    },
    {
        "what": "law proposals, which you approve by applying them",
        "where": "core-admin law apply",
    },
    {
        "what": "clusters of a campaign that wait for accept or reject",
        "where": "core-admin dev campaign list",
    },
]


@dataclass(frozen=True)
# ID: d8afed99-c5fa-480d-9666-7ce410f84c1f
class Source:
    """What one kind has waiting. With a ``problem`` it could not be read."""

    kind: str
    items: list[dict[str, Any]] = field(default_factory=list)
    problem: str | None = None
    note: str | None = None


# ID: 36062cf8-ea9b-4933-b519-e39370e46420
async def read_source(
    kind: str, read: Callable[[], Awaitable[list[dict[str, Any]]]]
) -> Source:
    """The items of *read*, or why there are none. Never raises."""
    try:
        return Source(kind, await read())
    except Exception as exc:
        logger.warning("what waits: %s could not be read", kind, exc_info=True)
        return Source(kind, problem=f"It could not be read ({type(exc).__name__}).")


# ID: 74a859f7-8e25-4e40-8552-7c62f192b228
def waiting_list(sources: list[Source]) -> dict[str, Any]:
    """All items, the oldest first. Those without a time come last."""
    items = [item for source in sources for item in source.items]
    items.sort(key=lambda item: (item["since"] is None, _time(item["since"])))
    return {
        "count": len(items),
        "counts": {source.kind: len(source.items) for source in sources},
        "complete": not any(source.problem for source in sources),
        "sources": [
            {
                "kind": source.kind,
                "readable": source.problem is None,
                "reason": source.problem or source.note,
            }
            for source in sources
        ],
        "not_included": NOT_INCLUDED,
        "items": items,
    }


# ID: 1cf48782-8d89-4431-8187-c3bf21f2cf7e
def finding_item(finding: dict[str, Any], command: str) -> dict[str, Any]:
    """An item of the inbox. It waits since it was handed over, if that was later
    than the finding."""
    payload = finding["payload"]
    title = str(payload.get("message") or finding["subject"])
    path = payload.get("file_path")
    if path and path not in title:
        title = f"{title} ({path})"
    delegation = payload.get("delegation")
    handed = delegation.get("delegated_at") if isinstance(delegation, dict) else None
    since = handed if _is_time(handed) else finding["created_at"]
    return _item(
        "finding",
        finding["id"],
        title,
        since,
        "The finding has no time.",
        _act(command=command),
        {
            "subject": finding["subject"],
            "status": finding["status"],
            "copies": finding["copies"],
            "for_lane": finding["for_lane"],
        },
    )


# ID: eb8d62e1-a252-41a8-a338-98b5c8d45122
def proposal_item(proposal: Any, command: str | None) -> dict[str, Any]:
    """A proposal that is ready for the governor."""
    return _item(
        "proposal",
        proposal.proposal_id,
        proposal.goal,
        proposal.created_at.isoformat(),
        None,
        _act(
            command=command,
            reason="The program `core` (core-cli) is not installed beside CORE.",
        ),
        {
            "goal": proposal.goal,
            "created_by": proposal.created_by,
            "risk": proposal.risk.overall_risk if proposal.risk else None,
            "files": proposal.scope.files,
        },
    )


# ID: cb0ad108-5146-43e5-b75f-f8b9ee3ec64d
def order_item(order: dict[str, Any]) -> dict[str, Any]:
    """An order that waits for go or no."""
    doubt = "" if order["certain"] else " (or it stopped: CORE cannot tell)"
    return _item(
        "order",
        order["run_id"],
        f"Go or no?{doubt} {order['order'] or 'The order is not recorded.'}",
        order["asked_at"],
        None,
        _act(reason="Answer in the terminal where you gave the order."),
        {"order": order["order"], "certain": order["certain"]},
    )


# ID: 7897ab41-f389-4af2-b502-45974a151686
def promotion_item(commit: str, link: str) -> dict[str, Any]:
    """A promotion that waits for the approval of its pull request."""
    return _item(
        "promotion",
        commit,
        f"Approve the promotion of {commit[:12]} to live",
        None,
        "core-pipeline does not record since when.",
        _act(link=link),
        {"commit": commit},
    )


def _item(
    kind: str,
    item_id: str,
    title: str,
    since: str | None,
    no_time: str | None,
    act: dict[str, Any],
    details: dict[str, Any],
) -> dict[str, Any]:
    return {
        "kind": kind,
        "id": item_id,
        "title": textwrap.shorten(title, 300, placeholder=" ...") or item_id,
        "since": since,
        "since_reason": None if since else no_time,
        "act": act,
        "details": details,
    }


def _act(
    *, command: str | None = None, link: str | None = None, reason: str | None = None
) -> dict[str, Any]:
    done = command or link
    return {"command": command, "link": link, "reason": None if done else reason}


def _is_time(value: Any) -> bool:
    try:
        datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    return True


def _time(since: str | None) -> datetime:
    if since is None:
        return datetime.max.replace(tzinfo=UTC)
    at = datetime.fromisoformat(since)
    return at if at.tzinfo else at.replace(tzinfo=UTC)
