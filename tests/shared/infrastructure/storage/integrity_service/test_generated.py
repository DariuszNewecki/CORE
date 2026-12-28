from __future__ import annotations


# ID: 0ff46c24-b416-448f-b032-7c8f472c80ad
def test_IntegrityService(tmp_path):
    from shared.infrastructure.storage.integrity_service import IntegrityService

    repo_root = tmp_path / "repo"
    src_dir = repo_root / "src"
    src_dir.mkdir(parents=True)
    (src_dir / "module_a.py").write_text("print('hello')\n", encoding="utf-8")
    (src_dir / "module_b.py").write_text("print('world')\n", encoding="utf-8")

    service = IntegrityService(repo_root=repo_root)

    # Happy path: create a baseline and verify it is immediately valid
    baseline_path = service.create_baseline(label="happy")
    assert baseline_path.exists()
    assert baseline_path.parent == service.integrity_dir
    assert baseline_path.name == "baseline_happy.json"

    result = service.verify_integrity(label="happy")
    assert result.ok is True
    assert result.errors == []

    # Modifying a file should be detected
    (src_dir / "module_a.py").write_text("print('changed')\n", encoding="utf-8")
    result_modified = service.verify_integrity(label="happy")
    assert result_modified.ok is False
    assert any("MODIFIED" in e for e in result_modified.errors)


import json
from unittest.mock import patch

from shared.infrastructure.storage.integrity_service import IntegrityService


# ID: 534a3867-5b19-4f9f-a673-79b1a27d186e
def test_IntegrityService_create_baseline(tmp_path):
    service = IntegrityService(tmp_path)

    with patch.object(
        service, "_hash_codebase", return_value={"src/app.py": "abc123"}
    ) as mock_hash:
        output_path = service.create_baseline(label="demo")

    mock_hash.assert_called_once_with()
    assert output_path == tmp_path / "var" / "integrity" / "baseline_demo.json"
    assert output_path.exists()

    manifest = json.loads(output_path.read_text(encoding="utf-8"))
    assert manifest["metadata"]["label"] == "demo"
    assert manifest["metadata"]["repo_root"] == str(tmp_path)
    assert manifest["metadata"]["timestamp"]
    assert manifest["files"] == {"src/app.py": "abc123"}


# ID: 887ded46-7ad6-492b-a7bd-7a831718d18b
def test_IntegrityService_verify_integrity(tmp_path):
    service = IntegrityService(repo_root=tmp_path)

    current_state = {"src/foo.py": "hash_foo", "src/bar.py": "hash_bar"}
    (service.integrity_dir / "baseline_default.json").write_text(
        json.dumps({"files": current_state}), encoding="utf-8"
    )

    with patch.object(service, "_hash_codebase", return_value=dict(current_state)):
        result = service.verify_integrity()

    assert result.ok is True
    assert result.errors == []
    assert "checked_at" in result.metadata
