from __future__ import annotations

from shared.infrastructure.intent.audit_ingest_config import AuditIngestConfig


# ID: 2b8e55bb-227b-43b0-9e07-22492615adfc
def test_AuditIngestConfig():
    config = AuditIngestConfig()

    assert config.quality_ingest_cap == 25
    assert config.enabled_rules == []

    custom = AuditIngestConfig(
        quality_ingest_cap=10, enabled_rules=["rule-a", "rule-b"]
    )

    assert custom.quality_ingest_cap == 10
    assert custom.enabled_rules == ["rule-a", "rule-b"]


from unittest.mock import MagicMock, patch


# ID: 8bcb90f9-bbcf-4231-b306-6985263b4875
def test_load_audit_ingest_config():
    from shared.infrastructure.intent.audit_ingest_config import (
        load_audit_ingest_config,
    )

    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = "/repo/enforcement/config/audit_ingest.yaml"
    mock_repo.load_document.return_value = {
        "quality_ingest_cap": 10,
        "enabled_rules": ["rule_a", "rule_b"],
    }

    with patch(
        "shared.infrastructure.intent.audit_ingest_config.get_intent_repository",
        return_value=mock_repo,
    ):
        config = load_audit_ingest_config()

    assert config.quality_ingest_cap == 10
    assert list(config.enabled_rules) == ["rule_a", "rule_b"]
    mock_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/audit_ingest.yaml"
    )
    mock_repo.load_document.assert_called_once_with(
        "/repo/enforcement/config/audit_ingest.yaml"
    )
