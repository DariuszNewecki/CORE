# tests/shared/infrastructure/context/providers/test_used_imports.py
"""The import lines one function of a file uses (#1698)."""

from __future__ import annotations

import pytest

from shared.infrastructure.context.providers.used_imports import select_used_imports


_FILE = """
from __future__ import annotations
import json
import os.path
import numpy as np
from typing import TYPE_CHECKING, Any
from body.store import Store as Keeper, Unused
try:
    import tomllib
except ImportError:
    import tomli as tomllib
if TYPE_CHECKING:
    from shared.context import CoreContext
"""


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("def f():\n    return json.dumps({})", "import json"),
        ("def f():\n    return os.path.sep", "import os.path"),
        ("def f():\n    return np.zeros(1)", "import numpy as np"),
        # Only the name that is used, with the alias the file gives it.
        (
            "def f():\n    return Keeper()",
            "from body.store import Store as Keeper",
        ),
        ("class A(Keeper): ...", "from body.store import Store as Keeper"),
        ("def f(x: Any): ...", "from typing import Any"),
        ("def f():\n    return lambda: json", "import json"),
        (
            "def f():\n    return tomllib",
            "import tomllib\nimport tomli as tomllib",
        ),
        (
            "def f(ctx: CoreContext): ...",
            "if TYPE_CHECKING:\n    from shared.context import CoreContext",
        ),
        ("def f():\n    return 1", ""),
    ],
)
def test_only_what_the_code_uses(code: str, expected: str) -> None:
    assert select_used_imports(_FILE, code) == expected


def test_a_name_the_code_defines_itself_is_not_the_import() -> None:
    assert select_used_imports(_FILE, "def f(json):\n    return json") == ""
    own = "def f():\n    import json\n    return json"
    assert select_used_imports(_FILE, own) == ""
    # The second function does read the import; the first has its own.
    both = "def f(json):\n    return json\ndef g():\n    return json"
    assert select_used_imports(_FILE, both) == "import json"


def test_code_that_is_not_python_is_an_error() -> None:
    with pytest.raises(SyntaxError):
        select_used_imports(_FILE, "def f(:")
