# src/shared/infrastructure/vector/cognitive_adapter.py
"""
CognitiveService Adapter for VectorIndexService

Adapts CognitiveService to the Embeddable protocol so it can be used
with VectorIndexService for smart deduplication.

This allows constitutional vectorization to use the same embedding provider
as code vectorization (database-configured LLM) instead of requiring
separate local embedding settings.
"""

from __future__ import annotations

from typing import Any

from shared.logger import getLogger
from shared.protocols.cognitive import CognitiveProtocol


logger = getLogger(__name__)

# Most texts sent to the embedding endpoint in one request. 32 is the #461
# D1-confirmed default: larger batches time out on slow embed models (a
# 200-claim SAMECONCERN batch did, 2026-12-20), smaller lose throughput.
EMBED_BATCH_WINDOW = 32


# ID: b4c348a3-9d0e-4079-a6bd-eb93be95686f
class CognitiveEmbedderAdapter:
    """
    Adapts CognitiveService to the Embeddable protocol.

    This allows VectorIndexService to use CognitiveService for embeddings,
    enabling constitutional documents to use the same embedding provider
    as code symbols (database-configured, not environment-based).

    Usage:
        cognitive_service = await registry.get_cognitive_service()
        embedder = CognitiveEmbedderAdapter(cognitive_service)

        service = VectorIndexService(
            qdrant_service=qdrant,
            collection_name="core_policies",
            embedder=embedder  # ← Inject CognitiveService!
        )

        # Now uses smart deduplication + database-configured embeddings
        await service.index_items(policy_items)
    """

    def __init__(self, cognitive_service: CognitiveProtocol):
        """
        Initialize adapter.

        Args:
            cognitive_service: Initialized CognitiveService instance
        """
        self._cognitive_service = cognitive_service
        # One Vectorizer client per adapter: it remembers which model served
        # the embeddings, so the vectors are labelled with that model and not
        # with a setting that may name another one (#1390 F5).
        self._client: Any = None
        logger.debug("CognitiveEmbedderAdapter initialized")

    async def _vectorizer(self) -> Any:
        if self._client is None:
            self._client = await self._cognitive_service.aget_vectorizer_client()
        return self._client

    # ID: 6b2e9f4a-1c7d-4e38-8a5b-3d9f0c6e2b17
    async def model_identity(self) -> tuple[str, str | None]:
        """The model that served this adapter's embeddings, and its revision.

        Raises RuntimeError before any embedding was served: there is no
        model to name yet.
        """
        served = getattr(self._client, "served_model", None)
        if not served:
            raise RuntimeError(
                "No embedding has been served yet; the embedding model is unknown."
            )
        return served, await self._cognitive_service.get_embed_model_revision()

    # ID: d494615f-51d5-4796-a62a-ddf9e3e7bda3
    async def get_embedding(self, text: str) -> list[float]:
        """
        Generate embedding using CognitiveService.

        Uses the Vectorizer role's client (the database-configured LLM
        provider).

        Args:
            text: Text to embed

        Returns:
            Embedding vector as list of floats

        Raises:
            RuntimeError: If embedding generation fails
        """
        try:
            client = await self._vectorizer()
            embedding = await client.get_embedding(text) if text else None

            if not embedding:
                raise RuntimeError("CognitiveService returned empty embedding")

            return embedding

        except Exception as e:
            logger.error("Failed to generate embedding via CognitiveService: %s", e)
            raise RuntimeError(f"Embedding generation failed: {e}") from e

    # ID: 3a8f2e74-9c1d-4b85-a047-6e5f9c2a8d13
    async def get_embeddings_batch(self, texts: list[str]) -> list[list[float]]:
        """
        Batch-generate embeddings for a list of texts (#461).

        Uses the Vectorizer role's client.
        One round-trip per EMBED_BATCH_WINDOW texts when the underlying
        provider supports batches (Ollama 0.4+); other providers fall back
        to looped single-input calls (correct, not faster).

        Args:
            texts: Texts to embed, in order.

        Returns:
            Embedding vectors aligned to input order.

        Raises:
            RuntimeError: If embedding generation fails for the batch.
        """
        if not texts:
            return []
        try:
            client = await self._vectorizer()
            embeddings: list[list[float]] = []
            for start in range(0, len(texts), EMBED_BATCH_WINDOW):
                window = texts[start : start + EMBED_BATCH_WINDOW]
                got = await client.get_embeddings_batch(window)
                if got is None:
                    raise RuntimeError(
                        "CognitiveService returned None for batch embedding"
                    )
                if len(got) != len(window):
                    raise RuntimeError(
                        f"CognitiveService returned {len(got)} embeddings "
                        f"for {len(window)} inputs — batch response misalignment"
                    )
                embeddings.extend(got)
            return embeddings
        except Exception as e:
            logger.error(
                "Failed to generate batch embeddings via CognitiveService: %s", e
            )
            raise RuntimeError(f"Batch embedding generation failed: {e}") from e
