from __future__ import annotations

from shared.infrastructure.context.validator import ContextValidator


# ID: a39fa15b-1da1-40eb-a7bd-2d8c5ff21715
def test_ContextValidator():
    validator = ContextValidator()

    valid_packet = {
        "header": {
            "packet_id": "pkt-001",
            "created_at": "2024-01-01T00:00:00Z",
            "builder_version": "1.0.0",
            "privacy": "local_only",
            "mode": "strict",
            "goal": "validate context",
            "trigger": "manual",
        },
        "phase": "parse",
        "evidence": [
            {
                "name": "symbol_a",
                "item_type": "symbol",
                "source": "module/path.py",
            }
        ],
        "constraints": {"applicable_rules": ["rule_1"]},
        "policy": {"remote_allowed": False},
        "provenance": {
            "cache_key": "abc123",
            "providers": ["local"],
            "build_stats": {"duration_ms": 10},
        },
    }

    result = validator.validate(valid_packet)

    assert result.ok is True
    assert result.errors == []
    assert result.validated_data == valid_packet
    assert result.metadata == {"packet_id": "pkt-001"}


from unittest.mock import MagicMock, patch


# ID: 1378b721-3e06-49c9-849c-220de435e944
def test_ContextValidator_validate():
    validator = ContextValidator()
    validator._validate_header = MagicMock(return_value=[])
    validator._validate_phase = MagicMock(return_value=[])
    validator._validate_evidence = MagicMock(return_value=[])
    validator._validate_optional_sections = MagicMock(return_value=[])
    validator._validate_constraints = MagicMock(return_value=[])
    validator._validate_policy = MagicMock(return_value=[])
    validator._validate_provenance = MagicMock(return_value=[])

    packet = {
        "header": {"packet_id": "pkt-1"},
        "phase": "plan",
        "evidence": [],
        "constraints": {},
        "provenance": {},
    }
    for field in validator._REQUIRED_SECTIONS:
        packet.setdefault(field, {})

    with patch("shared.infrastructure.context.validator.logger") as mock_logger:
        result = validator.validate(packet)

    assert result.ok is True
    assert result.errors == []
    assert result.validated_data == packet
    assert result.metadata == {"packet_id": "pkt-1"}
    mock_logger.info.assert_called_once()
