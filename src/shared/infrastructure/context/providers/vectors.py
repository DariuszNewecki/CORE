# src/shared/infrastructure/context/providers/vectors.py

"""
VectorProvider - semantic evidence retrieval via Qdrant.
"""

from __future__ import annotations

from typing import Any

from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger


logger = getLogger(__name__)

_CFG = load_operational_config().context


# ID: 6e270409-6fa3-4ef2-a42d-a31e923bac52
class VectorProvider:
    """Provides semantic search evidence via Qdrant."""

    def __init__(
        self,
        qdrant_client: Any | None = None,
        cognitive_service: Any | None = None,
    ) -> None:
        self.qdrant = qdrant_client
        self.cognitive_service = cognitive_service

    # ID: 5c869ad3-729e-4279-b8b1-2d2cc8b21549
    async def search_similar(
        self,
        query: str,
        top_k: int = _CFG.vector_top_k,
        collection: str = "core-code",
    ) -> list[dict[str, Any]]:
        """Search for semantically similar evidence items from a text query."""
        logger.debug("Searching vectors for query '%s' (top_k=%s)", query, top_k)

        if not self.qdrant or not self.cognitive_service:
            logger.warning("Vector infrastructure incomplete - returning empty")
            return []

        try:
            query_vector = await self.cognitive_service.get_embedding_for_code(query)
            if not query_vector:
                logger.warning("Failed to generate embedding for query: %s", query)
                return []

            return await self.search_by_embedding(query_vector, top_k, collection)
        except Exception as e:
            logger.error("Qdrant search failed: %s", e)
            return []

    # ID: 0e8a4841-b1d6-4b73-8fba-f8a34325e0bf
    async def search_by_embedding(
        self,
        embedding: list[float],
        top_k: int = _CFG.vector_top_k,
        collection: str = "core-code",
    ) -> list[dict[str, Any]]:
        """Search using a pre-computed embedding against the specified collection."""
        if not self.qdrant:
            return []

        try:
            results = await self.qdrant.search(
                collection_name=collection,
                query_vector=embedding,
                limit=top_k,
            )
            return [
                self._format_hit({"score": hit.score, "payload": hit.payload})
                for hit in results
            ]
        except Exception as e:
            logger.error(
                "Qdrant embedding search failed for collection %s: %s",
                collection,
                e,
                exc_info=True,
            )
            return []

    def _format_hit(self, hit: dict[str, Any]) -> dict[str, Any]:
        """Normalize a Qdrant hit into an evidence item.

        Reads the payload fields written by the shared chunking code
        (src/body/atomic/sync_actions/chunking_helpers.py): file_path, source,
        section, chunk_type, item_id, artifact_type. Older field names
        (source_path, symbol_path, symbol, chunk_id) are kept as fallback
        reads for any legacy points still in the index.

        ``content`` is intentionally absent from the payload by design — the
        embedder stores embeddings plus metadata pointing at the file as
        ground truth, and ContextBuilder._extract_code_for_item hydrates the
        content from the file at packet build time.
        """
        payload = hit.get("payload", {}) or {}

        file_path = (
            payload.get("file_path")
            or payload.get("source_path")
            or payload.get("source", "")
        )

        # ``section`` is the chunk identifier from the embedder: heading
        # text for markdown/YAML, symbol name for Python, "full" for
        # whole-file chunks. Falls back to symbol_path/symbol if absent.
        section = (
            payload.get("section")
            or payload.get("symbol_path")
            or payload.get("symbol")
        )

        item_id = payload.get("item_id") or payload.get("chunk_id")

        name = section or item_id or file_path or "unknown"

        return {
            "name": name,
            "path": file_path,
            "item_type": "semantic_match",
            "content": payload.get("content"),
            "summary": (payload.get("content") or "")[:200],
            "signature": payload.get("signature", ""),
            "score": float(hit.get("score", 0.0)),
            "source": "vector_search",
            "symbol_path": section,
            "metadata": {
                "chunk_id": item_id,
                "section": section,
                "chunk_type": payload.get("chunk_type"),
                "artifact_type": payload.get("artifact_type"),
            },
        }
