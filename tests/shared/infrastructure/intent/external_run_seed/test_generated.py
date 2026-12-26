from __future__ import annotations

from shared.infrastructure.intent.external_run_seed import SeedError


# ID: 02ecf3bf-3f30-4650-aa0a-125f9472ca4a
def test_SeedError():
    error = SeedError("refused: seed document out of date")

    assert isinstance(error, Exception)
    assert "refused" in str(error)
    assert error.args == ("refused: seed document out of date",)
