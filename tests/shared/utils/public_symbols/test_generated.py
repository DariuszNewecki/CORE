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
