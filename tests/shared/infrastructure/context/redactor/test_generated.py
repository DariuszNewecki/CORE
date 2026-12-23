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


from shared.infrastructure.context.redactor import RedactionReport


# ID: 44a233bb-4099-47fc-b892-158fb9d51d0d
def test_RedactionReport() -> None:
    report = RedactionReport()
    assert report.applied == []
    assert report.touched_sensitive is False

    event_a = type("RedactionEvent", (), {"kind": "metadata_redacted"})()
    event_b = type("RedactionEvent", (), {"kind": "content_masked"})()

    report.add(event_a)
    assert report.applied == [event_a]
    assert report.touched_sensitive is False

    report.add(event_b)
    assert report.applied == [event_a, event_b]
    assert report.touched_sensitive is True


from unittest.mock import MagicMock


# ID: 59fa44cb-4c04-449f-bb9a-bf0f3cf429a8
def test_RedactionReport_add():
    report = RedactionReport.__new__(RedactionReport)
    report.applied = []

    event = MagicMock(name="RedactionEvent")
    RedactionReport.add(report, event)

    assert report.applied == [event]





# ID: f04ea56c-7a39-4841-a2a7-e954d19ef9eb
def test_RedactionReport_touched_sensitive():
    report = RedactionReport()
    report.applied = [MagicMock(kind="content_masked")]
    assert report.touched_sensitive is True

    clean_report = RedactionReport()
    clean_report.applied = [MagicMock(kind="content_allowed")]
    assert clean_report.touched_sensitive is False
