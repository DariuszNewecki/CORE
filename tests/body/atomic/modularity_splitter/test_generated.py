from __future__ import annotations

from pathlib import Path

from body.atomic.modularity_splitter import SplitResult


# ID: c3f1dad0-683e-42df-a34f-363d9397bc76
def test_SplitResult() -> None:
    # Default construction: fields get independent empty list and Path() defaults.
    first = SplitResult()
    second = SplitResult()

    assert first.files == []
    assert isinstance(first.files, list)
    assert first.original_path == Path()
    assert isinstance(first.original_path, Path)
    assert first.package_path == Path()
    assert isinstance(first.package_path, Path)

    # default_factory must produce a fresh list per instance (no shared mutable default).
    first.files.append((Path("a.py"), "x = 1\n"))
    assert second.files == []
    assert first.files == [(Path("a.py"), "x = 1\n")]

    # Explicit construction preserves values exactly.
    files = [
        (Path("pkg/mod_a.py"), "def a():\n    return 1\n"),
        (Path("pkg/mod_b.py"), "def b():\n    return 2\n"),
    ]
    res = SplitResult(
        files=files,
        original_path=Path("src/big.py"),
        package_path=Path("src/pkg"),
    )
    assert res.files == files
    assert res.original_path == Path("src/big.py")
    assert res.package_path == Path("src/pkg")

    # Keyword construction with subsets leaves remaining defaults intact.
    partial = SplitResult(original_path=Path("src/only.py"))
    assert partial.files == []
    assert partial.original_path == Path("src/only.py")
    assert partial.package_path == Path()


from unittest.mock import MagicMock, patch

from body.atomic.modularity_splitter import ModularitySplitter
from body.atomic.split_plan import ModuleSpec, SplitPlan, SplitPlanError


# ID: 853357f6-76fe-42a7-8baa-0917664a1b37
def test_ModularitySplitter(tmp_path: Path) -> None:
    # ---------- failure: symbol missing from source AST ----------
    src_missing = "def alpha():\n    return 1\n"
    f_missing = tmp_path / "missing_mod.py"
    f_missing.write_text(src_missing, encoding="utf-8")
    plan_missing = SplitPlan(
        source_file=str(f_missing),
        new_package_name="pkg_missing",
        confidence=0.9,
        modules=[
            ModuleSpec(
                module_name="alpha_mod",
                symbols=["alpha", "nope"],
                rationale="r",
                is_class_split=False,
            )
        ],
    )
    splitter = ModularitySplitter()
    with patch("body.atomic.modularity_splitter.ImportResolver") as ResolverCls:
        ResolverCls.return_value = MagicMock()
        splitter = ModularitySplitter()
        splitter._resolver.resolve.return_value = []
        try:
            splitter.split(f_missing, plan_missing)
            assert False, "expected SplitPlanError"
        except SplitPlanError as exc:
            assert "nope" in str(exc)

    # ---------- normal case: regular top-level symbol branch ----------
    src = (
        "import os\n"
        "\n"
        "# ID: 1234\n"
        "def alpha():\n"
        "    return os.getcwd()\n"
        "\n"
        "def beta():\n"
        "    return alpha()\n"
        "\n"
        "CONSTANT = 5\n"
        "_PRIVATE = 7\n"
        "logger = 8\n"
    )
    f = tmp_path / "sample.py"
    f.write_text(src, encoding="utf-8")
    plan = SplitPlan(
        source_file=str(f),
        new_package_name="mypkg",
        confidence=0.9,
        modules=[
            ModuleSpec(
                module_name="alpha_mod",
                symbols=["alpha"],
                rationale="alpha stuff",
                is_class_split=False,
            ),
            ModuleSpec(
                module_name="beta_mod",
                symbols=["beta"],
                rationale="beta stuff",
                is_class_split=False,
            ),
        ],
    )

    with patch("body.atomic.modularity_splitter.ImportResolver") as ResolverCls:
        mock_resolver = MagicMock()
        mock_resolver.resolve.side_effect = lambda source, syms: (
            ["import os"] if "alpha" in syms else []
        )
        ResolverCls.return_value = mock_resolver

        splitter = ModularitySplitter()
        result = splitter.split(f, plan)

    assert result.original_path == f
    assert result.package_path == tmp_path / "mypkg"
    files = dict(result.files)
    assert set(files.keys()) == {
        tmp_path / "mypkg" / "alpha_mod.py",
        tmp_path / "mypkg" / "beta_mod.py",
        tmp_path / "mypkg" / "__init__.py",
    }

    alpha_content = files[tmp_path / "mypkg" / "alpha_mod.py"]
    assert "class " not in alpha_content
    assert "# ID: 1234" in alpha_content or "def alpha():" in alpha_content
    assert "import os" in alpha_content

    beta_content = files[tmp_path / "mypkg" / "beta_mod.py"]
    assert "def beta():" in beta_content
    assert "from .alpha_mod import alpha" in beta_content

    init_content = files[tmp_path / "mypkg" / "__init__.py"]
    assert "from .alpha_mod import alpha" in init_content
    assert "from .beta_mod import beta" in init_content
    # private / convention-private names should never be re-exported
    assert "_PRIVATE" not in init_content
    assert "logger" not in init_content
    # public module-level assign CONSTANT referenced by alpha/beta? alpha only references os.
    # beta references alpha only, so CONSTANT may or may not appear; only assert not private.

    # ---------- normal case: class-split branch ----------
    class_src = (
        "from __future__ import annotations\n"
        "\n"
        "import os\n"
        "\n"
        "class Foo:\n"
        "    def __init__(self):\n"
        "        self.x = 1\n"
        "\n"
        "    def method_a(self):\n"
        "        return self.x\n"
        "\n"
        "    def method_b(self):\n"
        "        return os.name\n"
    )
    class_file = tmp_path / "foo.py"
    class_file.write_text(class_src, encoding="utf-8")
    class_plan = SplitPlan(
        source_file=str(class_file),
        new_package_name="foo_pkg",
        confidence=0.9,
        modules=[
            ModuleSpec(
                module_name="method_a_mod",
                symbols=["method_a"],
                rationale="a",
                is_class_split=True,
            ),
            ModuleSpec(
                module_name="init_mod",
                symbols=["__init__"],
                rationale="init",
                is_class_split=True,
            ),
            ModuleSpec(
                module_name="method_b_mod",
                symbols=["method_b"],
                rationale="b",
                is_class_split=True,
            ),
        ],
    )

    splitter2 = ModularitySplitter()
    res2 = splitter2.split(class_file, class_plan)

    files2 = dict(res2.files)
    assert set(files2.keys()) == {
        tmp_path / "foo_pkg" / "method_a_mod.py",
        tmp_path / "foo_pkg" / "init_mod.py",
        tmp_path / "foo_pkg" / "method_b_mod.py",
        tmp_path / "foo_pkg" / "__init__.py",
    }

    # modules wrapped in title-case class
    assert "class MethodAMod:" in files2[tmp_path / "foo_pkg" / "method_a_mod.py"]
    assert "def method_a(self):" in files2[tmp_path / "foo_pkg" / "method_a_mod.py"]
    assert "class InitMod:" in files2[tmp_path / "foo_pkg" / "init_mod.py"]
    assert "def __init__(self):" in files2[tmp_path / "foo_pkg" / "init_mod.py"]

    init2 = files2[tmp_path / "foo_pkg" / "__init__.py"]
    # ordering: __init__ module should be first so MRO uses its constructor
    first_import_a = init2.find("from .init_mod import InitMod")
    assert first_import_a != -1
    assert init2.find("from .method_a_mod import MethodAMod") != -1
    assert init2.find("from .method_b_mod import MethodBMod") != -1
    assert first_import_a < init2.find("from .method_a_mod import MethodAMod")
    # original class re-exported via multiple inheritance
    assert (
        "class Foo(InitMod, MethodAMod, MethodBMod):" in init2 or "class Foo(" in init2
    )
