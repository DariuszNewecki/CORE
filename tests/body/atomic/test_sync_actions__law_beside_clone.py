"""`action_sync_code_vectors` finds the law where it lives.

On a server the law is kept beside the clone (ADR-132 D10 · D2). The action
looked for `.intent/...` inside the clone, found nothing and marked the
artifact permanently empty (`chunk_count = -1`), so it was never embedded.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from body.atomic.sync_actions.sync_actions import action_sync_code_vectors
from shared.config import Settings
from shared.governance_token import authorize_execution
from shared.infrastructure.bootstrap_registry import BootstrapRegistry


async def test_pending_law_file_beside_the_clone_is_embedded(
    tmp_path, monkeypatch
) -> None:
    clone, law = tmp_path / "repo", tmp_path / "law" / ".intent"
    clone.mkdir()
    (law / "rules").mkdir(parents=True)
    (law / "rules" / "one.yaml").write_text("rule: one\n", encoding="utf-8")
    # A new Settings, not a changed one: pydantic remembers which fields were set.
    monkeypatch.setattr("shared.config.settings", Settings(REPO_PATH=clone, MIND=law))
    monkeypatch.setattr(BootstrapRegistry, "_repo_path", clone)

    artifact = {
        "id": "a1",
        "file_path": ".intent/rules/one.yaml",
        "artifact_type": "intent",
        "qdrant_collection": "core-patterns",
    }
    artifacts = SimpleNamespace(
        count_pending_artifacts=AsyncMock(side_effect=[1, 0, 0]),
        fetch_unembedded_artifacts=AsyncMock(return_value=[artifact]),
        mark_artifact_empty=AsyncMock(),
        update_artifact_chunk_count=AsyncMock(),
    )
    qdrant = MagicMock(ensure_collection=AsyncMock(), upsert_points=AsyncMock())
    monkeypatch.setattr(
        "shared.infrastructure.clients.qdrant_client.QdrantService", lambda: qdrant
    )
    context = SimpleNamespace(
        registry=SimpleNamespace(
            get_crawl_service=AsyncMock(
                return_value=SimpleNamespace(run_crawl=AsyncMock())
            ),
            get_artifact_service=AsyncMock(return_value=artifacts),
        ),
        cognitive_service=SimpleNamespace(
            get_embedding_for_code=AsyncMock(return_value=[0.1, 0.2])
        ),
    )

    with authorize_execution("sync.vectors_code"):
        result = await action_sync_code_vectors(context, write=True)

    assert result.ok, result.data
    artifacts.mark_artifact_empty.assert_not_awaited()
    artifacts.update_artifact_chunk_count.assert_awaited_once_with("a1", 1)
    points = qdrant.upsert_points.await_args.kwargs["points"]
    assert [p.payload["file_path"] for p in points] == [".intent/rules/one.yaml"]
