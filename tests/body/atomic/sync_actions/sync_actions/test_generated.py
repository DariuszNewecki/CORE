from __future__ import annotations


# ID: 44d46df3-6ef8-4fdb-820f-910172af4dca
def test_action_sync_database():
    import asyncio
    from unittest.mock import AsyncMock, MagicMock, patch

    from body.atomic.sync_actions.sync_actions import action_sync_database
    from shared.action_types import ActionResult
    from shared.context import CoreContext
    from shared.governance_token import authorize_execution

    ctx = MagicMock(spec=CoreContext)

    # Case 1: write=False -> early return dry_run
    with authorize_execution("sync.db"):
        result = asyncio.run(action_sync_database(ctx, write=False))

    assert isinstance(result, ActionResult)
    assert result.action_id == "sync.db"
    assert result.ok is True
    assert result.data == {
        "symbols_synced": 0,
        "relationships_created": 0,
        "dry_run": True,
    }
    assert result.duration_sec >= 0

    # Case 2: write=True -> session + run_sync_with_db happy path
    session = MagicMock()
    begin_cm = MagicMock()
    begin_cm.__aenter__ = AsyncMock(return_value=None)
    begin_cm.__aexit__ = AsyncMock(return_value=False)
    session.begin = MagicMock(return_value=begin_cm)

    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=session)
    session_cm.__aexit__ = AsyncMock(return_value=False)

    sync_result = MagicMock()
    sync_result.data = {
        "scanned": 12,
        "inserted": 4,
        "updated": 5,
        "deleted": 3,
    }

    with (
        patch(
            "body.atomic.sync_actions.sync_actions.get_session",
            MagicMock(return_value=session_cm),
        ),
        patch(
            "body.atomic.sync_actions.sync_actions.run_sync_with_db",
            AsyncMock(return_value=sync_result),
        ) as mock_run_sync,
    ):
        with authorize_execution("sync.db"):
            result = asyncio.run(action_sync_database(ctx, write=True))

    mock_run_sync.assert_awaited_once_with(session)
    assert result.action_id == "sync.db"
    assert result.ok is True
    assert result.data == {
        "symbols_synced": 12,
        "inserted": 4,
        "updated": 5,
        "deleted": 3,
        "dry_run": False,
    }
    assert result.duration_sec >= 0

    # Case 3: write=True and run_sync_with_db raises -> error ActionResult
    boom = RuntimeError("db exploded")

    with (
        patch(
            "body.atomic.sync_actions.sync_actions.get_session",
            MagicMock(return_value=session_cm),
        ),
        patch(
            "body.atomic.sync_actions.sync_actions.run_sync_with_db",
            AsyncMock(side_effect=boom),
        ),
    ):
        with authorize_execution("sync.db"):
            result = asyncio.run(action_sync_database(ctx, write=True))

    assert result.action_id == "sync.db"
    assert result.ok is False
    assert result.data == {"error": "db exploded"}
    assert result.duration_sec >= 0


from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from body.atomic.sync_actions.sync_actions import action_sync_constitutional_vectors
from shared.governance_token import authorize_execution


@pytest.mark.asyncio
# ID: 2a2b9dbe-a14d-467b-a68f-ccefc34a7f8e
async def test_action_sync_constitutional_vectors():
    # --- Dry run (write=False) ---
    ctx = MagicMock()
    ctx.cognitive_service = MagicMock()
    ctx.qdrant_service = MagicMock()

    with authorize_execution("sync.vectors_constitution"):
        result = await action_sync_constitutional_vectors(ctx, write=False)

    assert result.action_id == "sync.vectors_constitution"
    assert result.ok is True
    assert result.data == {"dry_run": True, "status": "skipped"}

    # --- cognitive_service unavailable (None, no registry) ---
    ctx = MagicMock()
    ctx.cognitive_service = None
    del ctx.registry  # ensure hasattr(ctx, "registry") is False
    ctx.qdrant_service = MagicMock()

    with authorize_execution("sync.vectors_constitution"):
        result = await action_sync_constitutional_vectors(ctx, write=True)

    assert result.ok is True
    assert result.data == {
        "status": "skipped",
        "reason": "cognitive_service_unavailable",
    }

    # --- cognitive_service resolved via registry, qdrant unavailable ---
    cognitive = MagicMock()
    cognitive.get_embedding_for_code = AsyncMock(return_value=[0.1])
    registry = MagicMock()
    registry.get_cognitive_service = AsyncMock(return_value=cognitive)

    ctx = MagicMock()
    ctx.cognitive_service = None
    ctx.registry = registry
    ctx.qdrant_service = None

    with authorize_execution("sync.vectors_constitution"):
        result = await action_sync_constitutional_vectors(ctx, write=True)

    assert result.ok is True
    assert result.data == {"status": "skipped", "reason": "qdrant_service_unavailable"}
    registry.get_cognitive_service.assert_awaited_once()

    # --- embedding pre-flight failure ---
    cognitive = MagicMock()
    cognitive.get_embedding_for_code = AsyncMock(side_effect=RuntimeError("boom"))

    ctx = MagicMock()
    ctx.cognitive_service = cognitive
    ctx.qdrant_service = MagicMock()

    with authorize_execution("sync.vectors_constitution"):
        result = await action_sync_constitutional_vectors(ctx, write=True)

    assert result.ok is True
    assert result.data["status"] == "skipped"
    assert result.data["reason"] == "embedding_service_unavailable: boom"

    # --- qdrant_service unavailable ---
    cognitive = MagicMock()
    cognitive.get_embedding_for_code = AsyncMock(return_value=[0.1])

    ctx = MagicMock()
    ctx.cognitive_service = cognitive
    ctx.qdrant_service = None

    with authorize_execution("sync.vectors_constitution"):
        result = await action_sync_constitutional_vectors(ctx, write=True)

    assert result.ok is True
    assert result.data == {"status": "skipped", "reason": "qdrant_service_unavailable"}

    # --- Full success path ---
    cognitive = MagicMock()
    cognitive.get_embedding_for_code = AsyncMock(return_value=[0.1])
    # qdrant must support `await qdrant.ensure_collection(...)` because
    # VectorIndexService.ensure_collection awaits it.
    qdrant = MagicMock()
    qdrant.ensure_collection = AsyncMock()

    ctx = MagicMock()
    ctx.cognitive_service = cognitive
    ctx.qdrant_service = qdrant

    policy_items = [object(), object()]
    pattern_items = [object()]
    specs_items = [object(), object(), object()]

    mock_constitutional_adapter = MagicMock()
    mock_constitutional_adapter.policies_to_items.return_value = policy_items
    mock_constitutional_adapter.patterns_to_items.return_value = pattern_items

    mock_specs_adapter = MagicMock()
    mock_specs_adapter.docs_to_items.return_value = specs_items

    mock_policy_service = MagicMock()
    mock_policy_service.ensure_collection = AsyncMock()
    mock_policy_service.index_items = AsyncMock(return_value=[object(), object()])

    mock_pattern_service = MagicMock()
    mock_pattern_service.ensure_collection = AsyncMock()
    mock_pattern_service.index_items = AsyncMock(return_value=[object()])

    mock_specs_service = MagicMock()
    mock_specs_service.ensure_collection = AsyncMock()
    mock_specs_service.index_items = AsyncMock(
        return_value=[object(), object(), object()]
    )

    created_services = iter(
        [mock_policy_service, mock_pattern_service, mock_specs_service]
    )

    with (
        patch(
            "shared.infrastructure.vector.cognitive_adapter.CognitiveEmbedderAdapter"
        ) as mock_embedder_cls,
        patch(
            "shared.infrastructure.vector.vector_index_service.VectorIndexService",
            side_effect=lambda *args, **kwargs: next(created_services),
        ) as mock_vis_cls,
        patch(
            "shared.infrastructure.vector.adapters.specs_adapter.SpecsAdapter",
            return_value=mock_specs_adapter,
        ),
        patch(
            "body.atomic.sync_actions.sync_actions.ConstitutionalAdapter",
            return_value=mock_constitutional_adapter,
        ),
    ):
        with authorize_execution("sync.vectors_constitution"):
            result = await action_sync_constitutional_vectors(ctx, write=True)

    assert result.action_id == "sync.vectors_constitution"
    assert result.ok is True
    assert result.data == {
        "policies_count": 2,
        "policies_indexed": 2,
        "patterns_count": 1,
        "patterns_indexed": 1,
        "specs_count": 3,
        "specs_indexed": 3,
    }

    mock_embedder_cls.assert_called_once_with(cognitive)
    assert mock_vis_cls.call_count == 3

    # verify collection names wired from config
    call_kwargs = [c.kwargs for c in mock_vis_cls.call_args_list]
    assert call_kwargs[0]["collection_name"] == "core_policies"
    assert call_kwargs[1]["collection_name"] == "core-patterns"
    assert call_kwargs[2]["collection_name"] == "core_specs"

    mock_policy_service.ensure_collection.assert_awaited_once()
    mock_pattern_service.ensure_collection.assert_awaited_once()
    mock_specs_service.ensure_collection.assert_awaited_once()
    mock_policy_service.index_items.assert_awaited_once()
    mock_pattern_service.index_items.assert_awaited_once()
    mock_specs_service.index_items.assert_awaited_once()

    # --- Generic exception path (ok=False) ---
    cognitive = MagicMock()
    cognitive.get_embedding_for_code = AsyncMock(return_value=[0.1])
    qdrant = MagicMock()
    qdrant.ensure_collection = AsyncMock()

    ctx = MagicMock()
    ctx.cognitive_service = cognitive
    ctx.qdrant_service = qdrant

    failing_service = MagicMock()
    failing_service.ensure_collection = AsyncMock(side_effect=ValueError("qdrant down"))

    with (
        patch(
            "shared.infrastructure.vector.cognitive_adapter.CognitiveEmbedderAdapter"
        ),
        patch(
            "shared.infrastructure.vector.vector_index_service.VectorIndexService",
            return_value=failing_service,
        ),
        patch(
            "shared.infrastructure.vector.adapters.specs_adapter.SpecsAdapter",
        ),
        patch(
            "body.atomic.sync_actions.sync_actions.ConstitutionalAdapter",
        ) as mock_constitutional_adapter,
    ):
        mock_constitutional_adapter.return_value.policies_to_items.return_value = []
        mock_constitutional_adapter.return_value.patterns_to_items.return_value = []

        with authorize_execution("sync.vectors_constitution"):
            result = await action_sync_constitutional_vectors(ctx, write=True)

    assert result.action_id == "sync.vectors_constitution"
    assert result.ok is False
    assert result.data == {"error": "qdrant down"}
