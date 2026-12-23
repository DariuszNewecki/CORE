"""architecture.intent.references_resolve — every covered .intent/ field
fires on a dangling reference and stays quiet when the target exists."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from mind.logic.engines.reference_gate import (
    ReferenceGateEngine,
    find_dangling_references,
)


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A minimal repository in which every covered reference resolves."""
    _write(
        tmp_path,
        "src/body/actions.py",
        "@atomic_action(action_id='sync.real')\nasync def a(**kwargs): ...\n",
    )
    _write(tmp_path, "src/will/workers/solo.py", "class SoloWorker: ...\n")
    _write(
        tmp_path,
        "src/will/workers/pkg/__init__.py",
        "from .impl import PkgWorker\n",
    )
    _write(tmp_path, "src/will/workers/pkg/impl.py", "class PkgWorker: ...\n")
    _write(
        tmp_path,
        "src/body/atomic/fix_actions.py",
        "@register_action(action_id='fix.real')\nasync def f(**kwargs): ...\n",
    )
    _write(
        tmp_path,
        ".intent/enforcement/remediation/auto_remediation.yaml",
        "mappings:\n"
        "  rule.active: {action: fix.real, status: ACTIVE}\n"
        "  rule.delegate: {action: fix.real, status: DELEGATE}\n"
        "  rule.flow: {flow: flow.x, status: DELEGATE}\n"
        "  rule.pending: {action: fix.not_built_yet, status: PENDING}\n",
    )
    _write(
        tmp_path,
        ".intent/flows/flow.x.yaml",
        "kind: flow\nflow:\n  flow_id: flow.x\n  steps:\n"
        "    - {ref_id: sync.real, kind: action}\n"
        "    - {ref_id: some.cognitive.role, kind: cognitive}\n",
    )
    _write(
        tmp_path,
        ".intent/enforcement/config/test_coverage.yaml",
        "include_files:\n  - src/will/workers/solo.py\n",
    )
    _write(
        tmp_path,
        ".intent/enforcement/mappings/code/purity.yaml",
        "mappings:\n  purity.no_orphan_files:\n    params:\n"
        "      entry_points: ['src/will/workers/', 'src/body/actions.py']\n",
    )
    _write(
        tmp_path,
        ".intent/workers/solo.yaml",
        "implementation:\n  module: will.workers.solo\n  class: SoloWorker\n",
    )
    _write(
        tmp_path,
        ".intent/workers/pkg.yaml",
        "implementation:\n  module: will.workers.pkg\n  class: PkgWorker\n",
    )
    _write(
        tmp_path,
        ".intent/governance/namespace_manifest.yaml",
        "classifications:\n"
        "  - {path: .intent/workers/solo.yaml}\n"
        "  - {path: .specs/papers/kept.md}\n",
    )
    _write(tmp_path, ".specs/papers/kept.md", "kept\n")
    return tmp_path


def _refs(root: Path) -> set[tuple[str, str]]:
    return {
        (f.context["field"], f.context["reference"])
        for f in find_dangling_references(root)
    }


def test_clean_repository_has_no_findings(repo: Path) -> None:
    assert _refs(repo) == set()


def test_renamed_flow_action_fires(repo: Path) -> None:
    _write(
        repo,
        ".intent/flows/flow.y.yaml",
        "kind: flow\nflow:\n  steps:\n    - {ref_id: sync.renamed, kind: action}\n",
    )
    findings = find_dangling_references(repo)
    assert {(f.context["field"], f.context["reference"]) for f in findings} == {
        ("flow.steps[].ref_id", "sync.renamed")
    }
    assert findings[0].file_path == ".intent/flows/flow.y.yaml"


def test_deleted_include_file_fires(repo: Path) -> None:
    (repo / "src/will/workers/solo.py").unlink()
    refs = _refs(repo)
    assert ("include_files", "src/will/workers/solo.py") in refs
    # The worker declaration pointing at the same module fires too.
    assert ("implementation.module", "will.workers.solo") in refs


def test_missing_entry_point_fires(repo: Path) -> None:
    _write(
        repo,
        ".intent/enforcement/mappings/code/other.yaml",
        "mappings:\n  some.rule:\n    params:\n      entry_points: ['src/gone/']\n",
    )
    assert _refs(repo) == {("some.rule.params.entry_points", "src/gone/")}


def test_worker_class_missing_fires_but_reexport_resolves(repo: Path) -> None:
    _write(
        repo,
        ".intent/workers/pkg.yaml",
        "implementation:\n  module: will.workers.pkg\n  class: RenamedWorker\n",
    )
    assert _refs(repo) == {("implementation.class", "RenamedWorker")}


def test_manifest_checks_intent_and_specs_paths(repo: Path) -> None:
    _write(
        repo,
        ".intent/governance/namespace_manifest.yaml",
        "classifications:\n  - {path: .intent/packs/gone.yaml}\n"
        "  - {path: .specs/northstar/gone.md}\n"
        "  - {path: docs/elsewhere.md}\n",
    )
    assert _refs(repo) == {
        ("classifications[].path", ".intent/packs/gone.yaml"),
        ("classifications[].path", ".specs/northstar/gone.md"),
    }


async def test_engine_dispatches_context_level(repo: Path) -> None:
    engine = ReferenceGateEngine(path_resolver=None)  # type: ignore[arg-type]
    assert ReferenceGateEngine.is_context_level_for("intent_references_resolve")
    (repo / "src/will/workers/solo.py").unlink()
    findings = await engine.verify_context(
        SimpleNamespace(repo_path=repo),  # type: ignore[arg-type]
        {"check_type": "intent_references_resolve"},
    )
    assert findings and all(
        f.check_id == "architecture.intent.references_resolve" for f in findings
    )
    unknown = await engine.verify_context(
        SimpleNamespace(repo_path=repo),  # type: ignore[arg-type]
        {"check_type": "nope"},
    )
    assert unknown[0].check_id == "reference_gate.unknown_check_type"


def _set_remediation_entry(repo: Path, line: str) -> None:
    path = repo / ".intent/enforcement/remediation/auto_remediation.yaml"
    path.write_text(path.read_text(encoding="utf-8") + line, encoding="utf-8")


def test_delegate_entry_naming_retired_action_fires(repo: Path) -> None:
    """#935: DELEGATE targets were never checked; twice a retired action was
    left behind (9fd70022, 88f0fe43)."""
    _set_remediation_entry(repo, "  rule.stale: {action: fix.code, status: DELEGATE}\n")
    findings = find_dangling_references(repo)
    assert {(f.context["field"], f.context["reference"]) for f in findings} == {
        ("mappings.rule.stale.action", "fix.code")
    }
    assert (
        findings[0].file_path == ".intent/enforcement/remediation/auto_remediation.yaml"
    )


def test_active_entry_naming_unregistered_action_fires(repo: Path) -> None:
    _set_remediation_entry(repo, "  rule.gone: {action: fix.gone, status: ACTIVE}\n")
    assert _refs(repo) == {("mappings.rule.gone.action", "fix.gone")}


def test_atomic_only_action_does_not_satisfy_a_remediation_target(repo: Path) -> None:
    """sync.real is @atomic_action but not @register_action: dispatch cannot
    route to it, so it does not resolve a remediation entry."""
    _set_remediation_entry(repo, "  rule.sync: {action: sync.real, status: DELEGATE}\n")
    assert _refs(repo) == {("mappings.rule.sync.action", "sync.real")}


def test_flow_entry_naming_missing_or_inactive_flow_fires(repo: Path) -> None:
    _write(
        repo,
        ".intent/flows/flow.old.yaml",
        "kind: flow\nmetadata: {status: deprecated}\nflow:\n  flow_id: flow.old\n"
        "  steps: []\n",
    )
    _set_remediation_entry(
        repo,
        "  rule.f1: {flow: flow.build_tests, status: ACTIVE}\n"
        "  rule.f2: {flow: flow.old, status: DELEGATE}\n",
    )
    assert _refs(repo) == {
        ("mappings.rule.f1.flow", "flow.build_tests"),
        ("mappings.rule.f2.flow", "flow.old"),
    }


def test_pending_entry_is_exempt(repo: Path) -> None:
    _set_remediation_entry(
        repo, "  rule.later: {action: fix.someday, status: PENDING}\n"
    )
    assert _refs(repo) == set()


@pytest.fixture
def law_beside(repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """ADR-132 D2: the clone is code only; the law is kept beside it."""
    import shutil

    from shared.config import Settings

    law = repo.with_name(repo.name + "-law")
    law.mkdir()
    shutil.move(str(repo / ".intent"), str(law / ".intent"))
    shutil.move(str(repo / ".specs"), str(law / ".specs"))
    monkeypatch.setattr(
        "shared.config.settings",
        Settings(REPO_PATH=repo, MIND=law / ".intent", SPECS=law / ".specs"),
    )
    return law


def test_law_beside_the_clone_resolves_intent_references(
    repo: Path, law_beside: Path
) -> None:
    """2026-10-12 cutover: every manifest path was looked up inside the
    code-only clone and reported as dangling (378 false findings)."""
    assert _refs(repo) == set()


def test_law_beside_the_clone_names_the_declaring_file_as_the_repository_does(
    repo: Path, law_beside: Path
) -> None:
    """Findings keep their ``.intent/...`` subject, not /opt/core/law/..."""
    _write(
        law_beside,
        ".intent/governance/namespace_manifest.yaml",
        "classifications:\n  - {path: .intent/packs/gone.yaml}\n",
    )
    (finding,) = find_dangling_references(repo)
    assert finding.file_path == ".intent/governance/namespace_manifest.yaml"
    assert finding.context["reference"] == ".intent/packs/gone.yaml"
