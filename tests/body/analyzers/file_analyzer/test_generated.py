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


from unittest.mock import MagicMock

import pytest


@pytest.mark.asyncio
# ID: be00aafc-b15b-454e-8b58-259494f021e0
async def test_FileAnalyzer_execute(tmp_path):
    # --- 1. Missing context / git_service early return ---
    analyzer_no_ctx = FileAnalyzer(context=None)
    result = await analyzer_no_ctx.execute("some_file.py")
    assert result.ok is False
    assert result.confidence == 0.0
    assert "requires CoreContext with git_service" in result.data["error"]

    ctx_no_git = MagicMock()
    ctx_no_git.git_service = None
    analyzer_no_git = FileAnalyzer(context=ctx_no_git)
    result = await analyzer_no_git.execute("some_file.py")
    assert result.ok is False
    assert result.confidence == 0.0
    assert "requires CoreContext with git_service" in result.data["error"]

    # --- 2. File not found ---
    ctx = MagicMock()
    ctx.git_service.repo_path = tmp_path
    analyzer = FileAnalyzer(context=ctx)

    result = await analyzer.execute("missing.py")
    assert result.ok is False
    assert result.confidence == 0.0
    assert "File not found" in result.data["error"]

    # --- 3. Syntax error ---
    bad = tmp_path / "bad.py"
    bad.write_text("def broken(:\n    pass\n", encoding="utf-8")

    result = await analyzer.execute("bad.py")
    assert result.ok is False
    assert result.confidence == 0.0
    assert "Syntax error" in result.data["error"]
    assert "bad.py" in result.data["error"]

    # --- 4. Generic exception (read_text raises) ---
    class _Unreadable:
        def __init__(self, inner):
            self._inner = inner

        def __truediv__(self, other):
            return _Unreadable(self._inner / other)

        # ID: e835c0d0-e514-4066-a425-2eabdd167879
        def resolve(self):
            return self

        # ID: 7d8681bf-6221-4f7d-abc0-3819a3642794
        def exists(self):
            return True

        # ID: 35f29363-bd19-44df-b1e7-d382d8be4e5f
        def read_text(self, encoding=None):
            raise RuntimeError("boom reading file")

    ctx_boom = MagicMock()
    ctx_boom.git_service.repo_path = _Unreadable(tmp_path)
    analyzer_boom = FileAnalyzer(context=ctx_boom)
    result = await analyzer_boom.execute("anything.py")
    assert result.ok is False
    assert result.confidence == 0.0
    assert result.data["error"] == "boom reading file"

    # --- 5. Normal case: classify a file with sqlalchemy + async ---
    good = tmp_path / "good.py"
    good_code = (
        "from sqlalchemy import Column\n"
        "class Foo:\n"
        "    pass\n"
        "async def bar():\n"
        "    if True:\n"
        "        for i in range(3):\n"
        "            pass\n"
    )
    good.write_text(good_code, encoding="utf-8")

    analyzer._analyze_ast = MagicMock(
        return_value={
            "has_sqlalchemy": True,
            "has_async": True,
            "class_count": 1,
            "function_count": 1,
            "complexity": 3,
            "total_definitions": 2,
        }
    )
    analyzer._classify_file = MagicMock(return_value=("service", 0.75))

    result = await analyzer.execute("good.py")
    assert result.ok is True
    assert result.data["file_type"] == "service"
    assert result.data["has_sqlalchemy"] is True
    assert result.data["has_async"] is True
    assert result.data["class_count"] == 1
    assert result.data["function_count"] == 1
    assert result.data["complexity"] == 3
    assert result.confidence == 0.75
    assert result.next_suggested == "symbol_extractor"
    assert result.metadata["file_path"] == "good.py"
    assert result.metadata["line_count"] == len(good_code.splitlines())
    assert result.metadata["total_definitions"] == 2
    assert "good.py" in result.metadata["rationale"]
    assert "service" in result.metadata["rationale"]
    assert result.metadata["decision_context"]["agent"] == "FileAnalyzer"
    assert result.metadata["decision_context"]["decision_type"] == "file_classification"
    assert result.metadata["decision_context"]["has_sqlalchemy"] is True
    assert result.metadata["decision_context"]["has_async"] is True
    assert result.metadata["decision_context"]["definitions"] == 2
    assert result.duration_sec >= 0.0
