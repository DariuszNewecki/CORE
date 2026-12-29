from __future__ import annotations

from shared.models.drift_models import DriftReport


# ID: c24fae8d-1ef6-4b21-a018-3bdd609d426c
def test_DriftReport():
    report = DriftReport(
        missing_in_code=["foo", "bar"],
        undeclared_in_manifest=["baz"],
        mismatched_mappings=[{"manifest": "a", "code": "b"}],
    )

    assert report.missing_in_code == ["foo", "bar"]
    assert report.undeclared_in_manifest == ["baz"]
    assert report.mismatched_mappings == [{"manifest": "a", "code": "b"}]

    assert report.to_dict() == {
        "missing_in_code": ["foo", "bar"],
        "undeclared_in_manifest": ["baz"],
        "mismatched_mappings": [{"manifest": "a", "code": "b"}],
    }
