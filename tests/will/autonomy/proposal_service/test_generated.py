from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from will.autonomy.proposal_service import ProposalService


# ID: fe47edd9-b729-4c8b-ac25-9ddfc01f934f
async def test_ProposalService_reject():
    session = MagicMock()
    proposal_id = "prop-123"
    reason = "not good"

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as mock_repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager") as mock_sm_cls,
        patch(
            "will.autonomy.proposal_service.revive_findings_for_rejected_proposal",
            new_callable=AsyncMock,
        ) as mock_revive,
    ):
        mock_state_manager = MagicMock()
        mock_state_manager.reject = AsyncMock()
        mock_sm_cls.return_value = mock_state_manager

        mock_repository = MagicMock()
        mock_proposal = MagicMock()
        mock_proposal.constitutional_constraints = {"proposal_origin": "autonomous"}
        mock_repository.get = AsyncMock(return_value=mock_proposal)
        mock_repo_cls.return_value = mock_repository

        mock_revive.return_value = {"revived_count": 3}

        service = ProposalService(session)
        result = await service.reject(proposal_id, reason)

        mock_state_manager.reject.assert_awaited_once_with(proposal_id, reason)
        mock_repository.get.assert_awaited_once_with(proposal_id)
        mock_revive.assert_awaited_once_with(
            proposal_id,
            reason,
            {"proposal_origin": "autonomous"},
        )
        assert result == 3


# ID: cdcc3718-c9ae-4fba-9eb5-83d83a7e4bc4
async def test_ProposalService_approve():
    mock_session = MagicMock()
    mock_session.commit = AsyncMock()

    with (
        patch("will.autonomy.proposal_service.ProposalRepository", MagicMock()),
        patch(
            "will.autonomy.proposal_service.ProposalStateManager", MagicMock()
        ) as mock_state_manager_cls,
    ):
        mock_state_manager = mock_state_manager_cls.return_value
        mock_state_manager.approve = AsyncMock()

        service = ProposalService(mock_session)

        await service.approve(
            proposal_id="prop-123",
            approved_by="alice",
            approval_authority="human",
            approved_by_original="bob",
        )

    mock_state_manager.approve.assert_awaited_once_with(
        "prop-123",
        "alice",
        "human",
        approved_by_original="bob",
    )
    mock_session.commit.assert_awaited_once()


# ID: c8f5dea5-dc7e-4ee1-a32a-601971153aee
async def test_ProposalService_mark_failed() -> None:
    mock_session = MagicMock()
    mock_state_manager = MagicMock()
    mock_state_manager.mark_failed = AsyncMock(return_value=None)

    with (
        patch(
            "will.autonomy.proposal_service.ProposalStateManager",
            return_value=mock_state_manager,
        ),
        patch(
            "will.autonomy.proposal_service.ProposalRepository",
        ),
    ):
        service = ProposalService(mock_session)

        await service.mark_failed("proposal-123", "boom")

    mock_state_manager.mark_failed.assert_awaited_once_with("proposal-123", "boom")


# ID: 479a0ae8-c399-42e4-ab3a-6efa117ef381
async def test_ProposalService_mark_completed():
    session = MagicMock()
    with (
        patch("will.autonomy.proposal_service.ProposalRepository"),
        patch(
            "will.autonomy.proposal_service.ProposalStateManager"
        ) as MockStateManager,
    ):
        mock_state_manager = MagicMock()
        mock_state_manager.mark_completed = AsyncMock(return_value=None)
        MockStateManager.return_value = mock_state_manager

        service = ProposalService(session)

        await service.mark_completed("proposal-123")

        mock_state_manager.mark_completed.assert_awaited_once_with("proposal-123")


from types import SimpleNamespace


# ID: 73aa3ded-e729-476e-adcc-a9630ff60640
async def test_ProposalService_list_pending_approval_paginated():
    session = MagicMock()

    ready_proposal = SimpleNamespace(
        id=1,
        validation_results={"pre_approval_run": True},
    )
    not_ready_proposal = SimpleNamespace(
        id=2,
        validation_results={"pre_approval_run": False},
    )
    no_results_proposal = SimpleNamespace(id=3, validation_results=None)

    service = ProposalService(session)

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as mock_repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager"),
    ):
        mock_repo = MagicMock()
        mock_repo.list_by_status_paginated = AsyncMock(
            return_value=(
                [ready_proposal, not_ready_proposal, no_results_proposal],
                True,
                "cursor-123",
            )
        )
        mock_repo_cls.return_value = mock_repo

        service = ProposalService(session)

        proposals, has_more, cursor = await service.list_pending_approval_paginated(
            limit=10, after_cursor="cursor-000"
        )

    assert proposals == [ready_proposal]
    assert has_more is True
    assert cursor == "cursor-123"
    mock_repo.list_by_status_paginated.assert_awaited_once()


# ID: 9aa76e85-1061-467d-8f88-7a7addb150d1
async def test_ProposalService_create():
    session = MagicMock()

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as mock_repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager"),
    ):
        mock_repository = MagicMock()
        mock_repository.create = AsyncMock(return_value="proposal-123")
        mock_repo_cls.return_value = mock_repository

        service = ProposalService(session)

        proposal = MagicMock()

        result = await service.create(proposal)

    assert result == "proposal-123"
    mock_repository.create.assert_awaited_once_with(proposal)


import pytest


@pytest.mark.asyncio
# ID: 84caee6c-1662-4c1c-90c0-7d8a0e156019
async def test_ProposalService_open():
    mock_session = MagicMock()

    mock_session_cm = MagicMock()
    mock_session_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_cm.__aexit__ = AsyncMock(return_value=None)

    mock_registry = MagicMock()
    mock_registry.session.return_value = mock_session_cm

    with (
        patch(
            "will.autonomy.proposal_service.service_registry",
            mock_registry,
        ),
        patch(
            "will.autonomy.proposal_service.ProposalRepository",
        ) as mock_repo_cls,
        patch(
            "will.autonomy.proposal_service.ProposalStateManager",
        ) as mock_state_cls,
    ):
        async with ProposalService.open() as service:
            assert isinstance(service, ProposalService)
            assert service._session is mock_session
            assert service._repository is mock_repo_cls.return_value
            assert service._state_manager is mock_state_cls.return_value

        mock_registry.session.assert_called_once()
        mock_repo_cls.assert_called_once_with(mock_session)
        mock_state_cls.assert_called_once_with(mock_session)
        mock_session_cm.__aenter__.assert_awaited_once()
        mock_session_cm.__aexit__.assert_awaited_once()


# ID: c3a90bf4-a215-4854-965c-ce4d3a9d86cb
async def test_ProposalService():
    session = MagicMock()
    service = ProposalService(session)

    proposal = MagicMock()
    proposal.constitutional_constraints = {"proposal_origin": "autonomous"}

    service._repository = MagicMock()
    service._repository.create = AsyncMock(return_value="prop-123")
    service._repository.get = AsyncMock(return_value=proposal)
    service._state_manager = MagicMock()
    service._state_manager.mark_completed = AsyncMock()
    service._state_manager.approve = AsyncMock()
    service._state_manager.reject = AsyncMock()
    session.commit = AsyncMock()

    assert await service.create(proposal) == "prop-123"
    service._repository.create.assert_awaited_once_with(proposal)

    assert await service.get("prop-123") is proposal
    service._repository.get.assert_awaited_once_with("prop-123")

    await service.mark_completed("prop-123")
    service._state_manager.mark_completed.assert_awaited_once_with("prop-123")

    await service.approve("prop-123", "alice", "human")
    service._state_manager.approve.assert_awaited_once_with(
        "prop-123", "alice", "human", approved_by_original=None
    )
    session.commit.assert_awaited_once()

    with patch(
        "will.autonomy.proposal_service.revive_findings_for_rejected_proposal",
        new=AsyncMock(return_value={"revived_count": 2}),
    ) as mock_revive:
        revived = await service.reject("prop-123", "bad diff")

    assert revived == 2
    service._state_manager.reject.assert_awaited_once_with("prop-123", "bad diff")
    mock_revive.assert_awaited_once_with(
        "prop-123", "bad diff", {"proposal_origin": "autonomous"}
    )


from will.autonomy.proposal_service import revive_findings_for_rejected_proposal


# ID: b0bffc32-88c3-4ff3-b648-9ac7290182a6
async def test_revive_findings_for_rejected_proposal():
    mock_bb_service = MagicMock()
    expected = {"revived": 2}
    mock_bb_service.revive_ceremony_findings_for_rejected_proposal = AsyncMock(
        return_value=expected
    )

    with patch(
        "body.services.service_registry.service_registry.get_blackboard_service",
        new=AsyncMock(return_value=mock_bb_service),
    ):
        result = await revive_findings_for_rejected_proposal(
            proposal_id="prop-123",
            reason="not enough evidence",
            constitutional_constraints=None,
        )

    assert result == expected
    mock_bb_service.revive_ceremony_findings_for_rejected_proposal.assert_awaited_once_with(
        proposal_id="prop-123",
        reason="not enough evidence",
    )


# ID: f4cf3b6a-a485-4566-8a95-e34eae25f60c
async def test_ProposalService_list_by_status_paginated() -> None:
    mock_session = MagicMock()
    mock_status = MagicMock(name="status")

    expected_proposals = [MagicMock(name="proposal1"), MagicMock(name="proposal2")]
    expected_result = (expected_proposals, True, "cursor-abc")

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as mock_repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager"),
    ):
        mock_repo = MagicMock()
        mock_repo.list_by_status_paginated = AsyncMock(return_value=expected_result)
        mock_repo_cls.return_value = mock_repo

        service = ProposalService(mock_session)

        result = await service.list_by_status_paginated(
            mock_status, limit=25, after_cursor="prev-cursor"
        )

    assert result == expected_result
    mock_repo.list_by_status_paginated.assert_awaited_once_with(
        mock_status, 25, "prev-cursor"
    )


# ID: 2636b79f-13a9-42ca-a0fa-dd266038470b
async def test_ProposalService_list_by_status():
    session = MagicMock()

    expected = [MagicMock(), MagicMock()]

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as mock_repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager"),
    ):
        mock_repository = MagicMock()
        mock_repository.list_by_status = AsyncMock(return_value=expected)
        mock_repo_cls.return_value = mock_repository

        service = ProposalService(session)

        status = MagicMock()
        result = await service.list_by_status(status, limit=10)

        assert result == expected
        mock_repository.list_by_status.assert_awaited_once_with(status, 10)


import pytest


# ID: a4ed5836-5ce8-43f8-acb0-aad891af237d
async def test_ProposalService_update() -> None:
    session = MagicMock()
    proposal = MagicMock()

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager") as state_cls,
    ):
        repo = MagicMock()
        state_manager = MagicMock()
        repo_cls.return_value = repo
        state_cls.return_value = state_manager

        service = ProposalService(session)

        repo.update = AsyncMock(return_value=proposal)
        service.update = AsyncMock(return_value=proposal)

        result = await service.update(proposal)

    service.update.assert_awaited_once_with(proposal)
    assert result is proposal


# ID: 9bc4d6f3-3a93-46a4-8eae-089abc82645d
async def test_ProposalService_get() -> None:
    session = MagicMock()

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as mock_repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager"),
    ):
        mock_repo = MagicMock()
        expected = object()
        mock_repo.get = AsyncMock(return_value=expected)
        mock_repo_cls.return_value = mock_repo

        service = ProposalService(session)
        result = await service.get("prop-123")

    mock_repo.get.assert_awaited_once_with("prop-123")
    assert result is expected


import asyncio


# ID: 553de8f7-93e8-4847-af85-03090cb076a2
def test_create():
    session = MagicMock()
    proposal = MagicMock(name="proposal")

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager"),
    ):
        repo_instance = repo_cls.return_value
        repo_instance.create = AsyncMock(return_value="proposal-id-123")

        service = ProposalService(session)
        result = asyncio.run(service.create(proposal))

    assert result == "proposal-id-123"
    repo_instance.create.assert_awaited_once_with(proposal)


# ID: 045492a8-483d-49b9-918d-3c9fa264018c
async def test_revive_findings_for_rejected_proposal_patch_unique() -> None:
    mock_bb_service = AsyncMock()
    mock_bb_service.revive_ceremony_findings_for_rejected_proposal = AsyncMock(
        return_value={"revived": ["f1", "f2"]}
    )

    with (
        patch(
            "body.services.service_registry.service_registry.get_blackboard_service",
            new=AsyncMock(return_value=mock_bb_service),
        ),
        patch(
            "will.autonomy.proposal_service.proposal_lineage",
            new=MagicMock(return_value="standard"),
        ),
    ):
        result = await revive_findings_for_rejected_proposal(
            proposal_id="prop-456",
            reason="not aligned",
            constitutional_constraints=None,
        )

    assert result == {"revived": ["f1", "f2"]}
    mock_bb_service.revive_ceremony_findings_for_rejected_proposal.assert_awaited_once_with(
        proposal_id="prop-456",
        reason="not aligned",
    )


import pytest


@pytest.mark.asyncio
# ID: ad8d7604-8309-42cf-9400-799524c82e84
async def test_ProposalService_reject_finding_wrong():
    from will.autonomy.proposal_service import ProposalService

    session = MagicMock()
    service = ProposalService(session)

    # Mock the internal state manager (constructor-created attribute)
    service._state_manager = MagicMock()
    service._state_manager.reject = AsyncMock(return_value=None)

    bb_service = MagicMock()
    bb_service.suppress_findings_for_rejected_proposal = AsyncMock(
        return_value=["finding-1", "finding-2"]
    )

    with patch(
        "body.services.service_registry.service_registry.get_blackboard_service",
        new=AsyncMock(return_value=bb_service),
    ):
        suppressed = await service.reject_finding_wrong(
            "prop-123",
            "not a problem",
            resolved_by="user-a",
            resolution_authority="governor",
            resolved_by_original="user-b",
        )

    service._state_manager.reject.assert_awaited_once_with("prop-123", "not a problem")
    bb_service.suppress_findings_for_rejected_proposal.assert_awaited_once_with(
        proposal_id="prop-123",
        reason="not a problem",
        resolved_by="user-a",
        resolution_authority="governor",
        resolved_by_original="user-b",
    )
    assert suppressed == ["finding-1", "finding-2"]


from datetime import UTC, datetime


# ID: 8c9aae03-574c-4904-8b06-efd158ca3020
async def test_ProposalService_submitted_changes_failed_since():
    session = MagicMock()
    since = datetime(2024, 1, 1, tzinfo=UTC)
    expected = [MagicMock(name="proposal_1"), MagicMock(name="proposal_2")]

    with (
        patch("will.autonomy.proposal_service.ProposalRepository") as mock_repo_cls,
        patch("will.autonomy.proposal_service.ProposalStateManager"),
    ):
        mock_repo = mock_repo_cls.return_value
        mock_repo.submitted_changes_failed_since = AsyncMock(return_value=expected)

        service = ProposalService(session)
        result = await service.submitted_changes_failed_since(since)

    assert result == expected
    mock_repo.submitted_changes_failed_since.assert_awaited_once_with(since)
