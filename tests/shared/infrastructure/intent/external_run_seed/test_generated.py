from __future__ import annotations

from shared.infrastructure.intent.external_run_seed import SeedError


# ID: 02ecf3bf-3f30-4650-aa0a-125f9472ca4a
def test_SeedError():
    error = SeedError("refused: seed document out of date")

    assert isinstance(error, Exception)
    assert "refused" in str(error)
    assert error.args == ("refused: seed document out of date",)


from shared.infrastructure.intent.external_run_seed import (
    validate_isolated_database_name,
)


# ID: d621d3b0-d671-4391-b205-7bf56a2d8033
def test_validate_isolated_database_name() -> None:
    # Happy path: a disposable-shaped database name is accepted without error.
    result = validate_isolated_database_name("core_unitd_0123456789abcdef")
    assert result is None
