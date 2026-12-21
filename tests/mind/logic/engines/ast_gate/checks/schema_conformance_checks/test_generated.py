from __future__ import annotations

import ast
import json
from pathlib import Path

from mind.logic.engines.ast_gate.checks.schema_conformance_checks import (
    SchemaConformanceChecks,
)


# ID: d2d711f7-8dc0-436d-91ba-66e906246747
def test_SchemaConformanceChecks_extract_class_annotated_fields() -> None:
    source = (
        "class Sample:\n"
        "    __tablename__: ClassVar[str] = 'sample'\n"
        "    name: str\n"
        "    count: int = 0\n"
        "    def method(self) -> None:\n"
        "        local: int = 5\n"
    )
    tree = ast.parse(source)
    class_node = tree.body[0]
    assert isinstance(class_node, ast.ClassDef)

    result = SchemaConformanceChecks.extract_class_annotated_fields(class_node)

    assert result == {"name": 3, "count": 4}


# ID: c1a6c1ab-c57b-4367-a950-ab9fa256c32f
def test_SchemaConformanceChecks_check_schema_contract_fields(tmp_path: Path) -> None:
    contract = {
        "governed_classes": ["Foo"],
        "properties": {"a": {}, "b": {}},
        "required": ["a", "b"],
    }
    contract_path = tmp_path / "contract.json"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")

    source = "class Foo:\n    a: int\n    b: str\n"
    tree = ast.parse(source)

    findings = SchemaConformanceChecks.check_schema_contract_fields(
        tree, contract_path, "foo.py"
    )
    assert findings == []
