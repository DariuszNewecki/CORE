"""The two publication rules about what an item is made of."""

from __future__ import annotations

from mind.logic.engines.publication_gate.structure import authority, composition


def test_authority() -> None:
    params = {"required": {"requirement": {"issued_by": "body"}}}

    def judge(refs: list[dict[str, str]]) -> list[str]:
        items = {
            "r1": {"type": "requirement", "refs": refs},
            "b1": {"type": "body"},
            "c1": {"type": "clause"},
        }
        found = authority({"items": items}, "authority", params)
        return [finding.message for finding in found]

    assert judge([{"rel": "issued_by", "to": "b1"}]) == []
    assert judge([]) == ["r1: a requirement needs exactly one issued_by ref, has 0"]
    assert judge([{"rel": "issued_by", "to": "c1"}]) == [
        "r1: issued_by ref to c1 is a clause, not a body"
    ]


def test_composition() -> None:
    params = {"kinds": {"model": ["policy"], "structure": ["document_type"]}}

    def judge(refs: list[dict[str, str]]) -> list[str]:
        items = {
            "p1": {"type": "policy", "refs": refs},
            "dt1": {"type": "document_type", "value": {"rank": 1}},
        }
        found = composition({"items": items}, "composition", params)
        return [finding.item for finding in found]

    assert judge([{"rel": "document_type", "to": "dt1"}]) == []
    assert judge([]) == ["p1"]
    unknown = {"items": {"x1": {"type": "folder"}}}
    assert [f.message for f in composition(unknown, "composition", params)] == [
        "x1: type folder has no kind"
    ]
