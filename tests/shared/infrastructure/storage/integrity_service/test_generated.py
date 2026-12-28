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
