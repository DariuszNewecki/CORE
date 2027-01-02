# src/will/workers/repo_embedding/repo_embedder_workers.py
# repo_embedder_workers.py
"""Contains the main worker class responsible for embedding repo artifacts."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from body.atomic.sync_actions.chunking_helpers import _chunk_file, _embed_and_upsert
from shared.infrastructure.intent.law_roots import law_path
from shared.logger import getLogger
from shared.workers.scheduled_worker import ScheduledWorker


logger = getLogger(__name__)


# ID: 1f09a2d8-0307-4172-b1b0-e3f14a918e00
class RepoEmbedderWorker(ScheduledWorker):
    """
    Sensing worker. Consumes unembedded repo_artifacts and upserts
    semantic chunks into the appropriate Qdrant collections.
    """

    declaration_name = "repo_embedder"

    def __init__(self, cognitive_service: Any = None) -> None:
        from shared.infrastructure.bootstrap_registry import BootstrapRegistry

        super().__init__()
        self._cognitive_service = cognitive_service
        self._repo_root: Path = BootstrapRegistry.get_repo_path()
        schedule = self._declaration.get("mandate", {}).get("schedule", {})
        self._batch_size: int = schedule.get("batch_size", 10)
        # The files the collections were last cleaned against.
        self._cleaned_for: dict[str, set[str]] | None = None

    async def _before_loop(self) -> None:
        """Lazy-load CognitiveService if not injected (daemon context)."""
        from body.services.service_registry import service_registry

        if self._cognitive_service is None:
            self._cognitive_service = await service_registry.get_cognitive_service()

    # ID: 7bea205f-d96f-4552-9dab-f197d898e292
    async def run(self) -> None:
        """Embed a batch of unprocessed repo artifacts."""
        await self.post_heartbeat()
        from body.services.service_registry import service_registry

        logger.info("RepoEmbedderWorker: starting embedding pass")

        qdrant = await service_registry.get_qdrant_service()
        cognitive = self._cognitive_service

        stats = {"processed": 0, "chunks_total": 0, "errors": 0}

        svc = await service_registry.get_artifact_service()
        await self._remove_deleted_files(svc, qdrant)
        artifacts = await svc.fetch_unembedded_artifacts(self._batch_size)

        if not artifacts:
            logger.info("RepoEmbedderWorker: nothing to embed, all artifacts current")
            return

        for artifact in artifacts:
            artifact_id = artifact["id"]
            file_path = artifact["file_path"]
            artifact_type = artifact["artifact_type"]
            collection = artifact["qdrant_collection"]

            full_path = law_path(self._repo_root, file_path)
            if not full_path.exists():
                logger.warning("RepoEmbedderWorker: file missing: %s", file_path)
                continue

            try:
                chunks = _chunk_file(full_path, artifact_type)
                if not chunks:
                    # Empty file — mark permanently skipped
                    await svc.mark_artifact_empty(artifact_id)
                    logger.info(
                        "RepoEmbedderWorker: empty file skipped permanently: %s",
                        file_path,
                    )
                    continue

                chunk_count = await _embed_and_upsert(
                    chunks=chunks,
                    collection=collection,
                    file_path=file_path,
                    artifact_type=artifact_type,
                    qdrant=qdrant,
                    cognitive=cognitive,
                )

                await svc.update_artifact_chunk_count(artifact_id, chunk_count)

                stats["processed"] += 1
                stats["chunks_total"] += chunk_count
                logger.info(
                    "RepoEmbedderWorker: embedded %s → %s chunks → %s",
                    file_path,
                    chunk_count,
                    collection,
                )

            except Exception as exc:
                stats["errors"] += 1
                logger.warning(
                    "RepoEmbedderWorker: failed to embed %s: %s", file_path, exc
                )

        await self.post_report(
            subject="repo.embed.complete",
            payload={
                **stats,
                "completed_at": datetime.now(UTC).isoformat(),
            },
        )
        logger.info("RepoEmbedderWorker: pass complete — %s", stats)

    async def _remove_deleted_files(self, svc: Any, qdrant: Any) -> None:
        """Take files that are gone out of the search collections.

        Gone is: no row in core.repo_artifacts (the crawler removes it, with its
        own safety stop) and not on disk. Reading a whole collection is only
        worth it when the list of files changed since the last time.
        """
        from qdrant_client.http import models as qm

        try:
            known = await svc.fetch_indexed_files()
            if not known or known == self._cleaned_for:
                return
            every_file = set().union(*known.values())
            present = await qdrant.list_collections()
            removed = 0
            for collection in sorted(known.keys() & set(present)):
                points = await qdrant.scroll_all_points(
                    with_payload=["file_path", "item_id"],
                    page_size=1024,
                    collection_name=collection,
                )
                gone = [
                    point.id
                    for point in points
                    if self._is_gone(point.payload or {}, every_file)
                ]
                if gone:
                    await qdrant.client.delete(
                        collection_name=collection,
                        points_selector=qm.PointIdsList(points=gone),
                        wait=True,
                    )
                    removed += len(gone)
        except Exception as exc:
            # Embedding goes on; the next round tries again.
            logger.warning("RepoEmbedderWorker: deleted files not removed: %s", exc)
            return
        self._cleaned_for = known
        if removed:
            logger.info(
                "RepoEmbedderWorker: removed %d search entries of deleted files",
                removed,
            )

    def _is_gone(self, payload: dict[str, Any], every_file: set[str]) -> bool:
        """Only entries this worker's chunking wrote are judged."""
        file_path = payload.get("file_path")
        if not isinstance(file_path, str) or file_path in every_file:
            return False
        ours = str(payload.get("item_id", "")).startswith(f"{file_path}::chunk::")
        return ours and not law_path(self._repo_root, file_path).exists()
