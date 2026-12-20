from __future__ import annotations

from datetime import UTC, datetime


# ID: 4bafdf62-d00a-46f2-96a3-728f2029f34b
def test_now_iso():
    from shared.time import now_iso

    result = now_iso()

    assert isinstance(result, str)
    assert result
    parsed = datetime.fromisoformat(result)
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == UTC.utcoffset(None)
