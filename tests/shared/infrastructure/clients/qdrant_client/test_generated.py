from __future__ import annotations

from shared.infrastructure.clients.qdrant_client import VectorNotFoundError


# ID: 1a1bff7f-d595-42e9-b59c-4e79bb69e8ef
def test_VectorNotFoundError():
    error = VectorNotFoundError("vector 123 not found")
    assert isinstance(error, VectorNotFoundError)
    assert isinstance(error, RuntimeError)
    assert str(error) == "vector 123 not found"


import pytest

from shared.infrastructure.clients.qdrant_client import InvalidPayloadError


# ID: 3e52e9d8-cf71-4cbb-99fd-e4f8b80b108b
def test_InvalidPayloadError():
    exc = InvalidPayloadError("payload missing 'embedding' field")
    assert isinstance(exc, ValueError)
    assert str(exc) == "payload missing 'embedding' field"

    with pytest.raises(InvalidPayloadError):
        raise InvalidPayloadError("bad payload")
