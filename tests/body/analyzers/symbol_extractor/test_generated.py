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
