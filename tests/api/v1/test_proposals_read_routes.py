# tests/api/v1/test_proposals_read_routes.py

"""Unit tests for proposals_read_routes: list, fetch one, planner reasons."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from api.v1.proposals_read_routes import get_proposal, list_proposals
from will.autonomy.proposal import ProposalStatus


def _mock_session():
    session = AsyncMock()
    session.commit = AsyncMock()
    return session


def _stub_proposal(proposal_id: str | None = None) -> MagicMock:
    p = MagicMock()
    p.to_dict.return_value = {
        "proposal_id": proposal_id or str(uuid4()),
        "goal": "fix imports",
        "status": "awaiting_approval",
    }
    return p


async def test_list_proposals_default_returns_pending_approval():
    """No status filter delegates to list_pending_approval_paginated."""
    proposals = [_stub_proposal()]
    session = _mock_session()
    with patch("api.v1.proposals_read_routes.ProposalService") as mock_svc_cls:
        mock_svc = AsyncMock()
        mock_svc.list_pending_approval_paginated = AsyncMock(
            return_value=(proposals, False, None)
        )
        mock_svc_cls.return_value = mock_svc

        out = await list_proposals(status=None, limit=50, after=None, session=session)

    assert out["count"] == 1
    assert out["has_more"] is False
    assert out["next_cursor"] is None
    mock_svc.list_pending_approval_paginated.assert_awaited_once()


async def test_list_proposals_valid_status_delegates_to_list_by_status():
    """Valid status string delegates to list_by_status_paginated."""
    proposals = [_stub_proposal()]
    session = _mock_session()
    with patch("api.v1.proposals_read_routes.ProposalService") as mock_svc_cls:
        mock_svc = AsyncMock()
        mock_svc.list_by_status_paginated = AsyncMock(
            return_value=(proposals, False, None)
        )
        mock_svc_cls.return_value = mock_svc

        out = await list_proposals(
            status=ProposalStatus.APPROVED.value,
            limit=50,
            after=None,
            session=session,
        )

    assert out["count"] == 1
    mock_svc.list_by_status_paginated.assert_awaited_once()


async def test_list_proposals_invalid_status_raises_400():
    """Unknown status string raises HTTPException(400) with the bad value in detail."""
    session = _mock_session()
    with pytest.raises(HTTPException) as exc:
        await list_proposals(
            status="not_a_real_status", limit=50, after=None, session=session
        )
    assert exc.value.status_code == 400
    assert "not_a_real_status" in exc.value.detail


async def test_list_proposals_pagination_cursor_forwarded():
    """after cursor is forwarded to the service call."""
    session = _mock_session()
    with patch("api.v1.proposals_read_routes.ProposalService") as mock_svc_cls:
        mock_svc = AsyncMock()
        mock_svc.list_pending_approval_paginated = AsyncMock(
            return_value=([], False, None)
        )
        mock_svc_cls.return_value = mock_svc

        await list_proposals(status=None, limit=10, after="cursor-xyz", session=session)

    _, call_kwargs = mock_svc.list_pending_approval_paginated.call_args
    assert call_kwargs.get("after_cursor") == "cursor-xyz"


async def test_get_proposal_returns_proposal_dict():
    """Found proposal returns its to_dict() shape."""
    pid = str(uuid4())
    proposal = _stub_proposal(pid)
    session = _mock_session()
    with patch("api.v1.proposals_read_routes.ProposalService") as mock_svc_cls:
        mock_svc = AsyncMock()
        mock_svc.get = AsyncMock(return_value=proposal)
        mock_svc_cls.return_value = mock_svc

        out = await get_proposal(proposal_id=pid, session=session)

    assert out["proposal_id"] == pid


async def test_get_proposal_carries_the_planners_reasons():
    reasons = [{"index": 1, "rationale": "because"}]
    with (
        patch("api.v1.proposals_read_routes.ProposalService") as svc,
        patch(
            "api.v1.proposals_read_routes.planner_reasons",
            AsyncMock(return_value=reasons),
        ),
    ):
        svc.return_value.get = AsyncMock(return_value=_stub_proposal())
        out = await get_proposal(proposal_id="p", session=_mock_session())

    assert out["planner_reasons"] == reasons


async def test_get_proposal_not_found_raises_404():
    """Unknown proposal_id raises HTTPException(404)."""
    session = _mock_session()
    with patch("api.v1.proposals_read_routes.ProposalService") as mock_svc_cls:
        mock_svc = AsyncMock()
        mock_svc.get = AsyncMock(return_value=None)
        mock_svc_cls.return_value = mock_svc

        with pytest.raises(HTTPException) as exc:
            await get_proposal(proposal_id="nonexistent-id", session=session)

    assert exc.value.status_code == 404
    assert "nonexistent-id" in exc.value.detail


async def test_list_proposals_names_a_change_that_failed_for_that_reason():
    """The plain list shows what waits; an approved change that failed is named."""
    failed = _stub_proposal()
    with (
        patch("api.v1.proposals_read_routes.ProposalService") as mock_svc_cls,
        patch(
            "api.v1.proposals_read_routes.list_notices",
            side_effect=lambda ps: [len(ps)],
        ),
    ):
        service = AsyncMock()
        service.list_pending_approval_paginated.return_value = ([], False, None)
        service.submitted_changes_failed_since.return_value = [failed]
        mock_svc_cls.return_value = service
        out = await list_proposals(
            status=None, limit=50, after=None, session=_mock_session()
        )
    assert (out["count"], out["notices"]) == (0, [1])
