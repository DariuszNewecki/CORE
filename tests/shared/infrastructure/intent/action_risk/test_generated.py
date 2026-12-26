from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: 43425ecc-fea6-4869-b918-1607fc1e7f08
def test_load_action_risk():
    from shared.infrastructure.intent.action_risk import load_action_risk

    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = "resolved/path/action_risk.yaml"
    mock_repo.load_document.return_value = {
        "actions": {
            "file.create": "moderate",
            "fix.format": {"impact_level": "safe"},
        }
    }

    with patch(
        "shared.infrastructure.intent.intent_repository.get_intent_repository",
        return_value=mock_repo,
    ):
        result = load_action_risk()

    assert isinstance(result, dict)
    assert result["file.create"] == "moderate"
    assert result["fix.format"] == "safe"
    mock_repo.resolve_rel.assert_called_once_with("enforcement/config/action_risk.yaml")
    mock_repo.load_document.assert_called_once_with("resolved/path/action_risk.yaml")


# ID: 559d3f7d-62be-4dee-8ade-4f3675c95ab2
def test_load_action_risk_raw():
    from shared.infrastructure.intent.action_risk import load_action_risk_raw

    actions = {
        "file.read": "safe",
        "file.create": {"impact_level": "moderate", "artifact_types": ["file"]},
    }
    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = (
        "/repo/.intent/enforcement/config/action_risk.yaml"
    )
    mock_repo.load_document.return_value = {"actions": actions}

    with (
        patch(
            "shared.infrastructure.intent.intent_repository.get_intent_repository",
            return_value=mock_repo,
        ),
        patch(
            "shared.infrastructure.intent.action_risk._validate_config",
            return_value=None,
        ),
    ):
        result = load_action_risk_raw()

    assert result == actions
    mock_repo.resolve_rel.assert_called_once_with("enforcement/config/action_risk.yaml")
    mock_repo.load_document.assert_called_once_with(
        "/repo/.intent/enforcement/config/action_risk.yaml"
    )


# ID: c8f449df-f9ec-43b0-83a0-0cf72408e671
def test_load_safe_auto_approval_envelope():
    from shared.infrastructure.intent.action_risk import (
        load_safe_auto_approval_envelope,
    )

    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = (
        "/repo/enforcement/config/safe_auto_approval_envelope.yaml"
    )
    mock_repo.load_document.return_value = {
        "safe_auto_approval_envelope": {
            "authorization_mode": "deny_all",
            "authorized_actions": [],
            "authorized_path_prefixes": [],
            "authorized_extensions": [],
        }
    }

    with patch(
        "shared.infrastructure.intent.intent_repository.get_intent_repository",
        return_value=mock_repo,
    ):
        result = load_safe_auto_approval_envelope()

    assert "_error" not in result
    assert result["authorization_mode"] == "deny_all"
    assert result["authorized_actions"] == frozenset()
    assert result["authorized_path_prefixes"] == ()
    assert result["authorized_extensions"] == ()
    mock_repo.load_document.assert_called_once()


from pathlib import Path

from shared.infrastructure.intent.action_risk import validate_envelope_file


# ID: b8f22faa-1082-4a8c-b39a-64703e3fc196
def test_validate_envelope_file(tmp_path: Path):
    envelope_path = (
        tmp_path / "enforcement" / "config" / "safe_auto_approval_envelope.yaml"
    )
    envelope_path.parent.mkdir(parents=True)
    envelope_path.write_text(
        "safe_auto_approval_envelope:\n  max_risk: low\n",
        encoding="utf-8",
    )

    fake_envelope = {"max_risk": "low"}
    expected = {"_error": False, "envelope": fake_envelope}

    with (
        patch(
            "yaml.safe_load",
            return_value={"safe_auto_approval_envelope": fake_envelope},
        ),
        patch(
            "shared.infrastructure.intent.action_risk._validate_envelope",
            return_value=None,
        ),
        patch(
            "shared.infrastructure.intent.action_risk._parsed_envelope",
            return_value=expected,
        ),
    ):
        result = validate_envelope_file(tmp_path)

    assert result == expected


# ID: e96a2cd9-4009-4dc7-b087-ca7b9caec1d4
def test_load_flow_step_requirements():
    from shared.infrastructure.intent.action_risk import load_flow_step_requirements

    flow_document = {
        "flow": {
            "flow_id": "demo_flow",
            "steps": [
                {"ref_id": "step_a", "required": True},
                {"ref_id": "step_b", "required": False},
                {"ref_id": "step_c"},
            ],
        }
    }

    mock_repo = MagicMock()
    mock_repo.iter_flow_documents.return_value = iter([(None, flow_document)])

    with patch(
        "shared.infrastructure.intent.intent_repository.get_intent_repository",
        return_value=mock_repo,
    ):
        result = load_flow_step_requirements("demo_flow")

    assert result == {
        "step_a": True,
        "step_b": False,
        "step_c": False,
    }
    mock_repo.iter_flow_documents.assert_called_once_with()
