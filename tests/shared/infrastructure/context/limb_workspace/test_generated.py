from __future__ import annotations

from pathlib import Path

from shared.infrastructure.context.limb_workspace import LimbWorkspace


# ID: 2a3baa01-99de-4d17-a2b5-e5ea1f4c375f
def test_LimbWorkspace(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "existing.py").write_text("print('disk')\n", encoding="utf-8")

    workspace = LimbWorkspace(
        repo_root=tmp_path,
        crate_files={
            "src/new_module.py": "print('crate')\n",
            "src/existing.py": "print('override')\n",
        },
    )

    assert workspace.read_text("src/new_module.py") == "print('crate')\n"
    assert workspace.read_text("./src/existing.py") == "print('override')\n"
    assert workspace.exists("src/new_module.py") is True
    assert workspace.exists("src/existing.py") is True
    assert workspace.exists("src/missing.py") is False

    files = workspace.list_files(directory="src", pattern="*.py")
    assert "src/new_module.py" in files
    assert "src/existing.py" in files

    crate_content = workspace.get_crate_content()
    assert crate_content == {
        "src/new_module.py": "print('crate')\n",
        "src/existing.py": "print('override')\n",
    }
    crate_content["mutated"] = "x"
    assert "mutated" not in workspace.get_crate_content()


# ID: 46679f5f-7e0f-40ef-af33-a4e42975a701
def test_limb_workspace_read_text(tmp_path: Path):
    crate = {"src/app.py": "print('from crate')\n"}
    workspace = LimbWorkspace(tmp_path, crate_files=crate)

    disk_file = tmp_path / "README.md"
    disk_file.write_text("hello disk\n", encoding="utf-8")

    assert workspace.read_text("src/app.py") == "print('from crate')\n"
    assert workspace.read_text("./README.md") == "hello disk\n"


# ID: c30e9505-ee9e-45fa-873f-ba140ba775dd
def test_LimbWorkspace_exists(tmp_path):
    ws = LimbWorkspace(tmp_path, crate_files={"src/app.py": "print('hi')"})

    # Exists in virtual crate files
    assert ws.exists("./src/app.py") is True

    # Exists on physical disk
    physical = tmp_path / "README.md"
    physical.write_text("hi")
    assert ws.exists("README.md") is True

    # Does not exist anywhere
    assert ws.exists("missing/file.txt") is False


# ID: 664709cb-7618-40e4-9a53-934287e42d3a
def test_limbworkspace_list_files(tmp_path):
    from shared.infrastructure.context.limb_workspace import LimbWorkspace

    # Create physical files on disk within the repo root
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "physical_file.py").write_text("# physical")

    # Virtual crate files, including one inside src and one outside
    crate_files = {
        "src/virtual_file.py": "print('virtual')",
        "src/nested/virtual_nested.py": "print('nested')",
        "docs/readme.py": "should not be listed",
    }

    workspace = LimbWorkspace(repo_root=tmp_path, crate_files=crate_files)

    result = workspace.list_files(directory="src", pattern="*.py")

    assert result == sorted(
        [
            "src/physical_file.py",
            "src/virtual_file.py",
            "src/nested/virtual_nested.py",
        ]
    )


# ID: 6b33ff3f-fac1-47c3-8ef0-b8b1a7de0e50
def test_LimbWorkspace_get_crate_content():
    crate_files = {"README.md": "hello", "src/app.py": "print('hi')"}
    workspace = LimbWorkspace(repo_root=Path("/tmp/repo"), crate_files=crate_files)

    content = workspace.get_crate_content()

    assert content == crate_files
    # Returned dict must be a copy, not the internal mapping
    content["new_file.py"] = "x"
    assert "new_file.py" not in workspace.get_crate_content()
