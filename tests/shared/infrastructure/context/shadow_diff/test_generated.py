from __future__ import annotations

from unittest.mock import MagicMock

from shared.infrastructure.context.shadow_diff import ShadowDiff


# ID: 2cb49602-0eb8-41bf-bf53-018957bf79b6
def test_ShadowDiff_is_empty():
    disk_graph = {"symbols": {"a": {"name": "alpha", "signature": "()"}}}
    shadow_graph = {"symbols": {"a": {"name": "alpha", "signature": "()"}}}
    diff = ShadowDiff(disk_graph, shadow_graph)

    diff.added_symbols = MagicMock(return_value=[])
    diff.removed_symbols = MagicMock(return_value=[])
    diff.changed_signatures = MagicMock(return_value=[])
    diff.orphaned_callers = MagicMock(return_value=[])

    assert diff.is_empty() is True
