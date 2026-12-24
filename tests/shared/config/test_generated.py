from __future__ import annotations

from pathlib import Path

from shared.config import discover_law_root


# ID: 02d444b9-65d9-4da6-a88c-7ec04931ff90
def test_discover_law_root(tmp_path: Path) -> None:
    law_root = tmp_path / "repo"
    nested = law_root / "a" / "b"
    nested.mkdir(parents=True)
    (law_root / ".intent").mkdir()

    result = discover_law_root(nested)

    assert result == law_root


from unittest.mock import patch


# ID: 42613e66-eae0-4337-b95a-7bb6b525e8ee
def test_resolve_default_repo_path():
    from shared.config import resolve_default_repo_path

    discovered = Path("/tmp/consumer-repo")
    fallback = Path("/tmp/fallback-repo")

    # Both helpers are imported at module level in shared.config, so patch them there.
    with (
        patch(
            "shared.config.discover_law_root", return_value=discovered
        ) as mock_discover,
        patch(
            "shared.config.fallback_repo_root", return_value=fallback
        ) as mock_fallback,
    ):
        result = resolve_default_repo_path()

    assert result == discovered
    mock_discover.assert_called_once_with()
    mock_fallback.assert_not_called()
