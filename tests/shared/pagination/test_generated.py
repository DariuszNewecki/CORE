from __future__ import annotations

import base64
import json
from datetime import datetime

from shared.pagination import decode_cursor


# ID: 1506d897-a5b9-4bff-b8ed-1e01e0f13f7e
def test_decode_cursor():
    payload = {"t": "2024-01-15T10:30:00", "k": "some-key-123"}
    cursor = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()

    ts, key = decode_cursor(cursor)

    assert ts == datetime.fromisoformat("2024-01-15T10:30:00")
    assert key == "some-key-123"


from datetime import UTC

from shared.pagination import encode_cursor


# ID: 8533749f-a905-4598-a62e-f72a1f645b1d
def test_encode_cursor():
    ts = datetime(2024, 1, 15, 12, 30, 45, tzinfo=UTC)
    key = "user-42"

    token = encode_cursor(ts, key)

    assert isinstance(token, str)
    decoded = json.loads(base64.urlsafe_b64decode(token.encode()).decode())
    assert decoded == {"k": key, "t": ts.isoformat()}

    id_only = encode_cursor(None, key)
    decoded_id = json.loads(base64.urlsafe_b64decode(id_only.encode()).decode())
    assert decoded_id == {"k": key}
