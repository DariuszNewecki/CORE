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
