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


from types import SimpleNamespace

import pytest


# ID: 0a60d202-5042-4452-823a-62b224be0121
def test_ModularitySplitter_split(tmp_path):
    splitter = ModularitySplitter()

    # ------------------------------------------------------------------
    # Shared source file
    # ------------------------------------------------------------------
    src = (
        "CONST = 1\n"
        "_SECRET = 2\n"
        "\n"
        "def alpha():\n"
        "    return CONST + _SECRET\n"
        "\n"
        "def beta():\n"
        "    return alpha()\n"
        "\n"
        "def gamma():\n"
        "    return 3\n"
    )
    source_path = tmp_path / "mod.py"
    source_path.write_text(src, encoding="utf-8")

    # ------------------------------------------------------------------
    # 1) Regular (top-level symbol) branch — normal case
    # ------------------------------------------------------------------
    plan = SimpleNamespace(
        source_file="mod.py",
        new_package_name="pkg",
        confidence=0.9,
        modules=[
            ModuleSpec(
                module_name="alpha_mod",
                symbols=["alpha"],
                rationale="",
                is_class_split=False,
            ),
            ModuleSpec(
                module_name="beta_mod",
                symbols=["beta", "gamma", "_SECRET"],
                rationale="",
                is_class_split=False,
            ),
        ],
        validate=lambda: None,
    )

    result = splitter.split(source_path, plan)

    assert result.original_path == source_path
    assert result.package_path == tmp_path / "pkg"
    assert len(result.files) == 3

    files_by_name = {p.name: content for p, content in result.files}
    assert set(files_by_name) == {"alpha_mod.py", "beta_mod.py", "__init__.py"}

    assert "def alpha" in files_by_name["alpha_mod.py"]
    assert "def beta" in files_by_name["beta_mod.py"]
    assert "def gamma" in files_by_name["beta_mod.py"]

    init = files_by_name["__init__.py"]
    assert "from .alpha_mod import alpha" in init
    assert "from .beta_mod import beta, gamma" in init
    assert "_SECRET" not in init
    for line in init.splitlines():
        assert not line.strip().endswith("import"), f"malformed line: {line!r}"

    # CONST is referenced by alpha but not in any plan module -> re-exported
    assert "from .alpha_mod import CONST" in init

    # ------------------------------------------------------------------
    # 2) Missing symbol raises SplitPlanError
    # ------------------------------------------------------------------
    bad_plan = SimpleNamespace(
        source_file="mod.py",
        new_package_name="pkg_bad",
        confidence=0.5,
        modules=[
            ModuleSpec(
                module_name="missing_mod",
                symbols=["does_not_exist"],
                rationale="",
                is_class_split=False,
            ),
        ],
        validate=lambda: None,
    )

    with pytest.raises(SplitPlanError):
        splitter.split(source_path, bad_plan)

    # ------------------------------------------------------------------
    # 3) Class-split branch — dominant class handling
    # ------------------------------------------------------------------
    class_src = (
        "class Widget:\n"
        "    def __init__(self):\n"
        "        self.x = 1\n"
        "\n"
        "    def render(self):\n"
        "        return self.x\n"
        "\n"
        "    def reset(self):\n"
        "        self.x = 0\n"
    )
    class_path = tmp_path / "widget.py"
    class_path.write_text(class_src, encoding="utf-8")

    class_plan = SimpleNamespace(
        source_file="widget.py",
        new_package_name="widget_pkg",
        confidence=0.95,
        modules=[
            ModuleSpec(
                module_name="widget_core",
                symbols=["__init__"],
                rationale="",
                is_class_split=True,
            ),
            ModuleSpec(
                module_name="widget_methods",
                symbols=["render", "reset"],
                rationale="",
                is_class_split=True,
            ),
        ],
        validate=lambda: None,
    )

    class_result = splitter.split(class_path, class_plan)

    class_files = {p.name: c for p, c in class_result.files}
    assert set(class_files) == {
        "widget_core.py",
        "widget_methods.py",
        "__init__.py",
    }

    class_init = class_files["__init__.py"]
    assert "from .widget_core import WidgetCore" in class_init
    assert "from .widget_methods import WidgetMethods" in class_init
    assert "class Widget(WidgetCore, WidgetMethods):" in class_init
    assert "    pass" in class_init
    assert class_init.index("from .widget_core import WidgetCore") < class_init.index(
        "from .widget_methods import WidgetMethods"
    )
