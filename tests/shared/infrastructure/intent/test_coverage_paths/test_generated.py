from __future__ import annotations

import pytest

from shared.infrastructure.intent.test_coverage_paths import InstrumentUnavailable


# ID: a2be4436-c833-4714-9558-cf5b9af10146
def test_InstrumentUnavailable():
    with pytest.raises(InstrumentUnavailable) as exc_info:
        raise InstrumentUnavailable("source root unreachable")
    assert "source root unreachable" in str(exc_info.value)
    assert exc_info.value.__class__.__name__ == "InstrumentUnavailable"
