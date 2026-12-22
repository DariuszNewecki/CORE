"""#1609: the governor's approved proposals go first, oldest first in each group."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from will.autonomy.proposal_repository import ProposalRepository


pytestmark = [pytest.mark.integration]

_TESTS = "flow.build_test_for_symbol"
_INSERT = text(
    """
    INSERT INTO core.autonomous_proposals
        (proposal_id, goal, status, actions, approval_authority, created_at)
    VALUES (:pid, 'test', :status,
        jsonb_build_array(jsonb_build_object(
            'order', 0, 'flow_id', CAST(:flow AS text), 'action_id', CAST(:action AS text),
            'parameters', '{}'::jsonb)),
        :authority, now() - make_interval(mins => :age))
    """
)


async def _add(
    session: AsyncSession, pid: str, authority: str, age: int, **kw: str | None
) -> None:
    row = {"status": "approved", "flow": None, "action": "fix.format"} | kw
    await session.execute(
        _INSERT, {"pid": pid, "authority": authority, "age": age, **row}
    )


async def test_the_order_and_the_paused_flow(db_session: AsyncSession) -> None:
    governor, auto = "principal.governor", "risk_classification.safe_auto_approval"
    await _add(db_session, "auto-new", auto, 1)
    await _add(db_session, "gov-new", governor, 2)
    await _add(db_session, "auto-test-oldest", auto, 90, flow=_TESTS, action=None)
    await _add(db_session, "gov-old", governor, 30)
    await _add(db_session, "auto-old", auto, 60)
    await _add(db_session, "gov-done", governor, 99, status="rejected")
    await db_session.commit()
    repo = ProposalRepository(db_session)

    queue = [p.proposal_id for p in await repo.execution_queue(10)]
    assert queue == ["gov-old", "gov-new", "auto-test-oldest", "auto-old", "auto-new"]
    assert [p.proposal_id for p in await repo.execution_queue(1)] == ["gov-old"]

    without = [p.proposal_id for p in await repo.execution_queue(10, _TESTS)]
    assert without == ["gov-old", "gov-new", "auto-old", "auto-new"]
