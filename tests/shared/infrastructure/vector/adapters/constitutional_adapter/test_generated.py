from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.infrastructure.vector.adapters.constitutional_adapter import (
    ConstitutionalAdapter,
)


# ID: bbaadacd-c2aa-45a8-8759-c31d632720f9
def test_ConstitutionalAdapter():
    intent_repo = MagicMock()
    intent_repo.root = Path("/tmp/intent")
    ref = MagicMock()
    ref.path = Path("/tmp/intent/policies/arch/architecture/ddd.json")
    intent_repo.list_policies.return_value = [ref]
    intent_repo.load_document.return_value = {"id": "P-001", "title": "DDD"}

    fake_item = MagicMock()
    with patch(
        "shared.infrastructure.vector.adapters.constitutional_adapter.data_to_items",
        return_value=[fake_item],
    ) as mock_data_to_items:
        adapter = ConstitutionalAdapter(intent_repository=intent_repo)
        items = adapter.policies_to_items()

    intent_repo.initialize.assert_called_once_with()
    intent_repo.list_policies.assert_called_once_with()
    intent_repo.load_document.assert_called_once_with(ref.path)
    mock_data_to_items.assert_called_once_with(
        {"id": "P-001", "title": "DDD"},
        ref.path,
        "policy",
        key_root="policies",
        intent_root=intent_repo.root,
    )
    assert items == [fake_item]


# ID: 84f8c57b-c818-4555-b499-19d0871b393e
def test_ConstitutionalAdapter_policies_to_items():
    mock_repo = MagicMock()
    mock_repo.root = "/fake/intent"
    mock_repo.list_policies.return_value = ["policy_a", "policy_b"]

    with patch(
        "shared.infrastructure.vector.adapters.constitutional_adapter.get_intent_repository",
        return_value=mock_repo,
    ):
        adapter = ConstitutionalAdapter(intent_repository=mock_repo)

    expected_items = [MagicMock(name="item1"), MagicMock(name="item2")]
    adapter._process_policy_refs = MagicMock(return_value=expected_items)

    result = adapter.policies_to_items()

    mock_repo.initialize.assert_called_once()
    mock_repo.list_policies.assert_called_once()
    adapter._process_policy_refs.assert_called_once_with(
        ["policy_a", "policy_b"], doc_type="policy", key_root="policies"
    )
    assert result == expected_items


# ID: 8a0ac608-dc13-4d8e-abd3-9030360fdcd8
def test_ConstitutionalAdapter_patterns_to_items():
    mock_repo = MagicMock()
    mock_repo.root = "/tmp/intent"

    pattern_ref = MagicMock()
    pattern_ref.path = "/repo/context/architecture/patterns/clean_arch.md"
    other_ref = MagicMock()
    other_ref.path = "/repo/context/decisions/adr-001.md"

    mock_repo.list_policies.return_value = [pattern_ref, other_ref]

    with patch(
        "shared.infrastructure.vector.adapters.constitutional_adapter.get_intent_repository",
        return_value=mock_repo,
    ):
        adapter = ConstitutionalAdapter(intent_repository=mock_repo)

    expected_item = MagicMock()
    with patch.object(
        adapter, "_process_policy_refs", return_value=[expected_item]
    ) as mock_process:
        result = adapter.patterns_to_items()

    assert result == [expected_item]
    mock_process.assert_called_once_with(
        [pattern_ref],
        doc_type="pattern",
        key_root="policies",
    )
    mock_repo.initialize.assert_called_once()
    mock_repo.list_policies.assert_called_once()
