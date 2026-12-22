from __future__ import annotations

from shared.utils.patch_facts import added_symbol_source


# ID: 03d93802-41c5-4d02-8882-dbc4b8215e0a
def test_added_symbol_source():
    patch = (
        "diff --git a/src/app.py b/src/app.py\n"
        "--- a/src/app.py\n"
        "+++ b/src/app.py\n"
        "@@ -1,0 +1,4 @@\n"
        "+def hello(name):\n"
        "+    return f'hi {name}'\n"
        "+def world():\n"
        "+    return 'world'\n"
    )
    result = added_symbol_source(patch, "src/app.py", "hello")
    assert result == "def hello(name):\n    return f'hi {name}'"
