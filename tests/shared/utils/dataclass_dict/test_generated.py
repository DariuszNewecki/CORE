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


from dataclasses import field


# ID: 173d60a0-1f22-4e5e-aa17-08d52d55534c
def test_DataclassDict():
    @dataclass
    # ID: 9d0b8f17-e9be-4a4a-9674-68d73aa91135
    class Inner(DataclassDict):
        value: int

    @dataclass
    # ID: 81861795-ee33-441c-90b1-10728dded1fb
    class Outer(DataclassDict):
        name: str
        inner: Inner
        items: list[int] = field(default_factory=list)

    obj = Outer(name="example", inner=Inner(value=42), items=[1, 2, 3])
    result = obj.to_dict()

    assert result == {
        "name": "example",
        "inner": {"value": 42},
        "items": [1, 2, 3],
    }
    assert isinstance(result, dict)
