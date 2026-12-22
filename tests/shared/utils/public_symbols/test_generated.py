from __future__ import annotations

from shared.utils.public_symbols import name_key


# ID: 9b667119-2388-4b88-a7e6-022de546d3a8
def test_name_key():
    assert name_key("Svc.run") == "svcrun"
    assert name_key("Svc_run") == "svcrun"
    assert name_key("svc_run") == "svcrun"


from pathlib import Path
from unittest.mock import patch

from shared.utils.public_symbols import has_untested_public_symbols


# ID: 3d5bce46-fca6-4f01-9cc3-7f7e52c04803
def test_has_untested_public_symbols(tmp_path: Path):
    source_path = tmp_path / "mod.py"
    test_path = tmp_path / "test_mod.py"
    source_path.write_text("def foo():\n    pass\n\ndef bar():\n    pass\n")
    test_path.write_text("def test_foo():\n    pass\n")

    with (
        patch(
            "shared.utils.public_symbols.extract_public_symbols",
            return_value=[object()],
        ) as mock_extract,
        patch(
            "shared.utils.public_symbols.tested_symbol_names",
            return_value=["foo"],
        ) as mock_tested,
        patch(
            "shared.utils.public_symbols.name_key",
            side_effect=lambda n: n,
        ),
        patch(
            "shared.utils.public_symbols.leaf_name_counts",
            return_value={},
        ),
        patch(
            "shared.utils.public_symbols.symbol_is_tested",
            return_value=True,
        ) as mock_is_tested,
    ):
        # Give the fake symbol a name attribute consumed by the generator.
        mock_extract.return_value = [type("Symbol", (), {"name": "foo"})()]
        mock_is_tested.return_value = True

        result = has_untested_public_symbols(source_path, test_path)

    assert result is False
    mock_extract.assert_called_once_with(source_path)
    mock_tested.assert_called_once_with(test_path)
    mock_is_tested.assert_called_once()


from shared.utils.public_symbols import leaf_name_counts


# ID: 06b07d25-8d0f-42b5-8f9f-9514d9b1512c
def test_leaf_name_counts():
    names = ["pkg.module.Foo", "pkg.other.Foo", "pkg.module.Bar"]
    assert leaf_name_counts(names) == {"foo": 2, "bar": 1}


from shared.utils.public_symbols import symbol_is_tested


# ID: 0ea8d664-5abe-4c8b-a8de-af6e9f2ce6d4
def test_symbol_is_tested():
    # Direct match on a simple function name
    assert symbol_is_tested("my_func", {"myfunc"}, {"myfunc": 1}) is True

    # Method covered by fully-qualified normalized key
    assert symbol_is_tested("Class.method", {"classmethod"}, {"method": 1}) is True

    # Method covered by unique bare method name (leaf count == 1)
    assert symbol_is_tested("Class.method", {"method"}, {"method": 1}) is True

    # Ambiguous bare method name (leaf count > 1) is not credited
    assert symbol_is_tested("Class.method", {"method"}, {"method": 2}) is False

    # Uncovered symbol returns False
    assert symbol_is_tested("other", set(), {"other": 1}) is False


# ID: 3e42953d-ac61-47cd-854e-eecdfc5e2d0a
def test_tested_names_in_source():
    from shared.utils.public_symbols import tested_names_in_source

    source = (
        "def test_alpha():\n"
        "    pass\n"
        "\n"
        "async def test_beta():\n"
        "    pass\n"
        "\n"
        "class TestGamma:\n"
        "    def test_delta(self):\n"
        "        pass\n"
        "    async def test_epsilon(self):\n"
        "        pass\n"
        "\n"
        "def helper_not_a_test():\n"
        "    pass\n"
    )

    result = tested_names_in_source(source, filename="test_sample.py")

    assert result == {"alpha", "beta", "Gamma.delta", "Gamma.epsilon"}


from unittest.mock import MagicMock


# ID: a8eafcdd-1181-4143-af9d-5ffc70b9cb72
def test_tested_symbol_names():
    from shared.utils.public_symbols import tested_symbol_names

    test_path = MagicMock(spec=Path)
    test_path.read_text = MagicMock(return_value="def test_alpha():\n    pass\n")
    test_path.__str__ = MagicMock(return_value="/tmp/test_example.py")

    with patch(
        "shared.utils.public_symbols.tested_names_in_source",
        return_value={"alpha"},
    ) as mock_parse:
        result = tested_symbol_names(test_path)

    assert result == {"alpha"}
    test_path.read_text.assert_called_once_with(encoding="utf-8")
    mock_parse.assert_called_once_with(
        "def test_alpha():\n    pass\n", "/tmp/test_example.py"
    )


from shared.utils.public_symbols import has_public_testable_symbols


# ID: bedfd249-c4fa-4030-885e-faa398d12598
def test_has_public_testable_symbols(tmp_path):
    source_path = tmp_path / "module.py"

    with patch(
        "shared.utils.public_symbols.extract_public_symbols",
        return_value=[("foo", "function")],
    ) as mock_extract:
        assert has_public_testable_symbols(source_path) is True
        mock_extract.assert_called_once_with(source_path)


# ID: e942bcbf-551b-4eca-8c9a-c0a03e9d032f
def test_extract_public_symbols(tmp_path):
    from shared.utils.public_symbols import extract_public_symbols

    source = """\
# ID: d47f06f0-ab91-4a1d-a04b-fa6ef3685ce7
def public_func(a: int) -> int:
    return a

def _private_func():
    return 1

# ID: 6b855085-0783-4921-81ee-36a658fbe916
async def public_async():
    return 2

# ID: bd94f5a4-d362-4d10-9426-f39440aa18ae
class PublicClass:
    # ID: 34a47fe7-06fb-4551-911a-c6503b85f7a8
    def method(self, x: int) -> str:
        return str(x)

    def _private_method(self):
        return 3

    def __init__(self):
        self.x = 1

    def __repr__(self) -> str:
        return "PublicClass()"

class _PrivateClass:
    # ID: dcfdf65b-e756-498d-8f47-519ee6947eff
    def method(self):
        return 4
"""
    src = tmp_path / "sample.py"
    src.write_text(source, encoding="utf-8")

    symbols = extract_public_symbols(src)

    names = [s.name for s in symbols]
    kinds = {s.name: s.kind for s in symbols}

    assert "public_func" in names
    assert "public_async" in names
    assert "PublicClass" in names
    assert "PublicClass.method" in names

    assert "_private_func" not in names
    assert "_PrivateClass" not in names
    assert "PublicClass._private_method" not in names
    assert "PublicClass.__init__" not in names
    assert "PublicClass.__repr__" not in names

    assert kinds["public_func"] == "function"
    assert kinds["public_async"] == "function"
    assert kinds["PublicClass"] == "class"
    assert kinds["PublicClass.method"] == "method"


from shared.utils.public_symbols import PublicSymbol


# ID: f159291e-6505-4a97-9110-6a3714fb3411
def test_PublicSymbol():
    symbol = PublicSymbol(
        name="MyClass.my_method",
        kind="method",
        signature="(self, x: int) -> str",
    )

    assert symbol.name == "MyClass.my_method"
    assert symbol.kind == "method"
    assert symbol.signature == "(self, x: int) -> str"
