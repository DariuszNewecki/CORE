from __future__ import annotations

from shared.ai.constitutional_envelope import ConstitutionalEnvelope


# ID: 372e22f2-1c84-40f7-b6f8-c220b882aa14
def test_ConstitutionalEnvelope_empty():
    envelope = ConstitutionalEnvelope.empty()
    assert envelope.text == ""
    assert envelope.rule_count == 0
    assert envelope.layers == set()
    assert isinstance(envelope, ConstitutionalEnvelope)


from unittest.mock import MagicMock, patch


# ID: 2d0e0d99-13c9-4080-ab29-97176d7c6190
def test_ConstitutionalEnvelope_build():
    rules = [
        {
            "policy_name": "constitution/core",
            "rule": {"id": "r-1", "authority": "constitution"},
        },
        {
            "policy_name": "advisory/style",
            "rule": {"id": "r-2", "authority": "advisory"},
        },
    ]

    mock_repo = MagicMock()
    mock_repo.list_policy_rules.return_value = rules

    with (
        patch(
            "shared.ai.constitutional_envelope._resolve_layers",
            return_value={"core"},
        ) as mock_resolve_layers,
        patch(
            "shared.ai.constitutional_envelope._is_relevant",
            return_value=True,
        ),
        patch(
            "shared.ai.constitutional_envelope._format_envelope",
            return_value="ENVELOPE TEXT",
        ) as mock_format,
        patch(
            "shared.infrastructure.intent.intent_repository.get_intent_repository",
            return_value=mock_repo,
        ),
    ):
        envelope = ConstitutionalEnvelope.build(["src/core/app.py"])

    assert isinstance(envelope, ConstitutionalEnvelope)
    assert envelope.text == "ENVELOPE TEXT"
    assert envelope.rule_count == 2
    assert envelope.layers == {"core"}
    mock_resolve_layers.assert_called_once_with(["src/core/app.py"])
    mock_repo.list_policy_rules.assert_called_once()
    mock_format.assert_called_once()




# ID: 7c897215-4663-4ee9-a6df-657521f2419c
def test_ConstitutionalEnvelope():
    from shared.ai.constitutional_envelope import ConstitutionalEnvelope

    rule = {
        "id": "R-001",
        "authority": "policy",
        "title": "No secrets",
        "text": "Do not leak secrets.",
    }
    mock_repo = MagicMock()
    mock_repo.list_policy_rules.return_value = [
        {"rule": rule, "policy_name": "security/policy.md"},
    ]

    with (
        patch(
            "shared.infrastructure.intent.intent_repository.get_intent_repository",
            return_value=mock_repo,
        ),
        patch(
            "shared.ai.constitutional_envelope._is_relevant",
            return_value=True,
        ),
    ):
        envelope = ConstitutionalEnvelope.build(
            ["src/shared/ai/constitutional_envelope.py"]
        )

    assert isinstance(envelope, ConstitutionalEnvelope)
    assert envelope.rule_count == 1
    assert envelope.text
    mock_repo.list_policy_rules.assert_called_once()
