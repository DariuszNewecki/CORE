from __future__ import annotations

from shared.infrastructure.intent.law_state import LawState


# ID: ff0559e3-0c94-42a4-8fc5-a4aca5c2e77b
def test_LawState():
    state = LawState(relationship="MATCH", head_sha="abc123")

    assert state.relationship == "MATCH"
    assert state.head_sha == "abc123"
    assert state.record_digest is None
    assert state.evaluated_digest is None
    assert state.drift_paths == []
    assert state.reason is None


import hashlib

from shared.infrastructure.intent.law_state import law_digest


# ID: 1b5fbf4e-7550-4d6c-bb61-c0e29eadb939
def test_law_digest():
    blobs = {"b.py": "blob2", "a.py": "blob1"}
    result = law_digest(blobs)

    expected_payload = "a.py\0blob1\nb.py\0blob2\n"
    expected = hashlib.sha256(expected_payload.encode("utf-8")).hexdigest()

    assert result == expected
    # Order-independent: equal maps give equal digests.
    assert law_digest({"a.py": "blob1", "b.py": "blob2"}) == result


from unittest.mock import patch

from shared.infrastructure.intent.law_state import observe_law_state


# ID: 4bd1b201-bba9-4e2c-b76d-02f0c3413f6c
def test_observe_law_state(tmp_path):
    intent_root = tmp_path / ".intent"
    intent_root.mkdir()
    top = tmp_path

    record = {"a.json": "hash1"}
    evaluated = {"a.json": "hash1"}

    mock_git = patch("shared.infrastructure.intent.law_state.GitService").start()
    mock_git_cls = mock_git
    mock_git_cls.toplevel_of.return_value = top
    git_instance = mock_git_cls.return_value
    git_instance.has_head.return_value = True
    git_instance.get_current_commit.return_value = "abc123"
    git_instance.ls_tree_blobs.return_value = record
    git_instance.hash_working_paths.return_value = evaluated
    git_instance.changed_paths.return_value = []

    try:
        state = observe_law_state(intent_root)
    finally:
        patch.stopall()

    assert state.relationship == "MATCH"
    assert state.head_sha == "abc123"
    assert state.drift_paths == []


from unittest.mock import MagicMock

from shared.infrastructure.intent.law_state import law_drift_findings


# ID: d69d5a99-2343-421e-83a7-a2961bd62e04
def test_law_drift_findings():
    state = MagicMock()
    state.relationship = "DRIFT"
    state.head_sha = "abcdef1234567890"
    state.record_digest = "rec-digest"
    state.evaluated_digest = "eval-digest"
    state.reason = None
    state.drift_paths = [".intent/law.py", ".intent/rules.py"]

    findings = law_drift_findings(state)

    assert len(findings) == 2
    assert {f.file_path for f in findings} == {".intent/law.py", ".intent/rules.py"}
    for finding in findings:
        assert finding.check_id == "governance.law_drift"
        assert finding.severity.name == "MEDIUM"
        assert finding.context["finding_type"] == "LAW_DRIFT"
        assert finding.context["relationship"] == "DRIFT"
        assert finding.context["head_sha"] == "abcdef1234567890"
