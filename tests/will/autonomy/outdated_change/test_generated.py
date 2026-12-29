from __future__ import annotations

from will.autonomy.outdated_change import outdated_message


# ID: 258224de-1e51-4583-9ef9-86df9dfc4967
def test_outdated_message():
    validated_sha = "abcdef1234567890"
    current_sha = "1234567890abcdef"

    result = outdated_message(validated_sha, current_sha)

    assert result == (
        "This change can no longer run: it was checked on commit "
        "abcdef12, and another commit landed since (now at "
        "12345678). What to do next: have the change checked again on "
        "the current code and submitted as a new proposal, then approve that one."
    )
    assert validated_sha[:8] in result
    assert current_sha[:8] in result


from unittest.mock import patch

from will.autonomy.outdated_change import failed_outdated


# ID: e7e4b70d-53db-4842-9f42-0749f89348f2
def test_failed_outdated():
    with patch(
        "will.autonomy.outdated_change.outdated_message", return_value="outdated!"
    ) as mock_msg:
        results = {
            "task1": {
                "ok": False,
                "data": {"validated_sha": "abc123", "executing_sha": "def456"},
            }
        }
        # BASE_SHA_PARAMETER may be "validated_sha" or something else; patch accordingly
        from will.autonomy.outdated_change import BASE_SHA_PARAMETER

        results = {
            "task1": {
                "ok": False,
                "data": {BASE_SHA_PARAMETER: "abc123", "executing_sha": "def456"},
            }
        }
        assert failed_outdated(results) == "outdated!"
        mock_msg.assert_called_once_with("abc123", "def456")


from unittest.mock import MagicMock

from will.autonomy.outdated_change import proposal_notice


# ID: 7b40bbec-506b-4e3b-8dea-824658345c2c
def test_proposal_notice():
    import will.autonomy.outdated_change as oc

    action = MagicMock()
    action.parameters = {oc.BASE_SHA_PARAMETER: "oldsha"}
    proposal = MagicMock()
    proposal.status = oc.ProposalStatus.PENDING
    proposal.actions = [action]

    with (
        patch.object(oc, "GitService") as mock_git_cls,
        patch.object(oc, "BootstrapRegistry") as mock_registry,
        patch.object(
            oc, "outdated_message", return_value="outdated message"
        ) as mock_msg,
    ):
        mock_registry.get_repo_path.return_value = "/tmp/repo"
        mock_git_cls.return_value.get_current_commit.return_value = "newsha"

        result = proposal_notice(proposal)

        assert result == "outdated message"
        mock_msg.assert_called_once_with("oldsha", "newsha")


from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from will.autonomy.outdated_change import recently_failed


UTC = UTC


@pytest.mark.asyncio
# ID: 3032e733-7a37-4d18-a805-430938b7456e
async def test_recently_failed():
    expected = [object(), object()]
    service = AsyncMock()
    service.submitted_changes_failed_since = AsyncMock(return_value=expected)

    before = datetime.now(UTC) - timedelta(hours=72)
    result = await recently_failed(service)
    after = datetime.now(UTC) - timedelta(hours=72)

    assert result is expected
    service.submitted_changes_failed_since.assert_awaited_once()
    called_since = service.submitted_changes_failed_since.await_args.args[0]
    assert before <= called_since <= after
