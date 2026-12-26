from __future__ import annotations

from shared.infrastructure.external_target_binding import ExternalTargetBindingError


# ID: e25a8313-360b-45e5-9031-2ba48a9928b5
def test_ExternalTargetBindingError():
    error = ExternalTargetBindingError(
        "binding invariant failed: target path is not canonical"
    )

    assert isinstance(error, Exception)
    assert "target path is not canonical" in str(error)
    assert "database_url_value" not in str(error)
