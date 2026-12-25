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
