# src/body/services/returning_faults.py
"""Findings that came back (ADR-027). Read-only.

A finding's subject is its identity (ADR-091 D2), and the database keeps at most
one active row per subject. So a later row with the same subject means that the
finding was closed and came back, also when that later row is closed again.

Two cases: it came back after a proposal that repaired it, or it is opened and
closed again and again, with or without a proposal.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from body.services.blackboard_service.blackboard_query_service import (
    BlackboardQueryService,
)


if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

AFTER_REPAIR = "returned_after_repair"
KEEPS_RETURNING = "keeps_returning"

# Only what a sensor looks at again by itself can come back. :left_out holds the
# subjects that are no fault (work handed on, the coherence sensor's own posts).
_RETURNED_AFTER_REPAIR = text(
    """
    WITH repaired AS MATERIALIZED (
        SELECT DISTINCT old.subject, pc.proposal_id, pc.recorded_at,
               pc.post_execution_sha
        FROM core.proposal_consequences pc
        CROSS JOIN LATERAL
            jsonb_array_elements_text(pc.findings_resolved) AS fr(finding_id)
        JOIN core.blackboard_entries old ON old.id = CAST(fr.finding_id AS uuid)
        WHERE (pc.recorded_at > :since OR pc.post_execution_sha = ANY(:arrived))
          AND old.entry_type = 'finding'
          AND old.resolution_mechanism = 'reaudit'
          AND NOT old.subject LIKE ANY(:left_out)
    )
    SELECT r.subject, r.proposal_id, r.recorded_at, r.post_execution_sha,
           later.created_at AS returned_at
    FROM repaired r
    LEFT JOIN core.blackboard_entries later
           ON later.subject = r.subject
          AND later.entry_type = 'finding'
          AND later.resolution_mechanism = 'reaudit'
          AND later.created_at > r.recorded_at
    ORDER BY r.recorded_at, later.created_at
    """
)

_KEEPS_RETURNING = text(
    """
    WITH seen AS (
        SELECT subject, created_at,
               lag(status) OVER (PARTITION BY subject ORDER BY created_at, id)
                   AS before
        FROM core.blackboard_entries
        WHERE entry_type = 'finding'
          AND resolution_mechanism = 'reaudit'
          AND created_at > now() - make_interval(secs => :lookback)
          AND NOT subject LIKE ANY(:left_out)
    ), per_subject AS (
        SELECT subject,
               count(*) FILTER (WHERE returned) AS times_returned,
               min(created_at) FILTER (WHERE returned) AS first_returned_at,
               max(created_at) FILTER (WHERE returned) AS last_returned_at
        FROM (
            SELECT subject, created_at,
                   COALESCE(before IN ('resolved', 'abandoned',
                                       'dry_run_complete', 'suppressed'), false)
                       AS returned
            FROM seen
        ) rows_
        GROUP BY subject
    )
    SELECT looked.at, p.*
    FROM (SELECT count(*) AS at FROM per_subject) looked
    LEFT JOIN per_subject p ON p.times_returned + 1 >= :threshold
    """
)

_STILL_RETURNING = text(
    """
    SELECT DISTINCT subject
    FROM core.blackboard_entries
    WHERE entry_type = 'finding'
      AND subject = ANY(:subjects)
      AND (status NOT IN ('resolved', 'abandoned', 'dry_run_complete', 'suppressed')
           OR created_at > now() - make_interval(secs => :quiet))
    """
)


@dataclass(frozen=True)
# ID: 93cb2674-1ba8-4d3e-ac27-9280a3a1848b
class ReturningFault:
    """One subject that came back."""

    subject: str
    cases: tuple[str, ...]
    times_returned: int
    first_returned_at: datetime
    last_returned_at: datetime
    rule: str
    file_path: str | None
    proposal_id: str | None
    """The last proposal that repaired it before it came back."""


@dataclass(frozen=True)
# ID: 6f24a168-cd58-4438-890b-0018f40dd3d8
class ReturningFaults:
    """What one look found, and how much it looked at."""

    faults: list[ReturningFault]
    subjects_seen: int
    """Different subjects posted in the time the second case looks at."""
    repairs_seen: int
    """Repaired subjects whose repair arrived in the time the first case looks at."""
    repairs_waiting: int
    """Subjects repaired in that time whose repair is not in the code yet."""


@dataclass
class _Found:
    cases: list[str]
    returned: set[datetime]
    times: int = 0
    proposal_id: str | None = None


# ID: eea61c10-8bea-4764-b616-33705437763a
async def find_returning_faults(
    session: AsyncSession,
    *,
    left_out: list[str],
    repair_lookback_sec: int,
    repeat_lookback_sec: int,
    repeat_threshold: int,
    arrivals: Callable[[datetime], dict[str, datetime]],
) -> ReturningFaults:
    """Look for both cases.

    *left_out* are LIKE patterns of subjects that are no fault. *arrivals* gives
    the commits that reached the code the sensors look at since a moment, and
    when. A repair counts from there: CORE's commits wait for delivery, most of
    them longer than the look-back, and a finding that comes back before its
    repair arrived is no failed repair.
    """
    since = datetime.now(UTC) - timedelta(seconds=repair_lookback_sec)
    # Git is a subprocess: it must not hold up the daemon's loop.
    arrived = await asyncio.to_thread(arrivals, since)
    repairs = (
        await session.execute(
            _RETURNED_AFTER_REPAIR,
            {"since": since, "arrived": list(arrived), "left_out": left_out},
        )
    ).fetchall()
    repeats = (
        await session.execute(
            _KEEPS_RETURNING,
            {
                "lookback": repeat_lookback_sec,
                "left_out": left_out,
                "threshold": repeat_threshold,
            },
        )
    ).fetchall()

    found: dict[str, _Found] = {}
    waiting: set[str] = set()
    judged: set[str] = set()
    for row in repairs:
        # A repair without a commit of its own counts from its record.
        counts_from = (
            arrived.get(row.post_execution_sha)
            if row.post_execution_sha
            else row.recorded_at
        )
        if counts_from is None:
            waiting.add(row.subject)
            continue
        judged.add(row.subject)
        if row.returned_at is None or row.returned_at <= counts_from:
            continue
        fault = found.setdefault(row.subject, _Found([AFTER_REPAIR], set()))
        fault.returned.add(row.returned_at)
        fault.times = len(fault.returned)
        fault.proposal_id = str(row.proposal_id)
    for row in repeats:
        if row.subject is None:
            continue
        fault = found.setdefault(row.subject, _Found([], set()))
        fault.cases.append(KEEPS_RETURNING)
        fault.returned |= {row.first_returned_at, row.last_returned_at}
        fault.times = max(fault.times, row.times_returned)

    payloads = await BlackboardQueryService().fetch_latest_finding_payloads(list(found))
    return ReturningFaults(
        faults=[
            ReturningFault(
                subject=subject,
                cases=tuple(fault.cases),
                times_returned=fault.times,
                first_returned_at=min(fault.returned),
                last_returned_at=max(fault.returned),
                rule=_rule(subject, payloads.get(subject, {})),
                file_path=payloads.get(subject, {}).get("file_path")
                or payloads.get(subject, {}).get("source_file"),
                proposal_id=fault.proposal_id,
            )
            for subject, fault in sorted(found.items())
        ],
        subjects_seen=repeats[0].at if repeats else 0,
        repairs_seen=len(judged),
        repairs_waiting=len(waiting),
    )


# ID: 5db4a6fe-9537-4dc4-8c79-b8368c3a73e0
async def subjects_still_returning(
    session: AsyncSession, subjects: list[str], *, quiet_sec: int
) -> set[str]:
    """Which of *subjects* are still a fault: one has an active finding, of any
    sort, or it was posted again in the last *quiet_sec* seconds."""
    rows = await session.execute(
        _STILL_RETURNING, {"subjects": subjects, "quiet": quiet_sec}
    )
    return set(rows.scalars())


def _rule(subject: str, payload: dict[str, Any]) -> str:
    """The rule in the payload; rows from before it was there have it in the
    subject (``<artifact type>::<rule or namespace>::<file or test>``)."""
    parts = subject.split("::")
    return str(payload.get("rule") or (parts[1] if len(parts) > 1 else subject))
