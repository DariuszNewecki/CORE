from __future__ import annotations

from pathlib import Path

from body.atomic.modularity_splitter import SplitResult


# ID: c3f1dad0-683e-42df-a34f-363d9397bc76
def test_SplitResult() -> None:
    # Default construction: fields get independent empty list and Path() defaults.
    first = SplitResult()
    second = SplitResult()

    assert first.files == []
    assert isinstance(first.files, list)
    assert first.original_path == Path()
    assert isinstance(first.original_path, Path)
    assert first.package_path == Path()
    assert isinstance(first.package_path, Path)

    # default_factory must produce a fresh list per instance (no shared mutable default).
    first.files.append((Path("a.py"), "x = 1\n"))
    assert second.files == []
    assert first.files == [(Path("a.py"), "x = 1\n")]

    # Explicit construction preserves values exactly.
    files = [
        (Path("pkg/mod_a.py"), "def a():\n    return 1\n"),
        (Path("pkg/mod_b.py"), "def b():\n    return 2\n"),
    ]
    res = SplitResult(
        files=files,
        original_path=Path("src/big.py"),
        package_path=Path("src/pkg"),
    )
    assert res.files == files
    assert res.original_path == Path("src/big.py")
    assert res.package_path == Path("src/pkg")

    # Keyword construction with subsets leaves remaining defaults intact.
    partial = SplitResult(original_path=Path("src/only.py"))
    assert partial.files == []
    assert partial.original_path == Path("src/only.py")
    assert partial.package_path == Path()
