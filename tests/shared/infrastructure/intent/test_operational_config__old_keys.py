# tests/shared/infrastructure/intent/test_operational_config__old_keys.py
"""A project whose config still has the withdrawn ADR-082 D3 keys keeps loading."""

from __future__ import annotations

from shared.infrastructure.intent.operational_config import (
    BlackboardConfig,
    _load_from_sec,
)


def test_withdrawn_keys_are_ignored_and_the_rest_is_read() -> None:
    config = _load_from_sec(
        {
            "delegate_finding_ttl_days": 7,
            "delegate_finding_subjects": ["coherence.repo_artifacts.drift"],
            "remediation_cap_n": 5,
        },
        BlackboardConfig,
    )
    assert config.remediation_cap_n == 5
    assert not hasattr(config, "delegate_finding_ttl_days")
