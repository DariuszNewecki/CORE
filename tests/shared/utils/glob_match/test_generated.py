from __future__ import annotations

from unittest.mock import patch

from shared.utils.glob_match import matches_any_glob


# ID: 155aa08c-cb52-442c-b5ba-8fa828561279
def test_matches_any_glob():
    # ID: fead3c90-14e3-4a7e-abfd-bed9bef44501
    def fake_matches_glob(path, pattern):
        return pattern == "**/secrets/**" and "secrets" in str(path)

    with patch("shared.utils.glob_match.matches_glob", side_effect=fake_matches_glob):
        assert (
            matches_any_glob("var/secrets/k.txt", ["**/.env", "**/secrets/**"]) is True
        )
        assert (
            matches_any_glob("var/other/k.txt", ["**/.env", "**/secrets/**"]) is False
        )


from pathlib import Path

from shared.utils.glob_match import matches_glob


# ID: b0f8e46e-b1a8-456b-a573-129b29e9ae77
def test_matches_glob():
    # Basic pattern matching behavior
    assert matches_glob("src/main.py", "src/**/*.py") is True
    assert matches_glob("src/api/sub/main.py", "src/**/*.py") is True
    assert matches_glob(Path("src/main.py"), "src/**/*.py") is True

    # Normalization of leading "./" and "/"
    assert matches_glob("./src/main.py", "src/**/*.py") is True
    assert matches_glob("/src/main.py", "src/**/*.py") is True

    # Non-matching case
    assert matches_glob("var/secrets/k.txt", "secrets/*") is False

    # Empty pattern returns False
    assert matches_glob("src/main.py", "") is False
