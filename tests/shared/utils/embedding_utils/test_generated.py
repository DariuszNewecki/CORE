from __future__ import annotations

import asyncio

from shared.utils.embedding_utils import IdentifiedEmbeddable


# ID: a946b452-1d36-42ce-9bde-1786891eec71
def test_IdentifiedEmbeddable_model_identity():
    obj = object.__new__(IdentifiedEmbeddable)
    result = asyncio.run(IdentifiedEmbeddable.model_identity(obj))
    assert result is None or isinstance(result, tuple)
