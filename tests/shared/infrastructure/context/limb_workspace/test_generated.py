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
