from __future__ import annotations

import ast

from shared.infrastructure.context.builder import ScopeTracker


# ID: 5ec0bfdc-0b71-421f-891f-215d5e2b8360
def test_ScopeTracker():
    source = (
        "class Foo:\n"
        '    """Foo docstring."""\n'
        "\n"
        "    def bar(self, x):\n"
        '        """Bar docstring."""\n'
        "        return x\n"
        "\n"
        "async def baz():\n"
        "    return 42\n"
    )

    tracker = ScopeTracker(source)
    tree = ast.parse(source)
    tracker.visit(tree)

    names = [s["name"] for s in tracker.symbols]
    assert names == ["Foo", "bar", "baz"]

    by_name = {s["name"]: s for s in tracker.symbols}

    foo = by_name["Foo"]
    assert foo["qualname"] == "Foo"
    assert foo["signature"] == "class Foo:"
    assert foo["docstring"] == "Foo docstring."
    assert "class Foo:" in foo["code"]

    bar = by_name["bar"]
    assert bar["qualname"] == "Foo.bar"
    assert bar["signature"].strip() == "def bar(self, x):"
    assert bar["docstring"] == "Bar docstring."
    assert "return x" in bar["code"]

    baz = by_name["baz"]
    assert baz["qualname"] == "baz"
    assert baz["signature"].strip() == "async def baz():"
    assert baz["docstring"] == ""
    assert "return 42" in baz["code"]

    assert tracker.stack == []


from unittest.mock import MagicMock


# ID: fd697e81-a804-4c9b-ab31-75f256abbc9f
def test_ScopeTracker_visit_ClassDef():
    tracker = ScopeTracker(source="example.py")

    tree = ast.parse("class MyClass:\n    x = 1\n")
    class_node = tree.body[0]

    tracker._add_symbol = MagicMock()

    tracker.visit_ClassDef(class_node)

    tracker._add_symbol.assert_called_once_with(class_node)
    assert len(tracker.stack) == 0
    assert tracker.stack == []


# ID: a386ab47-fc1b-430e-9fd5-f9b1aa994be9
def test_ScopeTracker_visit_FunctionDef():
    source = "def foo():\n    pass\n"
    tracker = ScopeTracker(source)
    tree = ast.parse(source)
    func_node = tree.body[0]

    tracker.visit_FunctionDef(func_node)

    assert len(tracker.symbols) >= 1
    assert any(
        sym.get("name") == "foo" or sym.get("symbol") == "foo"
        for sym in tracker.symbols
    )


# ID: 9271640e-12b8-4b39-9a11-73f17ad9abc3
def test_ScopeTracker_visit_AsyncFunctionDef():
    from shared.infrastructure.context.builder import ScopeTracker

    source = "async def foo():\n    pass\n"
    tree = ast.parse(source)
    tracker = ScopeTracker(source)

    async_func_node = tree.body[0]
    tracker.visit_AsyncFunctionDef(async_func_node)

    assert len(tracker.symbols) >= 1
    symbol = tracker.symbols[0]
    assert symbol["name"] == "foo"


from unittest.mock import patch


# ID: 4c19bf56-06ab-4c52-b4bf-4e708b371d6e
def test_ContextBuilder():
    from shared.infrastructure.context.builder import ContextBuilder

    with patch(
        "shared.infrastructure.context.builder.get_intent_repository",
        return_value=MagicMock(),
    ):
        db_provider = MagicMock()
        vector_provider = MagicMock()
        ast_provider = MagicMock()
        config = {"some_key": "some_value"}

        builder = ContextBuilder(
            db_provider=db_provider,
            vector_provider=vector_provider,
            ast_provider=ast_provider,
            config=config,
        )

        assert builder.db is db_provider
        assert builder.vectors is vector_provider
        assert builder.ast is ast_provider
        assert builder.config == config
        assert builder.workspace is None
        assert builder.intent is not None

        # Verify config defaults to empty dict when None
        builder_none_cfg = ContextBuilder(
            db_provider=None,
            vector_provider=None,
            ast_provider=None,
            config=None,
        )
        assert builder_none_cfg.config == {}


from unittest.mock import AsyncMock

import pytest

from shared.infrastructure.context.builder import ContextBuilder


@pytest.mark.asyncio
# ID: aa2c6cea-7064-43e3-a78e-95c4e0188518
async def test_ContextBuilder_build():
    db_provider = MagicMock()
    vector_provider = MagicMock()
    ast_provider = MagicMock()

    with patch(
        "shared.infrastructure.context.builder.get_intent_repository",
        return_value=MagicMock(),
    ):
        builder = ContextBuilder(
            db_provider=db_provider,
            vector_provider=vector_provider,
            ast_provider=ast_provider,
            config={"some": "config"},
            workspace=None,
        )

    request = MagicMock()
    request.goal = "test goal"
    request.trigger = "test trigger"
    request.phase = "test phase"
    request.workflow_id = "wf-1"
    request.stage_id = "st-1"
    request.target_files = ["file.py"]
    request.target_symbols = ["symbol"]
    request.target_paths = ["path/"]
    request.include_constitution = False
    request.include_policy = True
    request.include_symbols = True
    request.include_vectors = True
    request.include_runtime = True

    builder._load_truth = AsyncMock(return_value=MagicMock())
    builder._select_providers = MagicMock(return_value=["ast", "vectors", "db"])
    builder._build_header = MagicMock(return_value={"key": "value"})
    builder._build_policy_context = MagicMock(return_value={"policy": True})
    builder._build_constraints = MagicMock(return_value={"constraints": []})
    builder._gather_ast_evidence = AsyncMock(
        return_value=[{"source": "ast", "tokens_est": 10}]
    )
    builder._gather_vector_evidence = AsyncMock(
        return_value=[{"source": "vectors", "tokens_est": 20}]
    )
    builder._gather_db_evidence = AsyncMock(
        return_value=[{"source": "db", "tokens_est": 30}]
    )
    builder._finalize_evidence = MagicMock(side_effect=lambda evidence, req: evidence)
    builder._build_runtime_context = MagicMock(return_value={"runtime": "ok"})
    builder._build_layer_constraints = MagicMock(return_value={"layers": []})

    with patch(
        "shared.infrastructure.context.builder.ContextSerializer.compute_cache_key",
        return_value="cache-key-123",
    ):
        result = await builder.build(request)

    assert result["header"] == {"key": "value"}
    assert result["phase"] == "test phase"
    assert result["constitution"] == {}
    assert result["policy"] == {"policy": True}
    assert result["constraints"] == {"constraints": []}
    assert result["runtime"] == {"runtime": "ok"}
    assert result["layer_constraints"] == {"layers": []}
    assert len(result["evidence"]) == 3
    assert result["provenance"]["cache_key"] == "cache-key-123"
    assert result["provenance"]["providers"] == ["ast", "vectors", "db"]
    assert result["provenance"]["build_stats"]["evidence_total"] == 3
    assert result["provenance"]["build_stats"]["tokens_total"] == 60
