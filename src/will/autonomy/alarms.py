# src/will/autonomy/alarms.py
"""Alarms that wait for the governor and close when their cause is gone (#1783).

The worker that raised an alarm looks again anyway; when it sees that the cause
is gone, it closes the alarm and says which run saw it. Never by time alone
(CORE-REQ-018).
"""

from __future__ import annotations

from typing import Any

from shared.logger import getLogger


logger = getLogger(__name__)


# ID: f195d985-9d43-4299-a6a2-7c9988f4789c
async def close_alarm(
    subject: str, *, reason: str, resolved_by: str, evidence: dict[str, Any]
) -> int:
    """Close the open alarm with exactly *subject*; the number of rows closed.

    Never raises: the run that saw the cause gone succeeded, and the next one
    closes what this one could not.
    """
    from body.services.service_registry import service_registry

    try:
        blackboard = await service_registry.get_blackboard_service()
        closed = await blackboard.resolve_open_findings_by_subject(
            subject, reason=reason, resolved_by=resolved_by, evidence=evidence
        )
    except Exception as exc:
        logger.warning("%s: could not close alarm %s: %s", resolved_by, subject, exc)
        return 0
    if closed:
        logger.info("%s: alarm %s closed: %s", resolved_by, subject, reason)
    return int(closed)


# ID: 59a84269-a193-4ae2-b2ac-aea15ff91d65
def failure_reasons(data: dict[str, Any]) -> list[str]:
    """Why an action failed, in its own words.

    An action that ran gives an ``errors`` list. One that was refused or broke
    before it ran has none: the executor gives ``error`` and a detail.
    """
    if errors := data.get("errors"):
        return [str(e) for e in errors]
    said = [data.get(k) for k in ("error_type", "error", "detail", "details")]
    reasons = ": ".join(str(s) for s in said if s)
    return [reasons or f"the action failed and gave no reason; it returned {data}"]
