"""Law apply: reading a proposal into memory, and the D5 warnings CORE computes."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from body.governance.law_custody.law_warnings import compute_warnings
from body.governance.law_custody.proposal import (
    ProposalError,
    parse_declared_warnings,
    parse_removals,
    read_proposal,
)


GOVERNED = (
    ".intent/",
    ".specs/",
    "CLAUDE.md",
    ".claude/settings.json",
    ".claude/hooks/",
)


def _proposal(tmp_path: Path, md: str, files: dict[str, bytes]) -> Path:
    root = tmp_path / "law-proposals" / "0001-test"
    (root / "files").mkdir(parents=True)
    (root / "proposal.md").write_text(md, encoding="utf-8")
    for rel, content in files.items():
        target = root / "files" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return tmp_path / "law-proposals"


MD = """# Proposal 0001

## Declared warnings

1. ADR-1's meaning changes:
   the gate is redefined.
2. Scope widened.

## Remove

- `.specs/old.md` (superseded)

## Approval

(pending)
"""


def test_reads_files_removals_and_declared_warnings(tmp_path: Path) -> None:
    proposals = _proposal(tmp_path, MD, {".specs/new.md": b"hello\n"})
    proposal = read_proposal(proposals, "0001-test", GOVERNED)
    assert [f.path for f in proposal.files] == [".specs/new.md"]
    assert proposal.removals == (".specs/old.md",)
    assert proposal.declared_warnings == (
        "ADR-1's meaning changes: the gate is redefined.",
        "Scope widened.",
    )
    assert proposal.paths() == [".specs/new.md", ".specs/old.md"]
    assert len(proposal.digest) == 64


def test_editing_the_folder_after_reading_changes_nothing(tmp_path: Path) -> None:
    proposals = _proposal(tmp_path, MD, {".specs/new.md": b"hello\n"})
    proposal = read_proposal(proposals, "0001-test", GOVERNED)
    (proposals / "0001-test" / "files" / ".specs" / "new.md").write_bytes(b"evil\n")
    assert proposal.files[0].content == b"hello\n"


def test_digest_changes_with_any_byte(tmp_path: Path) -> None:
    proposals = _proposal(tmp_path, MD, {".specs/new.md": b"hello\n"})
    first = read_proposal(proposals, "0001-test", GOVERNED).digest
    (proposals / "0001-test" / "files" / ".specs" / "new.md").write_bytes(b"hello!\n")
    assert read_proposal(proposals, "0001-test", GOVERNED).digest != first


@pytest.mark.parametrize("bad_id", ["../x", "a/b", "", ".hidden"])
def test_refuses_ids_that_are_paths(tmp_path: Path, bad_id: str) -> None:
    proposals = _proposal(tmp_path, MD, {".specs/new.md": b"x"})
    with pytest.raises(ProposalError):
        read_proposal(proposals, bad_id, GOVERNED)


def test_refuses_non_governed_paths(tmp_path: Path) -> None:
    proposals = _proposal(tmp_path, "# p\n", {"src/evil.py": b"x"})
    with pytest.raises(ProposalError, match="not governed text"):
        read_proposal(proposals, "0001-test", GOVERNED)


def test_refuses_symlinks(tmp_path: Path) -> None:
    proposals = _proposal(tmp_path, "# p\n", {".specs/a.md": b"x"})
    os.symlink("/etc/passwd", proposals / "0001-test" / "files" / ".specs" / "b.md")
    with pytest.raises(ProposalError, match="regular file"):
        read_proposal(proposals, "0001-test", GOVERNED)


def test_refuses_empty_and_write_plus_remove(tmp_path: Path) -> None:
    proposals = _proposal(tmp_path, "# p\n", {})
    with pytest.raises(ProposalError, match="nothing"):
        read_proposal(proposals, "0001-test", GOVERNED)
    md = "# p\n\n## Remove\n\n- `.specs/a.md`\n"
    proposals = _proposal(tmp_path / "2", md, {".specs/a.md": b"x"})
    with pytest.raises(ProposalError, match="written and removed"):
        read_proposal(proposals, "0001-test", GOVERNED)


def test_remove_item_without_path_is_refused() -> None:
    with pytest.raises(ProposalError):
        parse_removals("## Remove\n\n- nothing to see\n")
    assert parse_removals("Remove: nothing.\n") == ()
    assert parse_declared_warnings("# no such section\n") == ()


def _rules(*rules: tuple[str, str]) -> bytes:
    return json.dumps(
        {"rules": [{"id": rid, "enforcement": level} for rid, level in rules]}
    ).encode()


def test_rule_added_removed_and_weakened() -> None:
    path = ".intent/rules/architecture/x.json"
    old = {path: _rules(("a", "blocking"), ("b", "reporting"))}
    new = {path: _rules(("a", "reporting"), ("c", "advisory"))}
    found = {(w.category, w.weakening) for w in compute_warnings(old, new)}
    assert ("enforcement_changed", True) in found
    assert ("rule_removed", True) in found
    assert ("rule_added", False) in found


def test_raising_a_level_is_not_weakening() -> None:
    path = ".intent/rules/architecture/x.json"
    warnings = compute_warnings(
        {path: _rules(("a", "reporting"))}, {path: _rules(("a", "blocking"))}
    )
    assert [(w.category, w.weakening) for w in warnings] == [
        ("enforcement_changed", False)
    ]


def test_excludes_added_and_applies_to_narrowed() -> None:
    path = ".intent/enforcement/mappings/architecture/x.yaml"
    old = {
        path: b"""
mappings:
  rule.one:
    engine: ast_gate
    scope:
      applies_to: ["src/**/*.py", "features/**/*.py"]
      excludes: []
"""
    }
    new = {
        path: b"""
mappings:
  rule.one:
    engine: ast_gate
    scope:
      applies_to: ["src/**/*.py"]
      excludes: ["src/body/x.py"]
"""
    }
    categories = [w.category for w in compute_warnings(old, new)]
    assert categories == ["exclude_added", "applies_to_narrowed"]


def test_constitutional_core_and_contract_listed_first() -> None:
    new = {
        ".intent/rules/governance/g.json": _rules(("g", "blocking")),
        "CLAUDE.md": b"new",
        ".specs/x.md": b"x",
    }
    warnings = compute_warnings({}, new)
    assert [w.category for w in warnings][:2] == [
        "constitutional_core",
        "assistant_contract",
    ]


def test_unchanged_paths_raise_nothing() -> None:
    same = {".intent/rules/governance/g.json": _rules(("g", "blocking"))}
    assert compute_warnings(same, dict(same)) == []


def test_governed_exclusion_added_is_weakening() -> None:
    # #1392: the audit honours a governed_exclusions entry's `file` exactly
    # like scope.excludes, so adding one is an exemption.
    path = ".intent/enforcement/mappings/code/x.yaml"
    old = {
        path: b"mappings:\n  r.one:\n    engine: ast_gate\n    governed_exclusions: []\n"
    }
    new = {
        path: b"mappings:\n  r.one:\n    engine: ast_gate\n"
        b"    governed_exclusions:\n      - file: src/a.py\n        reason: x\n"
    }
    warnings = compute_warnings(old, new)
    assert [(w.category, w.weakening) for w in warnings] == [("exclude_added", True)]
    assert "src/a.py" in warnings[0].message


def test_dead_code_baseline_gain_is_weakening() -> None:
    path = ".intent/enforcement/config/dead_code_baseline.yaml"
    f = b'  - symbol: "src/a.py::f"\n    reason: r\n'
    g = b'  - symbol: "src/b.py::g"\n    reason: r\n'
    old = {path: b"baseline:\n" + f}
    new = {path: b"baseline:\n" + f + g}
    warnings = compute_warnings(old, new)
    assert [(w.category, w.message, w.weakening) for w in warnings] == [
        ("baseline_added", "dead-code baseline gains src/b.py::g", True)
    ]
    # Shrinking the baseline is not a warning.
    assert compute_warnings(new, old) == []


def test_dead_code_baseline_end_date_moved_later_or_dropped_is_weakening() -> None:
    path = ".intent/enforcement/config/dead_code_baseline.yaml"
    entry = b'baseline:\n  - symbol: "src/a.py::f"\n    reason: r\n'
    dated = {path: entry + b"    until: 2027-03-31\n"}
    later = {path: entry + b"    until: 2027-06-30\n"}
    sooner = {path: entry + b"    until: 2027-01-31\n"}
    undated = {path: entry}
    for new in (later, undated):
        (w,) = compute_warnings(dated, new)
        assert (w.category, w.weakening) == ("baseline_extended", True)
        assert "was 2027-03-31" in w.message
    assert compute_warnings(dated, sooner) == []


_MAPPING = """mappings:
  r.one:
    engine: ast_gate
    params: {{max_lines: {limit}}}
    scope:
      applies_to: ["src/**/*.py"]
      excludes: [{excludes}]
"""


def _mapping(limit: int = 400, excludes: str = "") -> bytes:
    return _MAPPING.format(limit=limit, excludes=excludes).encode()


def test_changed_check_in_a_mapping_is_listed_as_may_narrow() -> None:
    # #1640: a file-length limit raised from 400 to 4000 was not seen.
    path = ".intent/enforcement/mappings/code/x.yaml"
    (warning,) = compute_warnings({path: _mapping(400)}, {path: _mapping(4000)})
    assert (warning.category, warning.weakening) == ("check_changed", True)
    assert "r.one" in warning.message
    assert "may narrow what it finds" in warning.message


def test_a_pre_selection_added_to_a_mapping_is_a_changed_check() -> None:
    path = ".intent/enforcement/mappings/code/x.yaml"
    new = _mapping() + b"    requires_findings_from: [r.other]\n"
    (warning,) = compute_warnings({path: _mapping()}, {path: new})
    assert warning.category == "check_changed"


def test_a_moved_rule_and_mapping_are_not_listed() -> None:
    # #1640: a rule moved to another file is neither removed nor added.
    old_rules, new_rules = ".intent/rules/a/x.json", ".intent/rules/b/y.json"
    old_map = ".intent/enforcement/mappings/a/x.yaml"
    new_map = ".intent/enforcement/mappings/b/y.yaml"
    old = {old_rules: _rules(("r.one", "blocking")), old_map: _mapping()}
    new = {
        old_rules: None,
        old_map: None,
        new_rules: _rules(("r.one", "blocking")),
        new_map: _mapping(),
    }
    assert compute_warnings(old, new) == []


def test_a_rule_loosened_while_it_moves_is_listed_at_its_new_file() -> None:
    old_rules, new_rules = ".intent/rules/a/x.json", ".intent/rules/b/y.json"
    old_map = ".intent/enforcement/mappings/a/x.yaml"
    new_map = ".intent/enforcement/mappings/b/y.yaml"
    old = {
        old_rules: _rules(("r.one", "blocking"), ("r.two", "blocking")),
        old_map: _mapping(400),
    }
    new = {
        old_rules: _rules(("r.two", "blocking")),
        old_map: None,
        new_rules: _rules(("r.one", "reporting")),
        new_map: _mapping(4000, '"src/a.py"'),
    }
    found = [(w.category, w.path) for w in compute_warnings(old, new)]
    assert found == [
        ("exclude_added", new_map),
        ("check_changed", new_map),
        ("enforcement_changed", new_rules),
    ]


def test_a_removed_rule_is_still_listed_when_another_one_moves() -> None:
    a, b = ".intent/rules/a.json", ".intent/rules/b.json"
    old = {a: _rules(("r.one", "blocking"), ("r.two", "blocking"))}
    new = {a: None, b: _rules(("r.one", "blocking"))}
    (warning,) = compute_warnings(old, new)
    assert (warning.category, warning.path) == ("rule_removed", a)
    assert "r.two" in warning.message
