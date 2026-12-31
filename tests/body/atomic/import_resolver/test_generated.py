from __future__ import annotations

import pytest

from body.atomic.import_resolver import ImportResolver


# ID: 863f9c37-6780-43dd-91ed-2f3e87daf2c6
def test_ImportResolver():
    resolver = ImportResolver()

    source = (
        "from __future__ import annotations\n"
        "import os\n"
        "import sys, json\n"
        "from typing import TYPE_CHECKING\n"
        "from pathlib import Path\n"
        "from logging import getLogger\n"
        "\n"
        "if TYPE_CHECKING:\n"
        "    from collections import OrderedDict\n"
        "\n"
        "logger = getLogger(__name__)\n"
        "DEFAULT = Path('.')\n"
        "UNUSED = 42\n"
        "\n"
        "def target(x: int) -> str:\n"
        "    logger.info(os.getcwd())\n"
        "    return str(json.dumps(x))\n"
        "\n"
        "def other():\n"
        "    return sys.version\n"
    )

    result = resolver.resolve(source, ["target"])

    # exact ordering: future -> TYPE_CHECKING block -> matched imports -> assigns
    # 'json' is used via attribute root 'json', so 'import sys, json' is matched too.
    assert result[0] == "from __future__ import annotations"
    assert result[1] == "if TYPE_CHECKING:\n    from collections import OrderedDict"
    assert "import os" in result
    assert "import sys, json" in result
    assert "from logging import getLogger" in result
    # Path is not referenced by target nor by needed assigns -> excluded
    assert all("from pathlib import Path" not in line for line in result)
    # unused module-level assign must not be pulled in
    assert all("UNUSED" not in line for line in result)
    # logger assignment is needed (referenced by target) and expands to getLogger
    assert "" in result
    logger_index = next(
        i for i, line in enumerate(result) if line == "logger = getLogger(__name__)"
    )
    assert logger_index > 0
    assert result[logger_index - 1] == ""
    assert all("DEFAULT" not in line for line in result)

    # --- normal case with no symbol names: only always-included parts remain ---
    empty_result = resolver.resolve(source, [])
    assert empty_result == [
        "from __future__ import annotations",
        "if TYPE_CHECKING:\n    from collections import OrderedDict",
    ]

    # --- symbol name that matches a module-level assignment must not duplicate it ---
    assign_result = resolver.resolve(source, ["DEFAULT"])
    # DEFAULT is a target symbol, not an assignment reference; Path import stays absent
    # because DEFAULT isn't collected as a reference from any function target.
    assert all("DEFAULT = Path" not in line for line in assign_result)

    # --- error case: invalid Python source propagates SyntaxError ---
    with pytest.raises(SyntaxError):
        resolver.resolve("def broken(:\n", ["broken"])

    # --- a module using another import style -------------------------------
    source2 = (
        "import glob as g\n"
        "from os import path as p\n"
        "\n"
        "def f():\n"
        "    return g.glob('*') + [p.sep]\n"
    )
    result2 = resolver.resolve(source2, ["f"])
    assert result2 == ["import glob as g", "from os import path as p"]

    # --- attribute root resolves to module root for dotted imports ----------
    source3 = (
        "import xml.etree.ElementTree\n"
        "\n"
        "def f():\n"
        "    return xml.etree.ElementTree.Element('a')\n"
    )
    result3 = resolver.resolve(source3, ["f"])
    assert result3 == ["import xml.etree.ElementTree"]


import ast


# ID: 56bc64c3-0a4f-4543-be0d-c6d608b4f2da
def test_ImportResolver_resolve():
    source = (
        "from __future__ import annotations\n"
        "import os\n"
        "from logging import getLogger\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    import pathlib\n"
        "logger = getLogger(__name__)\n"
        "CONST = 1\n"
        "UNUSED = 2\n"
        "def foo():\n"
        "    logger.info(os.getcwd())\n"
        "    return CONST\n"
    )

    resolver = ImportResolver()

    # Helpers that are part of the class; exercise them directly where possible
    # and use lightweight stubs where the class interface is not shown.
    # ID: 520103f0-9581-4d00-a8c6-314eed4816c7
    def node_source(node, lines):
        segment = ast.get_source_segment("".join(lines), node)
        return segment if segment is not None else ""

    # ID: 09838e28-3f34-4386-b9be-a6a27b4da5e1
    def attribute_root(node):
        while isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute):
            node = node.value
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            return node.value.id
        return None

    # ID: 7b988649-6cd1-40b5-9170-1f067236a802
    def is_type_checking_guard(node):
        test = node.test
        if isinstance(test, ast.Name):
            return test.id == "TYPE_CHECKING"
        if isinstance(test, ast.Attribute):
            return test.attr == "TYPE_CHECKING"
        return False

    captured_names = []

    # ID: 8b0a76cc-e7f0-47c4-a795-e044b8c7f857
    def collect_references(tree, symbol_names):
        captured_names.append(list(symbol_names))
        # Collect all Name/Attribute roots appearing inside matching top-level defs.
        found = set()
        for node in ast.iter_child_nodes(tree):
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and node.name in symbol_names
            ):
                for child in ast.walk(node):
                    if isinstance(child, ast.Name):
                        found.add(child.id)
                    elif isinstance(child, ast.Attribute):
                        root = attribute_root(child)
                        if root:
                            found.add(root)
        return found

    # ID: efb952a7-a246-45cd-af9f-5671de183478
    def import_provides(node, needed_names):
        if isinstance(node, ast.Import):
            for alias in node.names:
                provided = alias.asname or alias.name.split(".")[0]
                if provided in needed_names or alias.name.split(".")[0] in needed_names:
                    return True
            return False
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    return False
                provided = alias.asname or alias.name
                if provided in needed_names:
                    return True
            return False
        return False

    # Bind or patch the helper methods on the instance (resolver may be a
    # dataclass/class expecting attributes); use setattr safely.
    for name, method in (
        ("_node_source", node_source),
        ("_attribute_root", attribute_root),
        ("_is_type_checking_guard", is_type_checking_guard),
        ("_collect_references", collect_references),
        ("_import_provides", import_provides),
    ):
        setattr(resolver, name, method)

    result = resolver.resolve(source, ["foo"])

    # Future import always first.
    assert result[0].strip() == "from __future__ import annotations"

    # TYPE_CHECKING block included before regular imports.
    assert any("if TYPE_CHECKING:" in line for line in result)
    assert any("import pathlib" in line for line in result)
    tc_idx = next(i for i, line in enumerate(result) if "if TYPE_CHECKING:" in line)
    os_idx = next(i for i, line in enumerate(result) if line.strip() == "import os")
    assert tc_idx < os_idx

    # Regular imports used by foo are matched.
    assert "import os" in [line.strip() for line in result]
    assert any("from logging import getLogger" in line for line in result)

    # Unused import not present.
    assert not any(
        "typing" in line and "from typing" in line and "pathlib" not in line
        for line in result
    )

    # Module-level assignments needed indirectly: logger (via foo) and CONST.
    # logger references getLogger, so getLogger import is required.
    joined = "\n".join(result)
    assert "logger = getLogger(__name__)" in joined
    assert "CONST = 1" in joined
    assert "UNUSED = 2" not in joined

    # Assignment definitions placed after regular imports.
    assign_idx = next(
        i for i, line in enumerate(result) if "logger = getLogger" in line
    )
    assert os_idx < assign_idx

    # collect_references invoked with requested symbol names.
    assert captured_names == [["foo"]]

    # Failure path: invalid source raises SyntaxError.
    failed = False
    try:
        resolver.resolve("def broken(:\n", ["foo"])
    except SyntaxError:
        failed = True
    assert failed, "resolve must propagate SyntaxError from ast.parse"
