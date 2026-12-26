from __future__ import annotations

from shared.infrastructure.external_target_binding import ExternalTargetBindingError


# ID: e25a8313-360b-45e5-9031-2ba48a9928b5
def test_ExternalTargetBindingError():
    error = ExternalTargetBindingError(
        "binding invariant failed: target path is not canonical"
    )

    assert isinstance(error, Exception)
    assert "target path is not canonical" in str(error)
    assert "database_url_value" not in str(error)


from pathlib import Path
from unittest.mock import patch

from shared.infrastructure.external_target_binding import (
    validate_external_target_binding,
)


# ID: a650612b-7cd4-4d67-8f78-b74d8b5fd85a
def test_validate_external_target_binding(tmp_path: Path, monkeypatch):
    # Build a fake external target with .git and .intent/ plus a separate CORE root.
    core_root = tmp_path / "core"
    core_root.mkdir()
    target = tmp_path / "external"
    target.mkdir()
    (target / ".git").mkdir()
    (target / ".intent").mkdir()

    # Patch the module-local helpers so no real filesystem/git resolution occurs.
    # _resolve_existing and _git_toplevel are referenced by name inside the symbol.
    with (
        patch(
            "shared.infrastructure.external_target_binding._resolve_existing",
            side_effect=lambda _label, p: Path(p).resolve(),
        ),
        patch(
            "shared.infrastructure.external_target_binding._git_toplevel",
            return_value=str(target),
        ),
        patch(
            "shared.infrastructure.external_target_binding.logger",
        ),
    ):
        result = validate_external_target_binding(
            target,
            repo_path_value=str(target),
            mind_value=str(target / ".intent"),
            database_url_value="postgresql://user:pass@localhost/db",
            core_repo_root=core_root,
        )

    assert result == target.resolve()
