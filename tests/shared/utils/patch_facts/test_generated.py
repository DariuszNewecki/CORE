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


from shared.utils.patch_facts import PatchFacts, verify_retires


# ID: 8c8b81a1-b3b0-4b83-ad5b-a0e9f14fca34
def test_verify_retires():
    facts = PatchFacts(
        deleted={"old.py"},
        removed_symbols={"mod.py": ["deprecated_func"]},
    )

    rows = verify_retires(
        ["old.py", "mod.py::deprecated_func", "missing.py", "mod.py::still_here"],
        facts,
    )

    assert len(rows) == 4
    assert rows[0] == {
        "entry": "old.py",
        "verified": True,
        "reason": "deleted by the patch",
    }
    assert rows[1] == {
        "entry": "mod.py::deprecated_func",
        "verified": True,
        "reason": "removed by the patch",
    }
    assert rows[2]["entry"] == "missing.py"
    assert rows[2]["verified"] is False
    assert rows[3]["entry"] == "mod.py::still_here"
    assert rows[3]["verified"] is False


from shared.utils.patch_facts import read_patch


# ID: 1ddafe3b-bc57-459e-ba6c-df494ebfe84b
def test_read_patch():
    diff = (
        "diff --git a/src/mod.py b/src/mod.py\n"
        "index 123..456 100644\n"
        "--- a/src/mod.py\n"
        "+++ b/src/mod.py\n"
        "@@ -1,2 +1,2 @@\n"
        "-def old_func():\n"
        "     pass\n"
        "+def new_func():\n"
        "     return 1\n"
    )

    facts = read_patch(diff)

    assert facts.modified == ["src/mod.py"]
    assert facts.added == []
    assert facts.deleted == []
    assert facts.removed_symbols == {"src/mod.py": ["old_func"]}
    assert facts.new_public_symbols == {"src/mod.py": ["new_func"]}




# ID: 7bfa5c15-c6cf-4e72-b8ee-2d34f7ee3449
def test_PatchFacts():
    facts = PatchFacts()

    # Defaults are independent empty containers
    assert facts.added == []
    assert facts.modified == []
    assert facts.deleted == []
    assert facts.removed_symbols == {}
    assert facts.new_public_symbols == {}

    other = PatchFacts()
    facts.added.append("a.py")
    assert other.added == []

    # Populated instance keeps its values
    populated = PatchFacts(
        added=["new.py"],
        modified=["changed.py"],
        deleted=["old.py"],
        removed_symbols={"changed.py": ["_legacy"]},
        new_public_symbols={"new.py": ["PublicApi"]},
    )
    assert populated.added == ["new.py"]
    assert populated.modified == ["changed.py"]
    assert populated.deleted == ["old.py"]
    assert populated.removed_symbols == {"changed.py": ["_legacy"]}
    assert populated.new_public_symbols == {"new.py": ["PublicApi"]}
