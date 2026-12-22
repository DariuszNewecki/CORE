from __future__ import annotations

from shared.utils.test_gen_utils import strip_leading_future_imports


# ID: d936e3d0-1285-4e55-816c-780b0fe0621f
def test_strip_leading_future_imports():
    code = "from __future__ import annotations\nfrom __future__ import division\n\ndef foo():\n    return 1\n"
    result = strip_leading_future_imports(code)
    assert "from __future__" not in result
    assert "def foo():" in result
    assert "return 1" in result


from shared.utils.test_gen_utils import extract_from_fences


# ID: be2a2a8f-ace8-4ade-aba6-e7e06e344988
def test_extract_from_fences():
    raw = "Here is the code:\n```python\ndef add(a, b):\n    return a + b\n```\nDone."
    result = extract_from_fences(raw)
    assert result == "def add(a, b):\n    return a + b"


from shared.utils.test_gen_utils import derive_module_path


# ID: 93def498-728d-4442-80e7-f6623d69907a
def test_derive_module_path():
    assert derive_module_path("src/will/workers/foo.py") == "will.workers.foo"


from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.utils.test_gen_utils import extract_referenced_module_constants


# ID: 1947ca57-c099-4396-817a-fb01103831e5
def test_extract_referenced_module_constants():
    source = (
        "_ARTIFACT_TYPE = 'python'\n"
        "_UNUSED = 42\n"
        "\n"
        "def run():\n"
        "    return _ARTIFACT_TYPE\n"
    )

    mock_path = MagicMock(spec=Path)
    mock_path.read_text = MagicMock(return_value=source)
    mock_path.__str__ = MagicMock(return_value="fake_module.py")

    with (
        patch("shared.utils.test_gen_utils._find_node_for_symbol") as mock_find,
        patch(
            "shared.utils.test_gen_utils._referenced_names",
            return_value={"_ARTIFACT_TYPE"},
        ),
        patch("shared.utils.test_gen_utils._locally_bound_names", return_value=set()),
    ):
        import ast

        tree = ast.parse(source)
        run_node = next(
            n
            for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == "run"
        )
        mock_find.return_value = run_node

        result = extract_referenced_module_constants(mock_path, "run")

    assert result == "_ARTIFACT_TYPE = 'python'"


from shared.utils.test_gen_utils import extract_constructor_signature


# ID: c3cb6c07-cc07-484f-b84f-9bba41c0f4cf
def test_extract_constructor_signature(tmp_path: Path):
    source = (
        "class DbSyncWorker:\n"
        "    def __init__(self, core_context):\n"
        "        self.core_context = core_context\n"
        "\n"
        "    def run(self):\n"
        "        return self.core_context\n"
    )
    source_path = tmp_path / "db_sync_worker.py"
    source_path.write_text(source, encoding="utf-8")

    result = extract_constructor_signature(source_path, "DbSyncWorker")

    assert result is not None
    assert "def __init__(self, core_context):" in result
    assert "self.core_context = core_context" in result
    assert "def run" not in result



from shared.utils.test_gen_utils import extract_symbol_code


# ID: b6e5fb2c-5073-4944-8a53-af2ff97b2d68
def test_extract_symbol_code(tmp_path: Path):
    src = "def foo():\n    return 42\n"
    source_file = tmp_path / "sample.py"
    source_file.write_text(src, encoding="utf-8")

    result = extract_symbol_code(source_file, "foo")

    assert result is not None
    assert "def foo():" in result
    assert "return 42" in result
