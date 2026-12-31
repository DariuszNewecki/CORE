from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

from body.analyzers.file_analyzer import FileAnalyzer


# ID: eaf36383-26fe-4ba9-901c-2d388d8e3c6e
def test_FileAnalyzer(tmp_path):
    # --- Failure case 1: no context / no git_service -> early return ---
    analyzer = FileAnalyzer(context=None)
    res = asyncio.run(analyzer.execute("whatever.py"))
    assert res.ok is False
    assert res.confidence == 0.0
    assert "CoreContext with git_service" in res.data["error"]

    # Build a context whose git_service.repo_path -> tmp_path
    ctx = SimpleNamespace(git_service=SimpleNamespace(repo_path=tmp_path))
    analyzer = FileAnalyzer(context=ctx)

    # --- Failure case 2: file does not exist ---
    res = asyncio.run(analyzer.execute("missing_file.py"))
    assert res.ok is False
    assert res.confidence == 0.0
    assert "File not found" in res.data["error"]

    # --- Failure case 3: syntax error ---
    (tmp_path / "bad_syntax.py").write_text("def oops(:\n", encoding="utf-8")
    res = asyncio.run(analyzer.execute("bad_syntax.py"))
    assert res.ok is False
    assert res.confidence == 0.0
    assert "Syntax error" in res.data["error"]

    # --- Failure case 4: generic exception during read/parse (caught by except Exception) ---
    err_file = tmp_path / "boom.py"
    err_file.write_text("x = 1\n", encoding="utf-8")
    with patch(
        "body.analyzers.file_analyzer.ast.parse", side_effect=RuntimeError("kaboom")
    ):
        res = asyncio.run(analyzer.execute("boom.py"))
    assert res.ok is False
    assert res.confidence == 0.0
    assert res.data["error"] == "kaboom"

    # --- Normal case: SQLAlchemy model classification ---
    (tmp_path / "model.py").write_text(
        "from sqlalchemy.orm import Mapped\nclass User(Base):\n    pass\n",
        encoding="utf-8",
    )
    res = asyncio.run(analyzer.execute("model.py"))
    assert res.ok is True
    assert res.data["file_type"] == "sqlalchemy_model"
    assert res.data["has_sqlalchemy"] is True
    assert res.data["has_async"] is False
    assert res.data["class_count"] == 1
    assert res.data["function_count"] == 0
    assert res.confidence == 0.95
    assert res.next_suggested == "symbol_extractor"
    assert res.metadata["file_path"] == "model.py"
    assert res.metadata["total_definitions"] == 1
    assert "sqlalchemy_model" in res.metadata["rationale"]

    # --- Normal case: async module classification ---
    (tmp_path / "async_mod.py").write_text(
        "async def a():\n    pass\nasync def b():\n    pass\n",
        encoding="utf-8",
    )
    res = asyncio.run(analyzer.execute("async_mod.py"))
    assert res.ok is True
    assert res.data["file_type"] == "async_module"
    assert res.data["has_async"] is True
    assert res.data["function_count"] == 0
    assert res.confidence == 0.90

    # --- Normal case: class_module classification ---
    (tmp_path / "cls_mod.py").write_text(
        "class A:\n    pass\n",
        encoding="utf-8",
    )
    res = asyncio.run(analyzer.execute("cls_mod.py"))
    assert res.ok is True
    assert res.data["file_type"] == "class_module"
    assert res.data["class_count"] == 1
    assert res.confidence == 0.85

    # --- Normal case: function_module classification ---
    (tmp_path / "fn_mod.py").write_text(
        "def f():\n    pass\n",
        encoding="utf-8",
    )
    res = asyncio.run(analyzer.execute("fn_mod.py"))
    assert res.ok is True
    assert res.data["file_type"] == "function_module"
    assert res.data["function_count"] == 1
    assert res.confidence == 0.85

    # --- Normal case: mixed_module classification ---
    (tmp_path / "mixed.py").write_text(
        "class C:\n    pass\ndef g():\n    pass\n",
        encoding="utf-8",
    )
    res = asyncio.run(analyzer.execute("mixed.py"))
    assert res.ok is True
    assert res.data["file_type"] == "mixed_module"
    assert res.data["class_count"] == 1
    assert res.data["function_count"] == 1
    assert res.confidence == 0.60
