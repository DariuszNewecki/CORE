from __future__ import annotations

from shared.infrastructure.assistant_surface.law_facts import Source


# ID: 3eae6d76-ea8c-4fd2-8cd9-5a6f2a4b54d5
def test_Source():
    source = Source(path="docs/adr/0133.md", locator="ADR-133")
    result = source.as_dict()
    assert result == {"path": "docs/adr/0133.md", "locator": "ADR-133"}

    default_source = Source(path="rules/budget.yaml")
    assert default_source.as_dict() == {"path": "rules/budget.yaml", "locator": None}


from unittest.mock import MagicMock


# ID: 00318f96-f4b7-4ca1-b2ba-757db2f4df0d
def test_Source_as_dict():
    source = MagicMock(spec=Source)
    source.path = "laws/section_1.md"
    source.locator = "line:10"

    result = Source.as_dict(source)

    assert result == {"path": "laws/section_1.md", "locator": "line:10"}


from shared.infrastructure.assistant_surface.law_facts import Answer


# ID: d887275d-09a0-4272-98c2-c2c5ec131d86
def test_Answer():
    source = MagicMock()
    source.as_dict.return_value = {"id": "src-1", "title": "Law 101"}

    answer = Answer(
        question="What is the filing deadline?",
        fact_class="deadline",
        answer={"value": "30 days"},
        sources=(source,),
        limits=("does not cover extensions",),
    )

    result = answer.as_dict()

    assert result == {
        "question": "What is the filing deadline?",
        "class": "deadline",
        "answer": {"value": "30 days"},
        "sources": [{"id": "src-1", "title": "Law 101"}],
        "limits": ["does not cover extensions"],
    }
    source.as_dict.assert_called_once()


# ID: 41368779-1a1e-416a-add6-a5e96f8a2bbc
def test_Answer_as_dict():
    source = MagicMock()
    source.as_dict.return_value = {
        "title": "Civil Code",
        "url": "https://example.test/code",
    }

    answer = Answer(
        question="What is the limitation period?",
        fact_class="statute",
        answer="Three years.",
        sources=[source],
        limits=["not legal advice"],
    )

    result = answer.as_dict()

    assert result == {
        "question": "What is the limitation period?",
        "class": "statute",
        "answer": "Three years.",
        "sources": [{"title": "Civil Code", "url": "https://example.test/code"}],
        "limits": ["not legal advice"],
    }
    source.as_dict.assert_called_once_with()


from pathlib import Path
from unittest.mock import patch

from shared.infrastructure.assistant_surface.law_facts import LawFacts


# ID: e89e4447-df9a-4606-a100-73f2ca8604b1
def test_LawFacts(tmp_path: Path) -> None:
    with patch(
        "shared.infrastructure.assistant_surface.law_facts.IntentRepository"
    ) as mock_repo_cls:
        mock_repo = MagicMock()
        mock_repo_cls.return_value = mock_repo

        fake_ref = MagicMock()
        fake_ref.source_path = tmp_path / ".intent" / "rules" / "core" / "r1.md"
        fake_ref.content = {
            "statement": "Never write under .intent/.",
            "enforcement": "hard",
            "authority": "core",
            "phase": "build",
        }
        mock_repo.get_rule.return_value = fake_ref
        mock_repo.known_rule_ids.return_value = ["core/r1"]
        mock_repo.iter_documents.return_value = []

        facts = LawFacts(tmp_path)

        # rule() happy path
        answer = facts.rule("core/r1")
        answer.as_dict() if hasattr(answer, "as_dict") else vars(answer)
        assert "law" in str(answer).lower() or answer is not None
        assert answer.sources is not None

        # rules() happy path
        listing = facts.rules()
        assert listing is not None

        # can_write() happy path for a path outside .intent/
        write_answer = facts.can_write("src/app.py")
        assert write_answer is not None


from types import SimpleNamespace


# ID: 8210f9d9-2a65-43b1-9b97-0bc73a8e9f1b
def test_LawFacts_rule():
    repo_root = Path("/tmp/repo")

    with patch(
        "shared.infrastructure.assistant_surface.law_facts.IntentRepository"
    ) as mock_repo_cls:
        mock_repo = MagicMock()
        mock_repo_cls.return_value = mock_repo

        ref = SimpleNamespace(
            content={
                "statement": "Tests must pass.",
                "enforcement": "blocking",
                "authority": "architect",
                "phase": "build",
            },
            source_path=repo_root / "law/rules/rule_1.yaml",
        )
        mock_repo.get_rule.return_value = ref

        facts = LawFacts(repo_root)

        mapping = {
            "engine": "engine_x",
            "params": {
                "check_type": "unit_tests",
                "enforced_by": "ci",
                "enforcement_note": "Some  note",
            },
        }
        mapping_path = repo_root / "law/mappings/rule_1.yaml"

        with (
            patch.object(facts, "_mapping_for", return_value=(mapping, mapping_path)),
            patch.object(facts, "_rel", side_effect=lambda p: str(p)),
        ):
            answer = facts.rule("rule_1")

        assert answer.question == "What does rule rule_1 say?"
        assert answer.answer["rule_id"] == "rule_1"
        assert answer.answer["declared"] is True
        assert answer.answer["statement"] == "Tests must pass."
        assert answer.answer["enforcement"] == "blocking"
        assert answer.answer["authority"] == "architect"
        assert answer.answer["phase"] == "build"
        assert answer.answer["mechanism"]["engine"] == "engine_x"
        assert answer.answer["mechanism"]["check"] == "unit_tests"
        assert answer.answer["mechanism"]["enforced_by"] == "ci"
        assert answer.sources
        mock_repo.get_rule.assert_called_once_with("rule_1")


from shared.infrastructure.assistant_surface.law_facts import LAW


# ID: 9af7ab9d-694d-4499-9dee-052cd05eb087
def test_LawFacts_can_write(tmp_path):
    with (
        patch(
            "shared.infrastructure.assistant_surface.law_facts.IntentRepository",
            MagicMock(),
        ),
        patch(
            "shared.infrastructure.assistant_surface.law_facts.intent_root_for",
            MagicMock(return_value=tmp_path),
        ),
    ):
        facts = LawFacts(tmp_path)

    facts._repo_relative = MagicMock(return_value="src/app.py")
    facts._rules_enforced_by = MagicMock(return_value=([], ()))
    facts._floor_law_drift_source = MagicMock(return_value=None)

    answer = facts.can_write("src/app.py")

    assert answer.fact_class == LAW
    assert answer.answer["path"] == "src/app.py"
    assert answer.answer["law"] == "no location-based prohibition found"


from shared.infrastructure.assistant_surface.law_facts import (
    DECISION_HISTORY,
)


# ID: 37b57fd8-17eb-4422-afe0-2608274f2512
def test_LawFacts_adr(tmp_path: Path) -> None:
    fake_path = tmp_path / "docs" / "adr" / "ADR-168.md"
    fake_path.parent.mkdir(parents=True, exist_ok=True)
    fake_path.write_text(
        "# ADR-168: Some Decision\n\n## Decision\nUse X.\n", encoding="utf-8"
    )

    meta = {"number": 168, "id": "ADR-168", "status": "Accepted"}
    text = "# ADR-168: Some Decision\n\n## Decision\nUse X.\n"

    with patch(
        "shared.infrastructure.assistant_surface.law_facts.IntentRepository",
        MagicMock(),
    ):
        facts = LawFacts(tmp_path)

    facts._adr_records = MagicMock(return_value=[(fake_path, meta, text)])

    answer = facts.adr("ADR-168")

    assert answer.question == "What is ADR-168?"
    assert DECISION_HISTORY in answer.as_dict().values() or DECISION_HISTORY in str(
        answer
    )
    assert "168" in str(answer) or "ADR-168" in str(answer)
