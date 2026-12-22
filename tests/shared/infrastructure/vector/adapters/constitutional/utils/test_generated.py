from __future__ import annotations

from shared.infrastructure.vector.adapters.constitutional.utils import safe_str


# ID: f92d8898-b89d-43b7-9596-120101b8365f
def test_safe_str():
    assert safe_str(None) == ""
    assert safe_str("hello") == "hello"
    assert safe_str(42) == "42"
