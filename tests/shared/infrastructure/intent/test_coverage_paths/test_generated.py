from __future__ import annotations

import pytest

from shared.infrastructure.intent.test_coverage_paths import InstrumentUnavailable


# ID: a2be4436-c833-4714-9558-cf5b9af10146
def test_InstrumentUnavailable():
    with pytest.raises(InstrumentUnavailable) as exc_info:
        raise InstrumentUnavailable("source root unreachable")
    assert "source root unreachable" in str(exc_info.value)
    assert exc_info.value.__class__.__name__ == "InstrumentUnavailable"


from unittest.mock import MagicMock, patch


# ID: 41f53be9-5bcd-420b-9d9f-48061ffd4e80
def test_load_test_coverage_config() -> None:
    from shared.infrastructure.intent.test_coverage_paths import (
        load_test_coverage_config,
    )

    expected_config = {
        "source_root": "lib",
        "test_root": "spec",
        "test_file_suffix": "/test_auto.py",
        "excluded_filenames": ["__init__.py", "conftest.py"],
    }

    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = (
        "/abs/path/enforcement/config/test_coverage.yaml"
    )
    mock_repo.load_document.return_value = expected_config

    with patch(
        "shared.infrastructure.intent.intent_repository.get_intent_repository",
        return_value=mock_repo,
    ):
        result = load_test_coverage_config()

    assert result == expected_config
    mock_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/test_coverage.yaml"
    )
    mock_repo.load_document.assert_called_once_with(
        "/abs/path/enforcement/config/test_coverage.yaml"
    )


from shared.infrastructure.intent.test_coverage_paths import source_to_test_path


# ID: 0d5e8b6a-47b2-491d-9550-fcb7a79252a7
def test_source_to_test_path():
    config = {
        "source_root": "src",
        "test_root": "tests",
        "test_file_suffix": "/test_generated.py",
    }

    result = source_to_test_path("src/foo/bar.py", config=config)

    assert result == "tests/foo/bar/test_generated.py"


from pathlib import Path

from shared.infrastructure.intent.test_coverage_paths import sibling_test_paths


# ID: 0b9b09eb-fd9f-4066-bd25-4e420790e97e
def test_sibling_test_paths(tmp_path: Path):
    tests_foo = tmp_path / "tests" / "foo"
    tests_foo_bar = tests_foo / "bar"
    tests_foo_bar.mkdir(parents=True)

    # hand-written convention one dir up
    (tests_foo / "test_bar.py").write_text("# test")
    (tests_foo / "test_bar__Symbol.py").write_text("# test")

    # other test files in tests/foo/bar/
    (tests_foo_bar / "test_generated.py").write_text("# governed file itself")
    (tests_foo_bar / "test_other.py").write_text("# other test")

    # unrelated file that shouldn't be picked up
    (tests_foo / "not_a_test.py").write_text("# nope")

    fake_config = {"some": "config"}

    with (
        patch(
            "shared.infrastructure.intent.test_coverage_paths.source_to_test_path",
            return_value="tests/foo/bar/test_generated.py",
        ),
        patch(
            "shared.infrastructure.intent.test_coverage_paths._importing_tests",
            return_value=["tests/foo/test_extra.py"],
        ),
    ):
        result = sibling_test_paths(tmp_path, "src/foo/bar.py", config=fake_config)

    expected = sorted(
        [
            "tests/foo/test_bar.py",
            "tests/foo/test_bar__Symbol.py",
            "tests/foo/bar/test_other.py",
            "tests/foo/test_extra.py",
        ]
    )
    assert result == expected


from shared.infrastructure.intent.test_coverage_paths import (
    resolve_contained_source_path,
)


# ID: d54c2fa3-7836-4070-a7f6-e0b3b8e85edf
def test_resolve_contained_source_path(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    source = repo_root / "src" / "pkg" / "module.py"
    source.parent.mkdir(parents=True)
    source.write_text("x = 1\n")

    result = resolve_contained_source_path(repo_root, "src/pkg/module.py")

    assert result == source.resolve()
    assert result.exists()


# ID: 8da42836-17f8-482f-bcd9-3d481ab083cf
def test_test_file_ancestor_init_paths():
    from shared.infrastructure.intent.test_coverage_paths import (
        test_file_ancestor_init_paths,
    )

    result = test_file_ancestor_init_paths("tests/unit/foo/test_bar.py")

    assert result == [
        "tests/unit/foo/__init__.py",
        "tests/unit/__init__.py",
        "tests/__init__.py",
    ]


from shared.infrastructure.intent.test_coverage_paths import in_test_scope


# ID: c177c11c-7d2d-455c-85a3-96f8660b8e66
def test_in_test_scope():
    config = {
        "include_paths": ["src/", "lib/"],
        "exclude_paths": ["src/generated/"],
    }
    assert in_test_scope("src/app.py", config) is True
    assert in_test_scope("lib/util.py", config) is True
    assert in_test_scope("src/generated/schema.py", config) is False
    assert in_test_scope("tests/test_app.py", config) is False


from shared.infrastructure.intent.test_coverage_paths import uncovered_source_files


# ID: 08033928-f816-4c04-a08d-35288e1738d7
def test_uncovered_source_files(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    src_root.mkdir()

    uncovered_module = src_root / "uncovered_mod.py"
    uncovered_module.write_text("def public_api() -> int:\n    return 1\n")

    covered_module = src_root / "covered_mod.py"
    covered_module.write_text("def public_api() -> int:\n    return 1\n")

    config = {
        "source_root": "src",
        "test_root": "tests",
        "test_file_suffix": "_test.py",
        "excluded_filenames": ["__init__.py"],
        "include_paths": ["src/**"],
        "exclude_paths": [],
    }

    with (
        patch(
            "shared.infrastructure.intent.test_coverage_paths.in_test_scope",
            return_value=True,
        ),
        patch(
            "shared.infrastructure.intent.test_coverage_paths.source_to_test_path",
            side_effect=lambda source_file, cfg: (
                "tests/" + Path(source_file).stem + "_test.py"
            ),
        ),
        patch(
            "shared.infrastructure.intent.test_coverage_paths.has_untested_public_symbols",
            return_value=False,
        ),
        patch(
            "shared.infrastructure.intent.test_coverage_paths.has_public_testable_symbols",
            return_value=False,
        ),
    ):
        test_dir = tmp_path / "tests"
        test_dir.mkdir()
        (test_dir / "covered_mod_test.py").write_text(
            "def test_public_api() -> None:\n    pass\n"
        )

        result = uncovered_source_files(tmp_path, config)

    assert result == ["src/uncovered_mod.py"]
