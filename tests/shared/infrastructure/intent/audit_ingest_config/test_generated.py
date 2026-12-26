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
