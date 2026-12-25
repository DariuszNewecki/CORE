from __future__ import annotations

from shared.infrastructure.intent.law_root_gate import LawRootRefusal


# ID: f475c75c-95df-4a59-9d19-0f8dea5aef48
def test_LawRootRefusal():
    exc = LawRootRefusal("law root is not governed")
    assert isinstance(exc, RuntimeError)
    assert str(exc) == "law root is not governed"
    assert exc.exit_code == 78


from pathlib import Path

from shared.infrastructure.intent.law_root_gate import law_root_problem


# ID: c79f3ea0-8bc4-4f5e-af0b-b48c0c4ed220
def test_law_root_problem(tmp_path: Path) -> None:
    mind = tmp_path / "service_mind"
    rules = mind / "rules"
    rules.mkdir(parents=True)
    (rules / "rule.yaml").write_text("id: rule-1\n", encoding="utf-8")

    assert law_root_problem(mind) is None
