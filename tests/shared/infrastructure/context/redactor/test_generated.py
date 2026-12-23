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


from shared.infrastructure.context.redactor import redact_packet


# ID: 55c2b766-59f4-418a-8d54-e6f83d10da35
def test_redact_packet():
    packet = {
        "header": {"id": "pkt-1"},
        "evidence": [
            {"path": "src/app.py", "snippet": "print('hello')"},
            {"path": ".env", "snippet": "SECRET_KEY=abc"},
            {"path": "config/settings.json", "snippet": "{}"},
        ],
    }

    result, report = redact_packet(packet, policy=None)

    # Forbidden path (.env) removed; safe paths kept.
    kept_paths = [item["path"] for item in result["evidence"]]
    assert kept_paths == ["src/app.py", "config/settings.json"]

    # Original packet is not mutated (deep copy).
    assert len(packet["evidence"]) == 3

    # Provenance records the applied redaction.
    provenance = result["provenance"]
    assert provenance["redactions_applied"] == [
        {
            "kind": "path_removed",
            "path": ".env",
            "reason": "forbidden_path",
            "detail": provenance["redactions_applied"][0]["detail"],
        }
    ]
    assert provenance["sensitive_content_touched"] is True

    # Header privacy flag set since sensitive content was touched.
    assert result["header"]["privacy"] == "local_only"
    assert result["header"]["id"] == "pkt-1"

    # Report exposes applied events.
    assert len(report.applied) == 1
    assert report.touched_sensitive is True


from unittest.mock import patch

from shared.infrastructure.context.redactor import ContextRedactor


# ID: 0cd92c26-615b-490c-8683-5f2a8fc94a11
def test_ContextRedactor():
    packet = {"user": "alice", "secret": "s3cr3t"}
    redacted = {"user": "alice", "secret": "***"}

    redactor = ContextRedactor(policy={"secret": "redact"})

    with patch(
        "shared.infrastructure.context.redactor.redact_packet",
        return_value=(redacted, []),
    ) as mock_redact_packet:
        result = redactor.redact(packet)

    mock_redact_packet.assert_called_once_with(packet, {"secret": "redact"})
    assert result == redacted





# ID: 6c759748-f924-4533-abeb-78c2b07a0cf4
def test_ContextRedactor_redact():
    redactor = ContextRedactor(policy={"fields": ["secret"]})
    input_packet = {"user": "alice", "secret": "top-secret-value"}
    redacted_packet = {"user": "alice", "secret": "[REDACTED]"}

    with patch(
        "shared.infrastructure.context.redactor.redact_packet",
        return_value=(redacted_packet, ["secret"]),
    ) as mock_redact:
        result = redactor.redact(input_packet)

    mock_redact.assert_called_once_with(input_packet, {"fields": ["secret"]})
    assert result == redacted_packet
