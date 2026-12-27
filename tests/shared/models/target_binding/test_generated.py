from __future__ import annotations

from shared.models.target_binding import DisplacedFile


# ID: 2f80e6cb-f93d-4c28-891f-736ce5380a2b
def test_DisplacedFile():
    displaced = DisplacedFile(
        path="src/floor_file.py",
        original_sha256="a" * 64,
        installed_floor_sha256="b" * 64,
    )

    assert displaced.path == "src/floor_file.py"
    assert displaced.original_sha256 == "a" * 64
    assert displaced.installed_floor_sha256 == "b" * 64
