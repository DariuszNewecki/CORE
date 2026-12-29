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


from unittest.mock import MagicMock

from shared.models.target_binding import TargetBinding


# ID: 7333d24b-eaa9-4d32-8802-83f8aeaded20
def test_TargetBinding():
    displaced = MagicMock(spec=["path", "original_sha256", "installed_floor_sha256"])
    displaced.path = "some/path.py"
    displaced.original_sha256 = "aaa111"
    displaced.installed_floor_sha256 = "bbb222"

    binding = TargetBinding(
        subject_path="src/app.py",
        subject_sha="subjectsha123",
        subject_tree_hash="subjecttree456",
        bound_repo_path="repo/root",
        bound_sha="boundsha789",
        bound_tree_hash="boundtree012",
        floor_hash="floorhash345",
        overlay_hash="overlayhash678",
        displaced=(displaced,),
        seed_hash="seedhash901",
    )

    payload = binding.to_payload()

    assert payload == {
        "subject_path": "src/app.py",
        "subject_sha": "subjectsha123",
        "subject_tree_hash": "subjecttree456",
        "bound_repo_path": "repo/root",
        "bound_sha": "boundsha789",
        "bound_tree_hash": "boundtree012",
        "floor_hash": "floorhash345",
        "overlay_hash": "overlayhash678",
        "seed_hash": "seedhash901",
        "displaced": [
            {
                "path": "some/path.py",
                "original_sha256": "aaa111",
                "installed_floor_sha256": "bbb222",
            }
        ],
    }


# ID: 880493b0-499a-48cb-affc-2058affc5146
def test_TargetBinding_to_payload():
    binding = TargetBinding(
        subject_path="src/app.py",
        subject_sha="a" * 40,
        subject_tree_hash="b" * 40,
        bound_repo_path="/repo",
        bound_sha="c" * 40,
        bound_tree_hash="d" * 40,
        floor_hash="e" * 40,
        overlay_hash="f" * 40,
        seed_hash="0" * 40,
        displaced=[],
    )

    payload = binding.to_payload()

    assert payload == {
        "subject_path": "src/app.py",
        "subject_sha": "a" * 40,
        "subject_tree_hash": "b" * 40,
        "bound_repo_path": "/repo",
        "bound_sha": "c" * 40,
        "bound_tree_hash": "d" * 40,
        "floor_hash": "e" * 40,
        "overlay_hash": "f" * 40,
        "seed_hash": "0" * 40,
        "displaced": [],
    }


from shared.models.target_binding import validate_binding_payload


# ID: 47c0a675-b043-4a03-bc3a-6b664f2a6032
def test_validate_binding_payload():
    valid_payload = {
        "subject_path": "src/app.py",
        "subject_sha": "a" * 40,
        "subject_tree_hash": "b" * 40,
        "bound_repo_path": "repo",
        "bound_sha": "c" * 40,
        "bound_tree_hash": "d" * 40,
        "floor_hash": "e" * 64,
        "overlay_hash": "f" * 64,
        "seed_hash": "1" * 64,
        "displaced": [
            {
                "path": "vendor/lib.py",
                "original_sha256": "2" * 64,
                "installed_floor_sha256": "3" * 64,
            }
        ],
    }

    assert validate_binding_payload(valid_payload) is None


from pathlib import Path
from types import SimpleNamespace

from shared.models.target_binding import evaluation_view


# ID: aa999854-5e2b-4789-b8c7-c066edb44ea5
def test_evaluation_view():
    displaced = SimpleNamespace(path="src/apparatus/floor.txt")
    binding = SimpleNamespace(
        subject_path="/tmp/subject_snapshot",
        subject_sha="abc123",
        bound_repo_path="/tmp/execution_copy",
        floor_hash="floor-hash",
        overlay_hash="overlay-hash",
        displaced=[displaced],
    )
    core_context = SimpleNamespace(target_binding=binding)

    root, scope = evaluation_view(core_context)

    assert root == Path("/tmp/subject_snapshot")
    assert scope == {
        "scope": "subject",
        "root": "/tmp/subject_snapshot",
        "subject_sha": "abc123",
        "apparatus_excluded": {
            "execution_copy": "/tmp/execution_copy",
            "floor_hash": "floor-hash",
            "overlay_hash": "overlay-hash",
            "displaced_paths": ["src/apparatus/floor.txt"],
        },
    }
