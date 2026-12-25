from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.infrastructure.bundled_prompts import bundled_prompts_root


# ID: e0c9ad84-98e5-4c8e-8180-6ee469beabbb
def test_bundled_prompts_root():
    fake_traversable = MagicMock(name="prompts_root")
    with patch(
        "shared.infrastructure.bundled_prompts.importlib.resources.files",
        return_value=fake_traversable,
    ) as mock_files:
        result = bundled_prompts_root()

    mock_files.assert_called_once_with("shared._prompts")
    assert result is fake_traversable


from shared.infrastructure.bundled_prompts import bundled_prompt


# ID: fdc8af46-a096-440c-9aa8-5458e189ba51
def test_bundled_prompt():
    fake_root = MagicMock()
    fake_candidate = MagicMock()
    fake_candidate.is_file.return_value = True
    fake_candidate.is_dir.return_value = False
    fake_root.joinpath.return_value = fake_candidate

    with patch(
        "shared.infrastructure.bundled_prompts.bundled_prompts_root",
        return_value=fake_root,
    ):
        result = bundled_prompt("docstring_writer")

    fake_root.joinpath.assert_called_once_with("docstring_writer")
    assert result is fake_candidate


from shared.infrastructure.bundled_prompts import is_package_marker


# ID: df29110d-e91d-4816-ada2-656f11fe9730
def test_is_package_marker():
    assert is_package_marker("__init__.py") is True
    assert is_package_marker("pkg/__init__.py") is True
    assert is_package_marker("pkg/sub/__init__.py") is True
    assert is_package_marker("pkg/module.py") is False
    assert is_package_marker("README.md") is False


from contextlib import contextmanager

from shared.infrastructure.bundled_prompts import bundled_prompts_as_path


# ID: 1fb36098-8cd9-4060-8047-294f0f7578b5
def test_bundled_prompts_as_path(tmp_path):
    fake_root = tmp_path / "prompts"
    fake_root.mkdir()
    (fake_root / "example.md").write_text("hello")

    @contextmanager
    # ID: ec85c0fb-75f1-4fca-bbee-86f73711d7c6
    def fake_as_file(resource):
        yield fake_root

    with (
        patch(
            "shared.infrastructure.bundled_prompts.importlib.resources.as_file",
            side_effect=fake_as_file,
        ),
        patch(
            "shared.infrastructure.bundled_prompts.bundled_prompts_root",
            return_value=fake_root,
        ),
    ):
        with bundled_prompts_as_path() as path:
            assert path == fake_root
            assert path.is_dir()
            assert (path / "example.md").read_text() == "hello"
