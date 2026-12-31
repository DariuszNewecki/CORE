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
