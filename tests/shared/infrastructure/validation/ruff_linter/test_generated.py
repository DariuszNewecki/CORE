from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch


# ID: 8b65a252-bd65-42b8-be6f-2d08742b8a05
def test_fix_and_lint_code_with_ruff(tmp_path):
    from shared.infrastructure.validation.ruff_linter import fix_and_lint_code_with_ruff

    repo_root = tmp_path
    (repo_root / "var" / "tmp").mkdir(parents=True, exist_ok=True)

    fixed_source = "import os\n\nprint('hi')\n"
    violation_payload = [
        {
            "code": "F401",
            "message": "'os' imported but unused",
            "location": {"row": 1},
        }
    ]

    fix_result = MagicMock(stdout="")
    lint_result = MagicMock(stdout=json.dumps(violation_payload))

    # ID: 20f22723-edff-447b-8bcd-51d29658c23b
    def fake_run_command(cmd):
        if "--fix" in cmd:
            # simulate the fix being written to the temp file
            target = Path(cmd[2])
            target.write_text(fixed_source, encoding="utf-8")
            return fix_result
        return lint_result

    with patch(
        "shared.infrastructure.validation.ruff_linter.run_command",
        side_effect=fake_run_command,
    ):
        code, violations = fix_and_lint_code_with_ruff(
            "import os\nprint('hi')\n", repo_root, display_filename="snippet.py"
        )

    assert code == fixed_source
    assert violations == [
        {
            "rule": "F401",
            "message": "'os' imported but unused",
            "line": 1,
            "severity": "warning",
            "file": "snippet.py",
        }
    ]
