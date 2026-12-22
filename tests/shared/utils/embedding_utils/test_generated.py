from __future__ import annotations

import asyncio

from shared.utils.embedding_utils import IdentifiedEmbeddable


# ID: a946b452-1d36-42ce-9bde-1786891eec71
def test_IdentifiedEmbeddable_model_identity():
    obj = object.__new__(IdentifiedEmbeddable)
    result = asyncio.run(IdentifiedEmbeddable.model_identity(obj))
    assert result is None or isinstance(result, tuple)





# ID: 542714e7-34bf-4e8c-89b3-42c60488bb07
def test_IdentifiedEmbeddable():
    class _Embedder(IdentifiedEmbeddable):
        # ID: 17184ddc-ff33-4f4e-9f4c-e3305fff3c41
        async def embed(self, text: str) -> list[float]:
            return [0.1, 0.2, 0.3]

        # ID: 2eadf3f8-d776-4c70-aa22-41d066af3a95
        async def model_identity(self) -> tuple[str, str | None]:
            return ("mock-model-v1", "rev-42")

    embedder = _Embedder()

    # IdentifiedEmbeddable is a Protocol without @runtime_checkable, so
    # verify structural conformance via method presence rather than isinstance.
    assert callable(getattr(embedder, "model_identity", None))
    assert callable(getattr(embedder, "embed", None))

    embeddings = asyncio.run(embedder.embed("hello world"))
    assert embeddings == [0.1, 0.2, 0.3]

    identity = asyncio.run(embedder.model_identity())
    assert identity == ("mock-model-v1", "rev-42")
