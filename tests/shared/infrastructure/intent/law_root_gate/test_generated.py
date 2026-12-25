from __future__ import annotations

from shared.infrastructure.intent.law_root_gate import LawRootRefusal


# ID: f475c75c-95df-4a59-9d19-0f8dea5aef48
def test_LawRootRefusal():
    exc = LawRootRefusal("law root is not governed")
    assert isinstance(exc, RuntimeError)
    assert str(exc) == "law root is not governed"
    assert exc.exit_code == 78
