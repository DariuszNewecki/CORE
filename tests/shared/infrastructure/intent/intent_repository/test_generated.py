from __future__ import annotations

from pathlib import Path

from shared.infrastructure.intent.intent_repository import PolicyRef


# ID: 51475771-a206-466d-8e9a-666c13c6f664
def test_PolicyRef():
    path = Path("/tmp/policies/policy-123.yaml")
    ref = PolicyRef(policy_id="policy-123", path=path)

    assert ref.policy_id == "policy-123"
    assert ref.path == path


from typing import Any

from shared.infrastructure.intent.intent_repository import RuleRef


# ID: dbdfce1c-10e7-4970-8d2c-ee1974178a73
def test_RuleRef():
    source_path = Path("/tmp/rules/rule-001.yaml")
    content: dict[str, Any] = {"id": "rule-001", "severity": "high", "enabled": True}

    rule_ref = RuleRef(
        rule_id="rule-001",
        policy_id="policy-001",
        source_path=source_path,
        content=content,
        rule_content_hash="abc123def456",
    )

    assert rule_ref.rule_id == "rule-001"
    assert rule_ref.policy_id == "policy-001"
    assert rule_ref.source_path == source_path
    assert rule_ref.source_path == Path("/tmp/rules/rule-001.yaml")
    assert rule_ref.content == {"id": "rule-001", "severity": "high", "enabled": True}
    assert rule_ref.content["severity"] == "high"
    assert rule_ref.rule_content_hash == "abc123def456"


from shared.infrastructure.intent.intent_repository import ArtifactTypeRef


# ID: ef0a3743-a273-4fb2-8752-163b1d8fc8b4
def test_ArtifactTypeRef():
    ref = ArtifactTypeRef(
        id="artifact_type.feature",
        path=Path(".intent/artifact_types/feature.json"),
        content={"id": "artifact_type.feature", "name": "Feature"},
    )

    assert ref.id == "artifact_type.feature"
    assert ref.path == Path(".intent/artifact_types/feature.json")
    assert ref.content["name"] == "Feature"


import hashlib
import json

from shared.infrastructure.intent.intent_repository import compute_rule_content_hash


# ID: cd49af82-9d41-48db-923e-e335fc527530
def test_compute_rule_content_hash():
    content = {"b": 2, "a": 1, "nested": {"y": True, "x": None}}
    expected_canonical = json.dumps(
        content,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    expected = hashlib.sha256(expected_canonical.encode("utf-8")).hexdigest()

    result = compute_rule_content_hash(content)

    assert result == expected
    assert isinstance(result, str)
    assert len(result) == 64
    # Deterministic regardless of key insertion order
    reordered = {"nested": {"x": None, "y": True}, "a": 1, "b": 2}
    assert compute_rule_content_hash(reordered) == result


from unittest.mock import patch

from shared.infrastructure.intent.intent_repository import IntentRepository


# ID: b37cc731-f69c-40bc-93c9-9964bb8a1fed
def test_IntentRepository(tmp_path: Path) -> None:
    intent_root = tmp_path / ".intent"
    intent_root.mkdir()

    with (
        patch("shared.infrastructure.intent.intent_repository.validate_intent_tree"),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing"
        ),
        patch(
            "shared.infrastructure.intent.intent_repository.settings"
        ) as mock_settings,
    ):
        mock_settings.MIND = intent_root
        repo = IntentRepository(root=intent_root, strict=True, allow_writable_root=True)

    assert repo._root == intent_root.resolve()
    assert repo._strict is True
    assert repo._allow_writable_root is True
    assert repo._policy_index is None
    assert repo._rule_index is None
    assert repo._hierarchy is None
    assert repo._artifact_type_index is None
    assert repo._root == intent_root.resolve()


from unittest.mock import MagicMock


# ID: 3d40ceed-9c49-4f40-9f53-7f8309ff88c3
def test_IntentRepository_initialize():
    mock_root = MagicMock()
    mock_root.resolve.return_value = mock_root

    with (
        patch("shared.infrastructure.intent.intent_repository.validate_intent_tree"),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing"
        ),
    ):
        repo = IntentRepository(root=mock_root, strict=False, allow_writable_root=True)

    repo._ensure_index = MagicMock()

    repo.initialize()

    repo._ensure_index.assert_called_once_with()


# ID: 31fdbec0-18a5-4437-ad6c-1f22273ede4f
def test_IntentRepository_reload(monkeypatch):
    repo = IntentRepository.__new__(IntentRepository)
    repo._INDEX_LOCK = MagicMock()
    repo._INDEX_LOCK.__enter__ = MagicMock(return_value=None)
    repo._INDEX_LOCK.__exit__ = MagicMock(return_value=None)
    repo._policy_index = {"p1": object()}
    repo._rule_index = {"r1": object()}
    repo._hierarchy = {"a": ["b"]}
    repo._artifact_type_index = {"t1": object()}

    ensure_index = MagicMock()
    repo._ensure_index = ensure_index

    repo.reload()

    assert repo._policy_index is None
    assert repo._rule_index is None
    assert repo._hierarchy is None
    assert repo._artifact_type_index is None
    repo._INDEX_LOCK.__enter__.assert_called_once_with()
    repo._INDEX_LOCK.__exit__.assert_called_once()
    ensure_index.assert_called_once_with()


# ID: 7574c9dc-6488-4e60-b389-2c1a28ef1f61
def test_IntentRepository_load_document(tmp_path):
    # Create a real JSON file to exercise the happy path for the .json branch
    artifact_path = tmp_path / "artifact.json"
    artifact_path.write_text('{"title": "hello", "value": 42}', encoding="utf-8")

    repo = MagicMock(spec=IntentRepository)
    repo.load_document = IntentRepository.load_document.__get__(repo, IntentRepository)

    result = repo.load_document(artifact_path)

    assert result == {"title": "hello", "value": 42}
    assert isinstance(result, dict)


# ID: ef8b3cee-b722-4756-9fb0-9c7eb218a43c
def test_IntentRepository_iter_documents(tmp_path: Path) -> None:
    root = tmp_path
    nested = root / "enforcement" / "mappings"
    nested.mkdir(parents=True)
    file_a = nested / "a.yaml"
    file_a.write_text("key: value\n", encoding="utf-8")

    repo = IntentRepository.__new__(IntentRepository)
    repo._root = root

    repo.resolve_rel = MagicMock(return_value=nested)
    repo._iter_policy_files = MagicMock(return_value=iter([file_a]))
    repo.load_document = MagicMock(side_effect=lambda p: {"path": p.name})

    results = list(repo.iter_documents(under="enforcement/mappings"))

    assert results == [(file_a, {"path": "a.yaml"})]
    repo.resolve_rel.assert_called_once_with("enforcement/mappings")
    repo.load_document.assert_called_once_with(file_a)


# ID: e413b910-8176-4843-9494-ada5c7f98c9b
def test_IntentRepository_iter_flow_documents(tmp_path: Path) -> None:
    instance = object.__new__(IntentRepository)

    flows_dir = tmp_path / "flows"
    flows_dir.mkdir()

    flow_a = flows_dir / "a.yaml"
    flow_b = flows_dir / "b.yaml"
    flow_a.write_text("id: a\n", encoding="utf-8")
    flow_b.write_text("id: b\n", encoding="utf-8")

    docs = {flow_a: {"id": "a"}, flow_b: {"id": "b"}}

    instance.resolve_rel = MagicMock(return_value=flows_dir)
    instance._iter_policy_files = MagicMock(return_value=[flow_b, flow_a])
    instance.load_document = MagicMock(side_effect=lambda p: docs[p])

    results = list(IntentRepository.iter_flow_documents(instance))

    assert results == [(flow_a, {"id": "a"}), (flow_b, {"id": "b"})]
    instance.resolve_rel.assert_called_once_with("flows")
    instance._iter_policy_files.assert_called_once_with(flows_dir)
    assert instance.load_document.call_count == 2


# ID: f021e3dc-415a-4a56-a309-701897fad12f
def test_IntentRepository_load_text(tmp_path):
    from shared.infrastructure.intent.intent_repository import IntentRepository

    intent_root = tmp_path / ".intent"
    intent_root.mkdir()
    sample = intent_root / "readme.md"
    sample.write_text("# Hello Intent\n", encoding="utf-8")

    repo = IntentRepository(
        root=intent_root,
        strict=False,
        allow_writable_root=True,
    )

    resolved = intent_root / "readme.md"
    repo.resolve_rel = MagicMock(return_value=resolved)

    result = repo.load_text("readme.md")

    assert result == "# Hello Intent\n"
    repo.resolve_rel.assert_called_once_with("readme.md")


# ID: aef2025f-3f63-47e3-a2bd-a6ea5f0673bd
def test_IntentRepository_load_policy():
    repo = IntentRepository.__new__(IntentRepository)
    repo._root = Path("/tmp/intent-root")

    fake_path = MagicMock(spec=Path)
    fake_path.exists.return_value = True
    repo._candidate_paths_for_id = MagicMock(return_value=[fake_path])
    repo.load_document = MagicMock(return_value={"id": "policy-1", "rules": []})

    result = repo.load_policy("policy-1")

    repo._candidate_paths_for_id.assert_called_once_with("policy-1")
    repo.load_document.assert_called_once_with(fake_path)
    assert result == {"id": "policy-1", "rules": []}


# ID: 458445d3-0df9-4332-af5c-95ed4ac06240
def test_IntentRepository_has_policy(tmp_path):
    from shared.infrastructure.intent.intent_repository import IntentRepository

    repo = IntentRepository.__new__(IntentRepository)

    existing = MagicMock(spec=Path)
    existing.exists.return_value = True
    missing = MagicMock(spec=Path)
    missing.exists.return_value = False

    repo._candidate_paths_for_id = MagicMock(return_value=[missing, existing])

    result = IntentRepository.has_policy(repo, "  /my/policy  ")

    assert result is True
    repo._candidate_paths_for_id.assert_called_once_with("my/policy")
    existing.exists.assert_called_once()


# ID: 3b5f725a-d004-4016-8a7a-82a188e34c71
def test_IntentRepository_load_workflow():
    from shared.infrastructure.intent.intent_repository import IntentRepository

    repository = IntentRepository.__new__(IntentRepository)

    candidate_path = MagicMock()
    candidate_path.exists.return_value = True

    expected_document = {"id": "my-workflow", "steps": []}

    with (
        patch.object(
            IntentRepository,
            "_candidate_paths_for_id",
            return_value=[candidate_path],
        ) as mock_candidates,
        patch.object(
            IntentRepository,
            "load_document",
            return_value=expected_document,
        ) as mock_load_document,
    ):
        result = IntentRepository.load_workflow(repository, "  /my-workflow  ")

    assert result == expected_document
    mock_candidates.assert_called_once_with("workflows/definitions/my-workflow")
    candidate_path.exists.assert_called_once_with()
    mock_load_document.assert_called_once_with(candidate_path)


# ID: 553e279a-17f6-424e-b4db-89348f3eeff7
def test_IntentRepository_list_workers(tmp_path):
    from shared.infrastructure.intent.intent_repository import IntentRepository

    workers_dir = tmp_path / "workers"
    workers_dir.mkdir(parents=True)
    (workers_dir / "alpha.yaml").write_text("id: alpha\n", encoding="utf-8")
    (workers_dir / "beta.yaml").write_text("id: beta\n", encoding="utf-8")

    with (
        patch("shared.infrastructure.intent.intent_repository.validate_intent_tree"),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing"
        ),
        patch.object(IntentRepository, "_check_root_safety", MagicMock()),
    ):
        repo = IntentRepository(root=tmp_path, strict=False)

    repo.resolve_rel = MagicMock(return_value=workers_dir)
    result = repo.list_workers()

    assert result == ["workers/alpha", "workers/beta"]


# ID: eb3e5b6e-a6c9-4945-925c-3255fc74cb10
def test_IntentRepository_load_worker():
    repo = IntentRepository.__new__(IntentRepository)

    candidate = MagicMock(spec=Path)
    candidate.exists.return_value = True

    repo._candidate_paths_for_id = MagicMock(return_value=[candidate])
    repo.load_document = MagicMock(return_value={"id": "workers/my_worker"})

    result = IntentRepository.load_worker(repo, "  /workers/my_worker  ")

    repo._candidate_paths_for_id.assert_called_once_with("workers/my_worker")
    assert candidate.exists.called
    repo.load_document.assert_called_once_with(candidate)
    assert result == {"id": "workers/my_worker"}


# ID: 80e3a149-e596-477d-8c9d-fbb79d9e61e5
def test_IntentRepository_list_phases(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    phases_dir = repo_root / "phases"
    phases_dir.mkdir(parents=True)
    (phases_dir / "phase_b.md").write_text("# Phase B\n")
    (phases_dir / "phase_a.md").write_text("# Phase A\n")
    (phases_dir / "sub").mkdir()
    (phases_dir / "sub" / "phase_c.md").write_text("# Phase C\n")

    with (
        patch("shared.infrastructure.intent.intent_repository.validate_intent_tree"),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing"
        ),
    ):
        repo = IntentRepository(root=repo_root, strict=False)

    repo._root = repo_root
    repo._iter_policy_files = lambda base: base.rglob("*.md")

    result = repo.list_phases()

    assert result == ["phases/phase_a", "phases/phase_b", "phases/sub/phase_c"]


# ID: 05dfd226-f927-41fd-8f3b-adf1c712882a
def test_IntentRepository_load_phase(monkeypatch):
    repo = object.__new__(IntentRepository)

    expected_path = MagicMock(spec=Path)
    expected_path.exists.return_value = True
    expected_doc = {"phase_id": "P1", "name": "Phase One"}

    repo._candidate_paths_for_id = MagicMock(return_value=[expected_path])
    repo.load_document = MagicMock(return_value=expected_doc)

    result = IntentRepository.load_phase(repo, "P1")

    repo._candidate_paths_for_id.assert_called_once_with("phases/P1")
    repo.load_document.assert_called_once_with(expected_path)
    assert result == expected_doc


# ID: 7dcc7bf8-310f-430d-8ea1-1d7648854428
def test_IntentRepository_get_precedence_map():
    fake_path = MagicMock()
    fake_path.exists.return_value = True
    fake_path.__str__.return_value = "/tmp/constitution/precedence_rules.yaml"

    repo = MagicMock(spec=IntentRepository)
    repo._strict = True
    repo.resolve_rel.return_value = fake_path
    repo.load_document.return_value = {
        "policy_hierarchy": [
            {"policy": "constitution.json", "level": 1},
            {"policies": ["security.yaml", "privacy.yml"], "level": 2},
            {"policy": "governance", "level": "3"},
        ]
    }

    mapping = IntentRepository.get_precedence_map(repo)

    assert mapping == {
        "constitution": 1,
        "security": 2,
        "privacy": 2,
        "governance": 3,
    }


# ID: 1489ef05-6d9e-447c-a738-99634b2c62f8
def test_IntentRepository_list_policy_rules():
    repo = object.__new__(IntentRepository)

    pref = MagicMock()
    pref.policy_id = "policies/example_policy.yaml"
    pref.path = Path("/tmp/policies/example_policy.yaml")

    repo.list_policies = MagicMock(return_value=[pref])
    repo.load_document = MagicMock(
        return_value={
            "rules": [
                {"id": "R1", "description": "rule one"},
                {"id": "R2", "description": "rule two"},
            ],
            "safety_rules": {"S1": {"description": "safety one"}},
            "agent_rules": [
                "not a dict",
                {"id": "A1", "description": "agent one"},
            ],
            "principles": {"P1": {"description": "principle one"}},
        }
    )

    result = repo.list_policy_rules()

    repo.list_policies.assert_called_once_with()
    repo.load_document.assert_called_once_with(
        Path("/tmp/policies/example_policy.yaml")
    )

    assert len(result) == 5
    assert result[0] == {
        "policy_name": "example_policy.yaml",
        "policy_id": "policies/example_policy.yaml",
        "section": "rules",
        "rule": {"id": "R1", "description": "rule one"},
    }
    assert result[2] == {
        "policy_name": "example_policy.yaml",
        "policy_id": "policies/example_policy.yaml",
        "section": "safety_rules",
        "rule": {"description": "safety one", "id": "S1"},
    }
    assert result[3] == {
        "policy_name": "example_policy.yaml",
        "policy_id": "policies/example_policy.yaml",
        "section": "agent_rules",
        "rule": {"id": "A1", "description": "agent one"},
    }
    assert result[4] == {
        "policy_name": "example_policy.yaml",
        "policy_id": "policies/example_policy.yaml",
        "section": "principles",
        "rule": {"description": "principle one", "id": "P1"},
    }


# ID: 70f0e792-5a2a-457a-b2c4-1b784849c868
def test_IntentRepository_find_rules(monkeypatch):
    from shared.infrastructure.intent.intent_repository import IntentRepository

    # Construct an instance without running I/O-heavy validation in __init__.
    repo = MagicMock(spec=IntentRepository)

    # Stub the collaborator methods called by find_rules.
    repo.list_policy_rules = MagicMock(
        return_value=[
            {
                "policy_id": "policies/security",
                "policy_name": "security",
                "section": "access",
                "rule": {
                    "id": "SEC-001",
                    "rule_id": "SEC-001",
                    "phase": "PLAN",
                    "authority": "OWNER",
                },
            },
            {
                "policy_id": "policies/security",
                "policy_name": "security",
                "section": "access",
                "rule": {
                    "id": "SEC-002",
                    "rule_id": "SEC-002",
                    "phase": "review",
                    "authority": "reviewer",
                },
            },
            {
                "policy_id": "policies/other",
                "policy_name": "other",
                "section": "misc",
                "rule": {
                    "id": "OTH-001",
                    "rule_id": "OTH-001",
                    "phase": "plan",
                    "authority": "owner",
                },
            },
        ]
    )
    repo._extract_rule_phase = MagicMock(side_effect=lambda r: r.get("phase"))
    repo._extract_rule_authority = MagicMock(side_effect=lambda r: r.get("authority"))

    # Bind find_rules to the mocked instance so its internal `self.list_policy_rules()`
    # call resolves to the stub.
    result = IntentRepository.find_rules(
        repo,
        phase="plan",
        authority="owner",
        policy_ids=["security"],
        sections=["access"],
    )

    assert len(result) == 1
    assert result[0]["id"] == "SEC-001"
    assert result[0]["phase"] == "PLAN"
    assert result[0]["authority"] == "OWNER"
    assert result[0]["policy_id"] == "policies/security"
    assert result[0]["section"] == "access"
    repo.list_policy_rules.assert_called_once_with()


# ID: 614158ac-79e6-4b29-ba92-3bb0b3ac49dc
def test_IntentRepository_get_rule():
    fake_root = Path("/tmp/fake_intent_root")
    fake_rule = MagicMock()

    with (
        patch("shared.infrastructure.intent.intent_repository.validate_intent_tree"),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing"
        ),
        patch.object(IntentRepository, "_check_root_safety"),
        patch.object(IntentRepository, "_ensure_index") as mock_ensure_index,
    ):
        repo = IntentRepository(root=fake_root)
        repo._rule_index = {"r1": fake_rule}

        result = repo.get_rule("r1")

        mock_ensure_index.assert_called_once()
        assert result is fake_rule


# ID: 302f43a6-a275-4fe3-bb54-e0305a2b8816
def test_IntentRepository_known_rule_ids(tmp_path):
    repo = IntentRepository.__new__(IntentRepository)
    repo._rule_index = {
        "rule-1": MagicMock(),
        "rule-2": MagicMock(),
        "rule-3": MagicMock(),
    }
    repo._ensure_index = MagicMock()

    result = IntentRepository.known_rule_ids(repo)

    repo._ensure_index.assert_called_once()
    assert result == {"rule-1", "rule-2", "rule-3"}
    assert isinstance(result, set)


# ID: 1f5008d0-5c42-4ca0-a5b1-da02baac6154
def test_IntentRepository_rule_namespaces():
    with (
        patch(
            "shared.infrastructure.intent.intent_repository.IntentRepository._check_root_safety"
        ),
        patch("shared.infrastructure.intent.intent_repository.validate_intent_tree"),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing"
        ),
    ):
        repo = IntentRepository()

    repo._rule_index = {
        "purity.docstrings.required": object(),
        "purity.imports.sorted": object(),
        "architecture.dependency.direction": object(),
    }

    repo._ensure_index = lambda: None

    assert repo.rule_namespaces() == {"purity", "architecture"}


# ID: a142a962-2013-4f6c-84c3-eaab962e158f
def test_IntentRepository_list_policies():
    policy_b = MagicMock()
    policy_b.policy_id = "POLICY-B"
    policy_a = MagicMock()
    policy_a.policy_id = "POLICY-A"

    with (
        patch(
            "shared.infrastructure.intent.intent_repository.IntentRepository._check_root_safety"
        ),
        patch("shared.infrastructure.intent.intent_repository.validate_intent_tree"),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing"
        ),
        patch(
            "shared.infrastructure.intent.intent_repository.IntentRepository._ensure_index"
        ) as mock_ensure,
    ):
        repo = IntentRepository(strict=False)

        def _set_index() -> None:
            repo._policy_index = {
                policy_b.policy_id: policy_b,
                policy_a.policy_id: policy_a,
            }

        mock_ensure.side_effect = _set_index

        result = repo.list_policies()

    mock_ensure.assert_called_once_with()
    assert result == [policy_a, policy_b]


# ID: a98859eb-b665-4690-8946-223b3c0e162d
def test_IntentRepository_list_artifact_types(monkeypatch):
    root = Path("/tmp/fake_intent_root")
    monkeypatch.setenv("MIND", str(root))

    fake_ref_b = MagicMock()
    fake_ref_b.id = "b-type"
    fake_ref_a = MagicMock()
    fake_ref_a.id = "a-type"

    repo = IntentRepository.__new__(IntentRepository)
    repo._root = root
    repo._strict = True
    repo._allow_writable_root = True
    repo._policy_index = None
    repo._rule_index = None
    repo._hierarchy = None
    repo._artifact_type_index = {"b-type": fake_ref_b, "a-type": fake_ref_a}
    repo._ensure_index = MagicMock()

    result = IntentRepository.list_artifact_types(repo)

    repo._ensure_index.assert_called_once()
    assert result == [fake_ref_a, fake_ref_b]


# ID: 927cb751-55f3-46ce-bc19-2fd47f186258
def test_IntentRepository_get_artifact_type():
    with (
        patch("shared.infrastructure.intent.intent_repository.validate_intent_tree"),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing"
        ),
        patch.object(IntentRepository, "_check_root_safety", return_value=None),
    ):
        repo = IntentRepository(strict=False)

    repo._ensure_index()

    artifact_types = repo.list_artifact_types()
    assert len(artifact_types) > 0

    expected_ref = artifact_types[0]
    artifact_type_id = expected_ref.id

    result = repo.get_artifact_type(artifact_type_id)

    assert result is expected_ref


# ID: c4db3d27-2160-4389-96d5-441f9d97ad89
def test_IntentRepository_load_pack():
    from shared.infrastructure.intent.intent_repository import IntentRepository

    root = Path("/tmp/test_intent_root").resolve()
    expected = MagicMock(name="LoadedPack")

    with (
        patch.object(IntentRepository, "_check_root_safety", return_value=None),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_intent_tree",
            return_value=None,
        ),
        patch(
            "shared.infrastructure.intent.intent_repository.validate_register_casing",
            return_value=None,
        ),
        patch(
            "shared.infrastructure.intent.pack_loader.load_pack_from_sources",
            return_value=expected,
        ) as mock_load,
    ):
        repo = IntentRepository(root=root)
        result = repo.load_pack("core-governance")

    assert result is expected
    mock_load.assert_called_once_with("core-governance", root.parent)


from shared.infrastructure.intent.intent_repository import get_intent_repository


# ID: 204212e6-5c2f-4389-8809-dcffd9cf07cd
def test_get_intent_repository():
    import shared.infrastructure.intent.intent_repository as intent_repository_module

    original_repo = intent_repository_module._INTENT_REPO
    intent_repository_module._INTENT_REPO = None
    try:
        mock_repo = MagicMock()
        with patch(
            "shared.infrastructure.intent.intent_repository.IntentRepository",
            return_value=mock_repo,
        ) as mock_cls:
            repo = get_intent_repository()
            assert repo is mock_repo
            mock_cls.assert_called_once_with(strict=True)
    finally:
        intent_repository_module._INTENT_REPO = original_repo
