from __future__ import annotations

from typing import Any, cast

from shared.infrastructure.context.redactor import RedactionEvent


# ID: 7393814a-3dd3-4a9b-8495-47abadd5671d
def test_RedactionEvent() -> None:
    event = cast(Any, RedactionEvent)(
        kind="pii", path="user.email", reason="email address detected"
    )

    assert event.kind == "pii"
    assert event.path == "user.email"
    assert event.reason == "email address detected"
    assert event.detail is None
