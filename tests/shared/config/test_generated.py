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
