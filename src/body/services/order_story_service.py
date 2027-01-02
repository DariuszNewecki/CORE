# src/body/services/order_story_service.py
"""Reads what the story of an order is told from (``order_story``). Read-only."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from body.services.blackboard_service.blackboard_query_service import (
    BlackboardQueryService,
)
from body.services.consequence_log_service import ConsequenceLogService
from body.services.order_story import (
    ReleaseCheck,
    commit_to_look_for,
    is_order,
    order_parts,
    order_summary,
    tell_order_story,
)
from body.services.worker_registry_service import WorkerRegistryService
from shared.infrastructure.code_identity import (
    read_release_identity,
    release_metadata_path,
)
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger


if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from shared.infrastructure.git_service import GitService

logger = getLogger(__name__)

# ``goal\_run.`` with the underscore escaped: the prefix index then serves exactly
# these rows. The outcome is cut to what the list shows; it can hold a patch.
_LIST_SQL = text(
    r"""
    WITH runs AS (
        SELECT split_part(subject, '.', 2) AS run_id,
               split_part(subject, '.', 3) AS part,
               worker_uuid, payload, created_at
        FROM core.blackboard_entries
        WHERE subject LIKE 'goal\_run.%'
          AND split_part(subject, '.', 3) IN
              ('start', 'advice', 'governor_answer', 'outcome')
          AND split_part(subject, '.', 4) = ''
    ), told AS (
        SELECT run_id,
               min(created_at) AS first_entry_at,
               max(created_at) AS last_entry_at,
               min(created_at) FILTER (WHERE part = 'advice'
                   AND payload->'facts' IS NOT NULL) AS asked_at,
               (array_agg(worker_uuid::text) FILTER (WHERE part = 'advice'))[1]
                   AS worker_uuid,
               bool_or(part = 'governor_answer') AS answered,
               bool_or(part = 'advice')
                   OR bool_or(part = 'outcome'
                              AND payload->>'mode' = 'create_proposal_only')
                   AS is_order,
               (array_agg(payload->>'goal') FILTER (WHERE part = 'start'))[1]
                   AS goal,
               (array_agg(payload->>'started_at') FILTER (WHERE part = 'start'))[1]
                   AS started_at,
               (array_agg(
                   jsonb_build_object(
                       'ok', payload->'ok',
                       'outcome', payload->'outcome',
                       'instrument_result', payload->'instrument_result',
                       'reason', payload->'reason',
                       'proposal_id', payload->'proposal_id',
                       'ai_cost', payload->'ai_cost'
                   ) ORDER BY created_at DESC
               ) FILTER (WHERE part = 'outcome'))[1] AS outcome
        FROM runs
        GROUP BY run_id
    ), orders AS (
        SELECT * FROM told
        WHERE is_order
        ORDER BY first_entry_at DESC, run_id
        LIMIT :limit
    )
    SELECT o.run_id, o.goal, o.started_at, o.outcome, ap.status,
           o.asked_at, o.answered, o.worker_uuid,
           EXISTS (
               SELECT 1 FROM told other
               WHERE other.run_id <> o.run_id
                 AND (other.outcome IS NULL OR other.last_entry_at > o.asked_at)
           ) AS other_runs
    FROM orders o
    LEFT JOIN core.autonomous_proposals ap
           ON ap.proposal_id = o.outcome->>'proposal_id'
    ORDER BY o.first_entry_at DESC, o.run_id
    """
)


# ID: 80a48e89-b529-4b80-8ace-7b042c86ef64
class OrderStoryService:
    """Lists CORE's orders and tells the story of one."""

    # ID: cd25720e-bfb3-4eb0-bdef-f99cd0e2f829
    async def list_orders(
        self, limit: int, session: AsyncSession
    ) -> list[dict[str, Any]]:
        """The newest *limit* orders, in one query."""
        rows = (await session.execute(_LIST_SQL, {"limit": limit})).fetchall()
        return [
            order_summary(
                run_id=row.run_id,
                order=row.goal,
                started_at=row.started_at,
                outcome=row.outcome,
                proposal_status=row.status,
            )
            for row in rows
        ]

    # ID: 57c7bdc4-926d-4f46-ab39-fa1274b96b57
    async def list_waiting(self, session: AsyncSession) -> list[dict[str, Any]]:
        """The orders that wait for the governor's go or no.

        CORE asked, and neither an answer nor an outcome is recorded. Such an
        order waits or it stopped. All orders share one worker and its lease: an
        old lease proves that the order stopped, so it is left out. A fresh one
        proves that it waits (``certain``) only when no other run can have
        renewed it: none is without an outcome, and none did anything since.
        """
        rows = (await session.execute(_LIST_SQL, {"limit": None})).fetchall()
        asked = [
            row for row in rows if row.asked_at and not row.answered and not row.outcome
        ]
        if not asked:
            return []
        threshold = load_operational_config().health.worker_alive_threshold_sec
        workers = await WorkerRegistryService().fetch_alive_workers(threshold)
        alive = {str(worker["worker_uuid"]) for worker in workers}
        return [
            {
                "run_id": row.run_id,
                "order": row.goal,
                "asked_at": row.asked_at.isoformat(),
                "certain": not row.other_runs,
            }
            for row in asked
            if row.worker_uuid in alive
        ]

    # ID: b925666c-ddb9-4301-b893-d5a2bc12e25a
    async def get_story(
        self, run_id: str, session: AsyncSession, git: GitService | None
    ) -> dict[str, Any] | None:
        """The story of one order, or None when *run_id* is not an order.

        *git* is CORE's own clone, where its commit is looked up."""
        entries = await BlackboardQueryService().fetch_entries_by_run_id(
            run_id, by_subject_only=True
        )
        parts = order_parts(run_id, entries)
        if not is_order(parts):
            return None
        chain = None
        if proposal_id := (parts.get("outcome") or {}).get("proposal_id"):
            chain = await ConsequenceLogService().get_chain_for_proposal(
                proposal_id, session, with_findings=False
            )
        release = None
        if commit := commit_to_look_for(chain):
            # Git is a subprocess: it must not hold up the other requests.
            release = await asyncio.to_thread(check_running_release, git, commit)
        return tell_order_story(run_id, entries, chain, release)


# ID: 113afc50-cbf2-4981-821e-f8792085a1a7
def check_running_release(git: GitService | None, commit: str) -> ReleaseCheck:
    """Whether *commit* is in the release this process runs from."""
    metadata = release_metadata_path()
    if not metadata.exists():
        return ReleaseCheck(
            "unknown",
            None,
            "This installation is not a deployed release, so CORE cannot tell which "
            "commit it runs.",
        )
    try:
        release = read_release_identity(metadata).split(":")[1]
    except ValueError as exc:
        return ReleaseCheck("unknown", None, f"The release cannot be read: {exc}")
    if git is None:
        return ReleaseCheck("unknown", release, "CORE has no git repository here.")
    try:
        contained = git.is_ancestor(commit, release)
    except Exception as exc:
        logger.warning("order story: %s not compared with the release", commit)
        return ReleaseCheck(
            "unknown",
            release,
            f"CORE's clone could not compare the commit with the release: {exc}".strip(),
        )
    if contained:
        return ReleaseCheck("yes", release, "The running release contains this commit.")
    return ReleaseCheck(
        "no",
        release,
        "The running release does not contain this commit. This says nothing about "
        "other copies of the change.",
    )
