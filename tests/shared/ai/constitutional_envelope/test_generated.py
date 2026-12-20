from __future__ import annotations

from shared.ai.constitutional_envelope import ConstitutionalEnvelope


# ID: 372e22f2-1c84-40f7-b6f8-c220b882aa14
def test_ConstitutionalEnvelope_empty():
    envelope = ConstitutionalEnvelope.empty()
    assert envelope.text == ""
    assert envelope.rule_count == 0
    assert envelope.layers == set()
    assert isinstance(envelope, ConstitutionalEnvelope)
