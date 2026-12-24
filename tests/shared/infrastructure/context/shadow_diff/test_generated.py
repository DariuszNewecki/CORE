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


# ID: c6bc0ab5-b810-45c7-a482-28ea4d4f2d45
def test_ShadowDiff_changed_signatures():
    disk_graph = {
        "symbols": {
            "mod.func_a": {
                "name": "func_a",
                "file_path": "mod.py",
                "parameters": [{"name": "x"}, {"name": "y"}],
            },
            "mod.func_b": {
                "name": "func_b",
                "file_path": "mod.py",
                "parameters": [{"name": "z"}],
            },
        }
    }
    shadow_graph = {
        "symbols": {
            "mod.func_a": {
                "name": "func_a",
                "file_path": "mod.py",
                "parameters": [{"name": "x"}, {"name": "z"}],
            },
            "mod.func_b": {
                "name": "func_b",
                "file_path": "mod.py",
                "parameters": [{"name": "z"}],
            },
        }
    }

    diff = ShadowDiff(disk_graph, shadow_graph)
    deltas = diff.changed_signatures()

    assert len(deltas) == 1
    delta = deltas[0]
    assert delta.symbol_path == "mod.func_a"
    assert delta.name == "func_a"
    assert delta.file_path == "mod.py"
    assert delta.disk_parameters == ({"name": "x"}, {"name": "y"})
    assert delta.shadow_parameters == ({"name": "x"}, {"name": "z"})


from unittest.mock import patch


# ID: 2329f2e0-106e-4bc5-8df2-113f95778dbc
def test_ShadowDiff_removed_symbols():
    disk_graph = {
        "symbols": {
            "k1": {"name": "foo", "symbol_path": "a/b/foo"},
            "k2": {"name": "bar", "symbol_path": "a/b/bar"},
        }
    }
    shadow_graph = {
        "symbols": {
            "k2": {"name": "bar", "symbol_path": "a/b/bar"},
        }
    }

    diff = ShadowDiff(disk_graph, shadow_graph)

    with patch.object(
        diff,
        "_to_ref",
        side_effect=lambda key, data: MagicMock(
            symbol_path=data.get("symbol_path", "")
        ),
    ) as mock_to_ref:
        result = diff.removed_symbols()

    assert len(result) == 1
    mock_to_ref.assert_called_once_with("k1", disk_graph["symbols"]["k1"])


# ID: 3c591aa1-106c-4970-8676-af8d21895589
def test_ShadowDiff_added_symbols():
    disk_graph = {
        "symbols": {
            "key_a": {"name": "alpha"},
            "key_b": {"name": "beta"},
        }
    }
    shadow_graph = {
        "symbols": {
            "key_b": {"name": "beta"},
            "key_c": {"name": "gamma"},
        }
    }

    diff = ShadowDiff(disk_graph, shadow_graph)
    result = diff.added_symbols()

    assert len(result) == 1


from shared.infrastructure.context.shadow_diff import SymbolRef


# ID: e215accb-bce2-44fe-9117-9b2f930f3b06
def test_SymbolRef():
    ref = SymbolRef(
        symbol_path="src/app/main.py::main",
        name="main",
        file_path="src/app/main.py",
        kind="function",
    )

    assert ref.symbol_path == "src/app/main.py::main"
    assert ref.name == "main"
    assert ref.file_path == "src/app/main.py"
    assert ref.kind == "function"


from shared.infrastructure.context.shadow_diff import SignatureDelta


# ID: 09d87a3f-c1be-4443-82b0-a99ddfe96635
def test_SignatureDelta():
    delta = SignatureDelta(
        symbol_path="pkg.mod.func",
        name="func",
        file_path="pkg/mod.py",
        disk_parameters=("a", "b"),
        shadow_parameters=("a", "b", "c"),
    )

    assert delta.symbol_path == "pkg.mod.func"
    assert delta.name == "func"
    assert delta.file_path == "pkg/mod.py"
    assert delta.disk_parameters == ("a", "b")
    assert delta.shadow_parameters == ("a", "b", "c")


from shared.infrastructure.context.shadow_diff import OrphanedCaller


# ID: 98577de6-3155-4c80-b9e8-4a35859db21e
def test_OrphanedCaller():
    caller = OrphanedCaller(
        caller_symbol_path="shared.infrastructure.context.shadow_diff.OrphanedCaller",
        caller_name="OrphanedCaller",
        caller_file_path="src/shared/infrastructure/context/shadow_diff.py",
        orphaned_call="missing_repo_symbol",
    )

    assert (
        caller.caller_symbol_path
        == "shared.infrastructure.context.shadow_diff.OrphanedCaller"
    )
    assert caller.caller_name == "OrphanedCaller"
    assert caller.caller_file_path == "src/shared/infrastructure/context/shadow_diff.py"
    assert caller.orphaned_call == "missing_repo_symbol"


# ID: 4ce9f0c2-8d27-472f-8d81-c6c7e148943d
def test_ShadowDiff():
    disk_graph = {
        "metadata": {},
        "symbols": {
            "a.py::foo": {
                "name": "foo",
                "type": "function",
                "file_path": "a.py",
                "parameters": [{"name": "x"}],
                "calls": [],
            },
            "a.py::bar": {
                "name": "bar",
                "type": "function",
                "file_path": "a.py",
                "parameters": [],
                "calls": [],
            },
            "a.py::removed": {
                "name": "removed",
                "type": "function",
                "file_path": "a.py",
                "parameters": [],
                "calls": [],
            },
        },
    }

    shadow_graph = {
        "metadata": {},
        "symbols": {
            "a.py::foo": {
                "name": "foo",
                "type": "function",
                "file_path": "a.py",
                "parameters": [{"name": "x"}, {"name": "y"}],
                "calls": ["removed"],
            },
            "a.py::bar": {
                "name": "bar",
                "type": "function",
                "file_path": "a.py",
                "parameters": [],
                "calls": [],
            },
            "a.py::added": {
                "name": "added",
                "type": "function",
                "file_path": "a.py",
                "parameters": [],
                "calls": [],
            },
        },
    }

    diff = ShadowDiff(disk_graph, shadow_graph)

    added = diff.added_symbols()
    assert [r.symbol_path for r in added] == ["a.py::added"]
    assert added[0].name == "added"
    assert added[0].kind == "function"

    removed = diff.removed_symbols()
    assert [r.symbol_path for r in removed] == ["a.py::removed"]
    assert removed[0].name == "removed"

    changed = diff.changed_signatures()
    assert [d.symbol_path for d in changed] == ["a.py::foo"]
    assert changed[0].disk_parameters == ({"name": "x"},)
    assert changed[0].shadow_parameters == ({"name": "x"}, {"name": "y"})

    orphans = diff.orphaned_callers()
    assert len(orphans) == 1
    assert orphans[0].caller_symbol_path == "a.py::foo"
    assert orphans[0].orphaned_call == "removed"

    assert diff.is_empty() is False


# ID: 0ab1b973-a232-4c1b-b291-f0bfd8aa6b2b
def test_ShadowDiff_empty():
    graph = {
        "metadata": {},
        "symbols": {
            "a.py::foo": {
                "name": "foo",
                "type": "function",
                "file_path": "a.py",
                "parameters": [{"name": "x"}],
                "calls": ["other"],
            },
            "a.py::other": {
                "name": "other",
                "type": "function",
                "file_path": "a.py",
                "parameters": [],
                "calls": [],
            },
        },
    }

    diff = ShadowDiff(graph, graph)

    assert diff.added_symbols() == []
    assert diff.removed_symbols() == []
    assert diff.changed_signatures() == []
    assert diff.orphaned_callers() == []
    assert diff.is_empty() is True
