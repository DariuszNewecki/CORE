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
