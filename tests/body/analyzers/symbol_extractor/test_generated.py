from __future__ import annotations


# ID: 7f615f48-569f-42a5-943b-7f2b009ee7c2
def test_SymbolMetadata():
    from body.analyzers.symbol_extractor import SymbolMetadata

    meta = SymbolMetadata(
        name="run",
        qualname="MyWorker.run",
        symbol_path="src/body/workers/my_worker.py::MyWorker.run",
        type="async_function",
        line_number=42,
        docstring="Run the worker.",
        is_public=True,
        complexity="medium",
        parameters=["self", "core"],
        decorators=["@declared"],
    )

    assert meta.name == "run"
    assert meta.qualname == "MyWorker.run"
    assert meta.symbol_path == "src/body/workers/my_worker.py::MyWorker.run"
    assert meta.type == "async_function"
    assert meta.line_number == 42
    assert meta.docstring == "Run the worker."
    assert meta.is_public is True
    assert meta.complexity == "medium"
    assert meta.parameters == ["self", "core"]
    assert meta.decorators == ["@declared"]

    # docstring is optional and may be None
    no_doc = SymbolMetadata(
        name="helper",
        qualname="_helper",
        symbol_path="src/body/analyzers/helpers.py::_helper",
        type="function",
        line_number=3,
        docstring=None,
        is_public=False,
        complexity="low",
        parameters=[],
        decorators=[],
    )

    assert no_doc.docstring is None
    assert no_doc.is_public is False
    assert no_doc.complexity == "low"
    assert no_doc.parameters == []
    assert no_doc.decorators == []

    # Required keyword arguments are enforced (constructor contract)
    try:
        SymbolMetadata(name="missing_fields")  # type: ignore[call-arg]
    except TypeError:
        pass
    else:
        raise AssertionError("SymbolMetadata should require all fields")

    # Dataclass exposes field metadata consistent with the Knowledge Graph schema
    fields = set(meta.__dataclass_fields__.keys())
    expected_fields = {
        "name",
        "qualname",
        "symbol_path",
        "type",
        "line_number",
        "docstring",
        "is_public",
        "complexity",
        "parameters",
        "decorators",
    }
    assert fields == expected_fields


import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

from body.analyzers.symbol_extractor import SymbolExtractor


# ID: 75461ccd-e2bf-4c47-b3fa-8dc64d02f2f3
def test_SymbolExtractor(tmp_path):
    src = tmp_path / "mod.py"
    src.write_text(
        "def public_func(a, b):\n"
        "    '''doc'''\n"
        "    return a + b\n"
        "\n"
        "def _private_func():\n"
        "    return 1\n"
        "\n"
        "class PublicClass:\n"
        "    def m1(self):\n"
        "        pass\n"
        "    def m2(self):\n"
        "        pass\n"
        "\n"
        "class _PrivateClass:\n"
        "    pass\n",
        encoding="utf-8",
    )

    git_service = SimpleNamespace(repo_path=tmp_path)
    context = SimpleNamespace(git_service=git_service)
    extractor = SymbolExtractor(context=context)

    # 1. success path, private symbols filtered
    result = asyncio.run(extractor.execute("mod.py"))
    assert result.ok is True
    assert result.confidence == 1.0
    symbols = result.data["symbols"]
    names = sorted(s["name"] for s in symbols)
    assert names == ["PublicClass", "public_func"]
    assert result.data["total_count"] == 2
    assert result.data["public_count"] == 2
    assert result.data["class_count"] == 1
    assert result.data["function_count"] == 1
    assert result.next_suggested == "test_strategist"
    assert result.metadata["file_path"] == "mod.py"

    func_meta = next(s for s in symbols if s["name"] == "public_func")
    assert func_meta["type"] == "function"
    assert func_meta["parameters"] == ["a", "b"]
    assert func_meta["docstring"] == "doc"
    assert func_meta["symbol_path"] == "mod.py::public_func"
    assert func_meta["complexity"] == "low"
    cls_meta = next(s for s in symbols if s["name"] == "PublicClass")
    assert cls_meta["type"] == "class"
    assert cls_meta["complexity"] == "low"

    # include_private=True surfaces everything, sorted
    res_priv = asyncio.run(extractor.execute("mod.py", include_private=True))
    assert res_priv.ok is True
    priv_names = sorted(s["name"] for s in res_priv.data["symbols"])
    assert priv_names == [
        "PublicClass",
        "_PrivateClass",
        "_private_func",
        "public_func",
    ]
    assert res_priv.data["public_count"] == 2
    assert res_priv.data["total_count"] == 4

    # 2. failure: no context
    no_ctx = SymbolExtractor(context=None)
    r = asyncio.run(no_ctx.execute("mod.py"))
    assert r.ok is False
    assert r.confidence == 0.0
    assert "requires CoreContext" in r.data["error"]

    # 3. failure: context without git_service
    no_git = SymbolExtractor(context=SimpleNamespace(git_service=None))
    r2 = asyncio.run(no_git.execute("mod.py"))
    assert r2.ok is False
    assert "requires CoreContext" in r2.data["error"]

    # 4. failure: file missing
    missing = asyncio.run(extractor.execute("does_not_exist.py"))
    assert missing.ok is False
    assert missing.data["error"] == "File not found: does_not_exist.py"

    # 5. test files skipped
    (tmp_path / "test_foo.py").write_text("def helper():\n    pass\n", encoding="utf-8")
    skipped = asyncio.run(extractor.execute("test_foo.py"))
    assert skipped.ok is True
    assert skipped.data["symbols"] == []
    assert skipped.data["skipped"] is True
    assert skipped.data["reason"] == "is_test_file"

    (tmp_path / "foo_test.py").write_text("def helper():\n    pass\n", encoding="utf-8")
    skipped2 = asyncio.run(extractor.execute("foo_test.py"))
    assert skipped2.data.get("skipped") is True
    assert skipped2.data.get("reason") == "is_test_file"

    # 6. syntax error caught
    (tmp_path / "broken.py").write_text("def oops(:\n    pass\n", encoding="utf-8")
    syntax_res = asyncio.run(extractor.execute("broken.py"))
    assert syntax_res.ok is False
    assert syntax_res.confidence == 0.0
    assert "Syntax error in broken.py" in syntax_res.data["error"]

    # 7. generic exception caught
    failing = SymbolExtractor(context=context)
    failing._extract_symbols = MagicMock(side_effect=RuntimeError("boom"))
    gen_res = asyncio.run(failing.execute("mod.py"))
    assert gen_res.ok is False
    assert gen_res.data["error"] == "boom"
    failing._extract_symbols.assert_called_once()
