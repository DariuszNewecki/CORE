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
