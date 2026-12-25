from __future__ import annotations

from shared.infrastructure.intent.vocabulary_register_validator import (
    RegisterCasingReport,
)


# ID: c8c7a886-26ff-4394-9040-512edac9b37d
def test_RegisterCasingReport():
    report = RegisterCasingReport(violations=["UPPERCASE token", "MixedCase token"])
    assert report.violations == ["UPPERCASE token", "MixedCase token"]
    assert isinstance(report.violations, list)

    empty_report = RegisterCasingReport(violations=[])
    assert empty_report.violations == []


import json
from pathlib import Path

from shared.infrastructure.intent.vocabulary_register_validator import (
    check_register_casing,
)


# ID: 280d6e51-90c8-422e-912f-91032755d304
def test_check_register_casing(tmp_path: Path):
    intent_root = tmp_path / "intent"
    (intent_root / "META").mkdir(parents=True)

    (intent_root / "sample.yaml").write_text(
        "phase: build\naudit_severity: high\n", encoding="utf-8"
    )
    (intent_root / "config.json").write_text(
        json.dumps({"authority": "owner"}), encoding="utf-8"
    )
    (intent_root / "META" / "enums.json").write_text(
        json.dumps(
            {
                "definitions": {
                    "authority": {"enum": ["owner", "editor"]},
                    "phase": {"enum": ["build", "test"]},
                }
            }
        ),
        encoding="utf-8",
    )

    report = check_register_casing(intent_root)

    assert report.violations == []
