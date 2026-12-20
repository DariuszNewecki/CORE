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




# ID: a84132cb-6c82-475c-b4b4-6067c800b79f
def test_shadow_diff_orphaned_callers():
    disk_graph = {
        "symbols": {
            "pkg/a.py::foo": {"name": "foo", "file_path": "pkg/a.py"},
            "pkg/b.py::bar": {"name": "bar", "file_path": "pkg/b.py"},
        }
    }
    shadow_graph = {
        "symbols": {
            "pkg/b.py::bar": {
                "name": "bar",
                "file_path": "pkg/b.py",
                "calls": ["foo", "bar", "print", ""],
            }
        }
    }

    diff = ShadowDiff(disk_graph, shadow_graph)
    result = diff.orphaned_callers()

    assert len(result) == 1
    orphan = result[0]
    assert orphan.caller_symbol_path == "pkg/b.py::bar"
    assert orphan.caller_name == "bar"
    assert orphan.caller_file_path == "pkg/b.py"
    assert orphan.orphaned_call == "foo"
