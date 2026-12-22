from __future__ import annotations

from dataclasses import dataclass

from shared.utils.dataclass_dict import DataclassDict


# ID: 30a1ea92-4799-453c-87a2-76604af5f7c6
def test_DataclassDict_to_dict():
    @dataclass
    # ID: e91e1463-321f-44dd-a068-5d5e1da91db1
    class Inner:
        x: int
        y: str

    @dataclass
    # ID: 7c306ee7-8102-449b-9af2-8a9e593236ca
    class Outer(DataclassDict):
        name: str
        inner: Inner
        values: list[int]

    outer = Outer(name="example", inner=Inner(x=1, y="a"), values=[1, 2, 3])

    result = outer.to_dict()

    assert result == {
        "name": "example",
        "inner": {"x": 1, "y": "a"},
        "values": [1, 2, 3],
    }
