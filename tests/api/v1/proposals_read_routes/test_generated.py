from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from api.v1.proposals_read_routes import (
    get_proposal,
    get_proposal_chain,
    list_proposals,
)


@pytest.mark.asyncio
# ID: 8c91b5f4-5fd3-49f7-9e8a-1410e4c7c15f
async def test_get_proposal():
    session = MagicMock()

    proposal = MagicMock()
    proposal.to_dict.return_value = {"id": "prop-1", "name": "test"}

    service = MagicMock()
    service.get = AsyncMock(return_value=proposal)

    with patch(
        "api.v1.proposals_read_routes.ProposalService", return_value=service
    ) as mock_service_cls:
        result = await get_proposal("prop-1", session=session)

    mock_service_cls.assert_called_once_with(session)
    service.get.assert_awaited_once_with("prop-1")
    proposal.to_dict.assert_called_once_with()
    assert result == {
        "id": "prop-1",
        "name": "test",
        "notice": None,
        "planner_reasons": [],
    }


# ID: aec2e524-d96d-4aeb-a440-bdc58d3482b4
def test_get_proposal_chain():
    proposal_id = "prop-123"
    expected_chain = {"proposal_id": proposal_id, "steps": [{"step": 1}, {"step": 2}]}

    svc = MagicMock()
    svc.get_chain_for_proposal = AsyncMock(return_value=expected_chain)

    session = MagicMock()

    result = asyncio.run(get_proposal_chain(proposal_id, svc, session))

    assert result == expected_chain
    svc.get_chain_for_proposal.assert_awaited_once_with(proposal_id, session)


@pytest.mark.asyncio
# ID: 8f601ac6-65af-4d36-8055-8507376c3e80
async def test_list_proposals():
    fake_proposal = MagicMock()
    fake_proposal.to_dict.return_value = {"id": "p1", "status": "pending"}

    service_mock = MagicMock()
    service_mock.list_pending_approval_paginated = AsyncMock(
        return_value=([fake_proposal], True, "cursor-1")
    )
    service_mock.submitted_changes_failed_since = AsyncMock(return_value=[])

    with patch(
        "api.v1.proposals_read_routes.ProposalService", return_value=service_mock
    ) as service_cls:
        result = await list_proposals(
            status=None, limit=50, after=None, session=MagicMock()
        )

    service_cls.assert_called_once()
    service_mock.list_pending_approval_paginated.assert_awaited_once_with(
        limit=50, after_cursor=None
    )
    assert result == {
        "count": 1,
        "has_more": True,
        "next_cursor": "cursor-1",
        "proposals": [{"id": "p1", "status": "pending"}],
        "notices": [],
    }
