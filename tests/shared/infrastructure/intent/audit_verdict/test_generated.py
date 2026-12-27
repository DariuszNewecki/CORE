from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: d3dd21da-4d95-4bbd-bc05-aeb69ce06375
def test_load_audit_verdict_policy():
    from shared.infrastructure.intent.audit_verdict import (
        load_audit_verdict_policy,
    )

    config = {
        "categories": ["high"],
        "thresholds": [1],
    }
    floor = {
        "categories": ["floor_category"],
        "thresholds": [2],
    }
    expected = {
        "categories": ["high", "floor_category"],
        "thresholds": [1, 2],
    }
    merged_config = MagicMock(return_value=expected)

    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = "resolved/config/path.yaml"
    mock_repo.load_document.return_value = config

    with (
        patch(
            "shared.infrastructure.intent.intent_repository.get_intent_repository",
            return_value=mock_repo,
        ),
        patch(
            "shared.infrastructure.intent.audit_verdict._validate_policy"
        ) as mock_validate,
        patch(
            "shared.infrastructure.intent.audit_verdict._load_floor_policy",
            return_value=floor,
        ) as mock_load_floor,
        patch(
            "shared.infrastructure.intent.audit_verdict._apply_floor",
            merged_config,
        ) as mock_apply_floor,
    ):
        result = load_audit_verdict_policy()

    mock_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/audit_verdict.yaml"
    )
    mock_repo.load_document.assert_called_once_with("resolved/config/path.yaml")
    mock_validate.assert_called_once_with(config)
    mock_load_floor.assert_called_once_with()
    mock_apply_floor.assert_called_once_with(config, floor)
    assert result == expected


from shared.infrastructure.intent.audit_verdict import law_drift_degrades


# ID: 9f0730c3-a96b-415e-bc13-9a038bc6a10d
def test_law_drift_degrades():
    policy = {"degraded_on": ["law_drift"]}

    # drift relationship and unknown relationship both degrade
    assert law_drift_degrades(policy, "DRIFT") is True
    assert law_drift_degrades(policy, "UNKNOWN") is True
    assert law_drift_degrades(policy, None) is True

    # a matching law of record does not degrade
    assert law_drift_degrades(policy, "MATCH") is False

    # policy without law_drift in degraded_on never degrades
    assert law_drift_degrades({"degraded_on": ["other"]}, "DRIFT") is False

    # error sentinel forces DEGRADED already, so drift does not additionally degrade
    assert (
        law_drift_degrades({"_error": "boom", "degraded_on": ["law_drift"]}, "DRIFT")
        is False
    )
