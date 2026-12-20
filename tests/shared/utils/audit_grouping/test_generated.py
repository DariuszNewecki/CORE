from __future__ import annotations

from unittest.mock import MagicMock

from shared.utils.audit_grouping import get_max_severity


# ID: ec3d2ef6-a036-4009-be43-f66bcedb061c
def test_get_max_severity() -> None:
    from shared.utils.audit_grouping import SEVERITY_ORDER

    severities = list(SEVERITY_ORDER.keys())
    high = severities[1]
    low = severities[3]
    block = severities[0]

    low_group = MagicMock()
    low_group.severity = low
    low_group.count = 3

    high_group = MagicMock()
    high_group.severity = high
    high_group.count = 1

    empty_block_group = MagicMock()
    empty_block_group.severity = block
    empty_block_group.count = 0

    assert get_max_severity([low_group, high_group, empty_block_group]) == high
    assert get_max_severity([]) is None
    assert get_max_severity([empty_block_group]) is None
