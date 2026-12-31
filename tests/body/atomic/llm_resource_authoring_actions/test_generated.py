from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.llm_resource_authoring_actions import action_author_llm_resource
from body.infrastructure.repositories.llm_resource_repository import (
    LlmResourceValidationError,
)
from shared.governance_token import authorize_execution
from shared.infrastructure.intent.capability_taxonomy import CapabilityTaxonomyError


# ID: c94e7cc0-6458-48f9-b8d9-85ac56a8a3d6
def test_action_author_llm_resource():

    ctx = MagicMock()
    canonical = frozenset({"cap.a", "cap.b"})
    valid_def = {"name": "res-1", "capabilities": ["cap.a"]}

    # 1. Missing definition -> early return
    with patch(
        "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
        return_value=canonical,
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(ctx, write=False, definition=None)
            )
        assert res.ok is False
        assert res.data["error"] == "definition is required"
        assert res.action_id == "author.llm_resource"

    # 2. Taxonomy unreadable -> closed failure with reason
    with patch(
        "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
        side_effect=CapabilityTaxonomyError("taxonomy boom"),
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(ctx, write=True, definition=valid_def)
            )
        assert res.ok is False
        assert res.data["reason"] == "capability_taxonomy_unreadable"
        assert "taxonomy boom" in res.data["error"]

    # 3. Validation violations with write=False -> dry run reporting violations
    with (
        patch(
            "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
            return_value=canonical,
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.validate_llm_resource_definition",
            return_value=["bad capability"],
        ),
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(ctx, write=False, definition=valid_def)
            )
        assert res.ok is False
        assert res.data["valid"] is False
        assert res.data["violations"] == ["bad capability"]
        assert res.data["name"] == "res-1"
        assert res.data["dry_run"] is True

    # 4. Validation violations with write=True -> no persistence attempted
    with (
        patch(
            "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
            return_value=canonical,
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.validate_llm_resource_definition",
            return_value=["bad capability"],
        ) as mock_validate,
        patch(
            "body.atomic.llm_resource_authoring_actions.LlmResourceRepository",
        ) as mock_repo_cls,
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(ctx, write=True, definition=valid_def)
            )
        assert res.ok is False
        assert res.data["valid"] is False
        assert res.data["dry_run"] is False
        assert res.data["violations"] == ["bad capability"]
        mock_repo_cls.open.assert_not_called()
        mock_validate.assert_called_once_with(valid_def, canonical)

    # 5. Happy path validate-only (write=False) with no violations -> ok
    with (
        patch(
            "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
            return_value=canonical,
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.validate_llm_resource_definition",
            return_value=[],
        ),
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(ctx, write=False, definition=valid_def)
            )
        assert res.ok is True
        assert res.data["valid"] is True
        assert res.data["dry_run"] is True

    # 5b. Happy path write=True -> persists and returns serialized resource
    resource_obj = MagicMock(name="resource")
    upsert_mock = AsyncMock(return_value=resource_obj)

    @asynccontextmanager
    async def _open_repo():
        repo = MagicMock()
        repo.upsert = upsert_mock
        yield repo

    mock_repo_cls = MagicMock()
    mock_repo_cls.open.side_effect = _open_repo

    with (
        patch(
            "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
            return_value=canonical,
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.validate_llm_resource_definition",
            return_value=[],
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.LlmResourceRepository",
            mock_repo_cls,
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions._serialize",
            return_value={"serialized": True},
        ) as mock_serialize,
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(ctx, write=True, definition=valid_def)
            )
        assert res.ok is True
        assert res.data["valid"] is True
        assert res.data["dry_run"] is False
        assert res.data["resource"] == {"serialized": True}
        upsert_mock.assert_awaited_once_with(valid_def)
        mock_serialize.assert_called_once_with(resource_obj)

    # 6. Race: LlmResourceValidationError raised inside upsert -> fails closed
    @asynccontextmanager
    async def _open_repo_validation_error():
        repo = MagicMock()
        repo.upsert = AsyncMock(
            side_effect=LlmResourceValidationError("changed mid-request")
        )
        yield repo

    mock_repo_cls_val = MagicMock()
    mock_repo_cls_val.open.side_effect = _open_repo_validation_error

    with (
        patch(
            "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
            return_value=canonical,
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.validate_llm_resource_definition",
            return_value=[],
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.LlmResourceRepository",
            mock_repo_cls_val,
        ),
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(ctx, write=True, definition=valid_def)
            )
        assert res.ok is False
        assert res.data["reason"] == "validation_failed"
        assert "changed mid-request" in res.data["error"]

    # 7. Generic exception during persist -> captured with error_type
    @asynccontextmanager
    async def _open_repo_generic_error():
        repo = MagicMock()
        repo.upsert = AsyncMock(side_effect=RuntimeError("db down"))
        yield repo

    mock_repo_cls_gen = MagicMock()
    mock_repo_cls_gen.open.side_effect = _open_repo_generic_error

    with (
        patch(
            "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
            return_value=canonical,
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.validate_llm_resource_definition",
            return_value=[],
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.LlmResourceRepository",
            mock_repo_cls_gen,
        ),
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(ctx, write=True, definition=valid_def)
            )
        assert res.ok is False
        assert res.data["error"] == "db down"
        assert res.data["error_type"] == "RuntimeError"

    # 8. Missing name still passes through gracefully
    with (
        patch(
            "body.atomic.llm_resource_authoring_actions.load_capability_taxonomy",
            return_value=canonical,
        ),
        patch(
            "body.atomic.llm_resource_authoring_actions.validate_llm_resource_definition",
            return_value=[],
        ),
    ):
        with authorize_execution("author.llm_resource"):
            res = asyncio.run(
                action_author_llm_resource(
                    ctx, write=False, definition={"capabilities": ["cap.a"]}
                )
            )
        assert res.ok is True
        assert res.data["name"] is None
