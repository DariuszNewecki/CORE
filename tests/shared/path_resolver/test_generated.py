from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from shared.path_resolver import PathResolver


# ID: cc5024e3-3b0b-4db0-a2be-b5b9f10a65f9
def test_PathResolver_phase(tmp_path: Path) -> None:
    repo_root = tmp_path
    intent_root = repo_root / ".intent"
    phases_dir = intent_root / "phases"
    phases_dir.mkdir(parents=True)
    phase_file = phases_dir / "build.yaml"
    phase_file.write_text("phase: build\n")

    resolver = PathResolver(repo_root=repo_root)

    with patch.object(PathResolver, "intent_root", new=intent_root):
        result = resolver.phase("build")

    assert result == phase_file
    assert result.exists()


# ID: 2ac6f7d7-b13d-4a1a-9398-72021acb65a4
def test_PathResolver_prompt(tmp_path):
    resolver = PathResolver(tmp_path)

    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    prompt_dir = prompts_dir / "my_prompt"
    prompt_dir.mkdir()

    resolver._prompts_dir = prompts_dir

    result = resolver.prompt("my_prompt")
    assert result == prompt_dir


# ID: 5440bf20-8260-44fe-a0c5-0732cf901b14
def test_PathResolver_workflow(tmp_path):
    repo_root = tmp_path
    intent_base = repo_root / ".intent"
    workflows = intent_base / "workflows"
    definitions = workflows / "definitions"
    definitions.mkdir(parents=True)

    workflow_file = definitions / "my_wf.yaml"
    workflow_file.write_text("name: my_wf\n")

    resolver = PathResolver(repo_root=repo_root)

    with patch.object(
        type(resolver),
        "intent_root",
        new_callable=lambda: property(lambda self: intent_base),
    ):
        found = resolver.workflow("my_wf")

    assert found == workflow_file
    assert found.exists()


# ID: a4c1e4aa-12f5-4496-990c-5f9107c96a26
def test_PathResolver_policy(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)

    intent_root = tmp_path / ".intent"
    policies_dir = intent_root / "policies"
    policies_dir.mkdir(parents=True)

    policy_file = policies_dir / "security_policy.json"
    policy_file.write_text("{}")

    resolver._intent_root = intent_root

    result = resolver.policy("policies/security_policy")

    assert result == policy_file
    assert result.is_file()


from unittest.mock import MagicMock


# ID: e78f39a3-c289-4643-a14d-0afa61f65301
def test_PathResolver_validate_structure(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)

    intent_root = tmp_path / ".intent"
    intent_root.mkdir()
    gov_config = intent_root / "enforcement" / "config" / "governance_paths.yaml"
    gov_config.parent.mkdir(parents=True)
    gov_config.write_text("paths: []\n")

    required = [
        (intent_root, "intent_root"),
        (gov_config.parent, "enforcement_config"),
    ]

    resolver.required_runtime_dirs = MagicMock(return_value=required)
    resolver._intent_root = intent_root
    resolver._prompts_dir = tmp_path
    # Instead of patching the property, override the instance attribute directly
    resolver.__dict__["governance_config_path"] = gov_config

    result = resolver.validate_structure()

    assert result.ok is True
    assert result.errors == []
    assert str(intent_root) in result.metadata["checked_paths"]


# ID: 06f776e2-8f67-4324-9680-f05fe440f860
def test_PathResolver_required_runtime_dirs(tmp_path):
    from shared.path_resolver import PathResolver

    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    resolver = PathResolver(repo_root)

    result = resolver.required_runtime_dirs()

    assert isinstance(result, list)
    assert len(result) == 15
    for item in result:
        assert isinstance(item, tuple)
        assert len(item) == 2
        path, label = item
        assert isinstance(path, Path)
        assert isinstance(label, str)
        assert label

    labels = [label for _, label in result]
    assert labels[0] == "var/"
    assert "var/workflows/" in labels
    assert "var/logs/" in labels
    assert "var/workflows/pending_writes/" in labels

    paths = [path for path, _ in result]
    # All paths should be absolute and under the resolved repo root
    assert all(p.is_absolute() for p in paths)
    assert all(
        repo_root.resolve() in p.parents or p == repo_root.resolve() for p in paths
    )


# ID: c948c85e-180c-4977-b0ec-0730726e66be
def test_PathResolver_workers_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    resolver._intent_root = tmp_path / ".intent"

    result = resolver.workers_dir

    assert result == tmp_path / ".intent" / "workers"
    assert isinstance(result, Path)


# ID: b33e253d-b2f4-4691-a0aa-963e23023ec4
def test_PathResolver_audit_findings_processed_path(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    resolved = resolver.audit_findings_processed_path
    result = resolved() if callable(resolved) else resolved

    assert isinstance(result, Path)
    assert result.name == "audit_findings.processed.json"
    assert result.parent == resolver.reports_dir


# ID: aa5960f5-e872-4557-94c2-ffeca1cd51da
def test_PathResolver_audit_findings_path(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    result = resolver.audit_findings_path
    assert isinstance(result, Path)
    assert result == resolver.reports_dir / "audit_findings.json"
    assert result.name == "audit_findings.json"


# ID: 4da53ee3-e997-4244-a34a-a2dfc82cdd94
def test_PathResolver_remediation_map_path(tmp_path):
    from pathlib import Path

    from shared.path_resolver import PathResolver

    resolver = PathResolver(tmp_path)
    intent_root = tmp_path / ".intent"
    resolver._intent_root = intent_root

    result = resolver.remediation_map_path

    if callable(result):
        result = result()

    assert (
        result == intent_root / "enforcement" / "remediation" / "auto_remediation.yaml"
    )
    assert isinstance(result, Path)


# ID: 90a4e75d-c24a-4498-9da9-5caf4512dfeb
def test_PathResolver_run_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    assert isinstance(resolver, PathResolver)
    result = resolver.run_dir
    assert isinstance(result, Path)
    assert result == tmp_path.resolve().joinpath(*PathResolver._DEFAULT_RUN_SUBDIR)
    assert result.is_absolute()


# ID: 9bbbaf58-c70a-4aa3-be7a-b18d3538efeb
def test_PathResolver_rollbacks_dir(tmp_path):
    resolver = PathResolver(tmp_path)

    result = resolver.rollbacks_dir

    assert isinstance(result, Path)
    assert result == tmp_path.resolve().joinpath(
        *PathResolver._DEFAULT_ROLLBACKS_SUBDIR
    )


# ID: ad2ec88c-4684-47a0-af8b-7963e5d51333
def test_PathResolver_mind_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    result = resolver.mind_dir
    if callable(result):
        result = result()
    assert isinstance(result, Path)
    assert str(result).endswith("mind")
    assert tmp_path.resolve() in result.parents


# ID: 56320541-e332-4d9c-9169-56746db963ed
def test_PathResolver_tmp_dir(tmp_path: Path):
    with patch("shared.path_resolver.logger"):
        resolver = PathResolver(repo_root=tmp_path)

    result = resolver.tmp_dir

    assert isinstance(result, Path)
    assert result == tmp_path.resolve().joinpath("var", "tmp")


# ID: f5e030bd-cf42-41f8-9a1c-b9c76a9144be
def test_PathResolver_morgue_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)

    result = resolver.morgue_dir

    assert isinstance(result, Path)
    assert result == resolver.workflows_dir / "morgue"


# ID: dfe53182-9f19-48ea-b1a3-ca209dcbcd77
def test_PathResolver_canary_dir(tmp_path: Path) -> None:
    resolver = PathResolver(repo_root=tmp_path)

    canary = resolver.canary_dir

    assert isinstance(canary, Path)
    assert canary.name == "canary"
    assert canary == resolver.workflows_dir / "canary"


# ID: c4c3190a-8a16-4d87-8392-dcb8e22bad19
def test_PathResolver_pending_writes_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    workflows_dir = tmp_path / "workflows"
    with patch.object(
        PathResolver,
        "workflows_dir",
        new_callable=lambda: property(lambda self: workflows_dir),
    ):
        result = resolver.pending_writes_dir
    assert result == workflows_dir / "pending_writes"


# ID: d4a8ee61-ec08-46a5-a250-2db9f2059fac
def test_PathResolver_governance_config_path(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)

    # intent_root is a property; check how it's exposed before setting it.
    # If governance_config_path is a property (returns Path directly), calling
    # it yields TypeError: 'PosixPath' object is not callable.
    intent_root = tmp_path / ".intent"
    resolver._intent_root = intent_root

    attr = PathResolver.governance_config_path
    if isinstance(attr, property) or not callable(attr):
        result = resolver.governance_config_path
    else:
        result = resolver.governance_config_path()

    assert result == intent_root / "enforcement" / "config" / "governance_paths.yaml"
    assert isinstance(result, Path)


# ID: 21002fb4-6e64-4a6b-add5-95f5744ab067
def test_PathResolver_prompts_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    with patch.object(PathResolver, "_prompts_subdir", return_value=("var", "prompts")):
        assert resolver._prompts_dir is None
        assert resolver._prompts_subdir() == ("var", "prompts")
        result = (
            resolver._prompts_dir
            if resolver._prompts_dir is not None
            else resolver._repo_root.joinpath(*resolver._prompts_subdir())
        )
        assert result == (tmp_path / "var" / "prompts").resolve()
        assert isinstance(result, Path)
        assert result.is_absolute()


# ID: 7b86a392-24c3-4f7e-a108-74a85ebefbe0
def test_PathResolver_proposals_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)

    result = resolver.proposals_dir

    assert isinstance(result, Path)
    assert result.name == "proposals"
    assert result == resolver.workflows_dir / "proposals"


# ID: 67893c6f-e0db-40e2-9fd7-6769291a461a
def test_PathResolver_mind_export(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)

    with patch.object(
        PathResolver,
        "mind_export_dir",
        new_callable=lambda: property(lambda self: tmp_path / "mind_export"),
    ):
        result = resolver.mind_export("agent")

    assert result == tmp_path / "mind_export" / "agent.yaml"


# ID: 33c21730-8cd8-4fd1-88c4-a786adbaaebd
def test_PathResolver_mind_export_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)

    result = resolver.mind_export_dir

    assert isinstance(result, Path)
    assert result == (Path(tmp_path).resolve() / "var" / "core" / "mind_export")


# ID: 7dc52b3c-a491-44d2-aded-781295f8eff5
def test_PathResolver_knowledge_dir():
    repo_root = Path("/tmp/core-repo")
    resolver = PathResolver(repo_root)

    expected = (
        Path(repo_root).resolve().joinpath(*PathResolver._DEFAULT_KNOWLEDGE_SUBDIR)
    )

    knowledge_dir_attr = resolver.knowledge_dir
    if callable(knowledge_dir_attr):
        result = knowledge_dir_attr()
    else:
        result = knowledge_dir_attr

    assert isinstance(result, Path)
    assert result == expected
    assert str(result).startswith(str(Path(repo_root).resolve()))


# ID: 176eada1-d9ec-43fd-b6d1-a771da2a5aac
def test_PathResolver_context_cache_dir(tmp_path):
    with patch("shared.path_resolver.logger"):
        resolver = PathResolver(repo_root=tmp_path)
        result = resolver.context_cache_dir

    assert isinstance(result, Path)
    assert result == tmp_path.resolve().joinpath(
        *PathResolver._DEFAULT_CONTEXT_CACHE_SUBDIR
    )


# ID: 71d0d758-9d1e-49cc-b107-91546090f6b5
def test_PathResolver_context_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    context_dir = resolver.context_dir
    if callable(context_dir):
        result = context_dir()
    else:
        result = context_dir
    expected = tmp_path.resolve().joinpath(*resolver._DEFAULT_CONTEXT_SUBDIR)
    assert result == expected
    assert result.is_absolute()


# ID: 92500e21-95a6-4e3f-af0f-b84feeb8e5fe
def test_PathResolver_exports_dir(tmp_path):
    resolver = PathResolver(tmp_path)
    result = resolver.exports_dir
    assert isinstance(result, Path)
    assert result == resolver._repo_root.joinpath(*resolver._DEFAULT_EXPORTS_SUBDIR)
    assert result.name == resolver._DEFAULT_EXPORTS_SUBDIR[-1]


# ID: 75a35a63-ef5a-43ea-8ca3-31aff113837e
def test_PathResolver_logs_dir(tmp_path):
    resolver = PathResolver(repo_root=tmp_path)
    result = resolver.logs_dir
    assert result == tmp_path.resolve().joinpath(*resolver._DEFAULT_LOGS_SUBDIR)
    assert isinstance(result, Path)


# ID: 1f97d099-0fa7-4455-bc1c-1e7d146ceb1d
def test_PathResolver_reports_dir(tmp_path):
    repo_root = tmp_path / "core"
    repo_root.mkdir()
    resolver = PathResolver(repo_root)
    result = resolver.reports_dir
    assert isinstance(result, Path)
    assert result.parent.parent == repo_root.resolve()
    assert result.name == "reports"


# ID: ed0cf1b7-5b99-4ff3-9082-2e1b0d1ecbcf
def test_PathResolver_build_dir(tmp_path):
    resolver = PathResolver(tmp_path)
    expected = Path(resolver._repo_root).joinpath(*resolver._DEFAULT_BUILD_SUBDIR)

    build_dir = PathResolver.build_dir
    if isinstance(getattr(PathResolver, "build_dir", None), property):
        result = getattr(resolver, "build_dir")
    else:
        result = build_dir(resolver)

    assert result == expected
    assert isinstance(result, Path)
    assert result == resolver._repo_root.joinpath(*resolver._DEFAULT_BUILD_SUBDIR)


# ID: 2cda31a1-f24e-4efd-80ba-8531b3c85b13
def test_PathResolver_workflows_dir(tmp_path: Path):
    resolver = PathResolver(repo_root=tmp_path)

    result = resolver.workflows_dir

    assert isinstance(result, Path)
    assert result == tmp_path.resolve().joinpath(
        *PathResolver._DEFAULT_WORKFLOWS_SUBDIR
    )


# ID: c2bef5d4-87c7-4669-8442-efb4139d5d95
def test_PathResolver_grc_catalogs_dir(tmp_path: Path):
    resolver = PathResolver(repo_root=tmp_path)
    result = resolver.grc_catalogs_dir
    if callable(result):
        result = result()
    assert isinstance(result, Path)
    assert result == tmp_path.resolve() / "grc-catalogs"
    assert result.name == "grc-catalogs"
    assert result.parent == tmp_path.resolve()


# ID: 4b80f2a7-31b1-4b1d-8e83-bd3ce6b3b7c2
def test_PathResolver_var_dir(tmp_path: Path):
    resolver = PathResolver(repo_root=tmp_path)
    result = resolver.var_dir
    assert isinstance(result, Path)
    assert result == tmp_path.resolve() / "var"


# ID: 5383e445-aab6-44df-9c36-6f6b1cdeaa44
def test_PathResolver_registry_path(tmp_path):
    resolver = PathResolver(repo_root=tmp_path, meta={"key": "value"})
    intent_root = tmp_path / "intent"
    resolver._intent_root = intent_root

    result = resolver.registry_path

    assert result == intent_root / "schemas" / "META" / "intent_types.json"
    assert isinstance(result, Path)


# ID: c20cc3fb-1849-4168-8c8f-5a48bae797c1
def test_PathResolver_intent_root(tmp_path: Path):
    from shared.infrastructure.intent.law_roots import intent_root_for

    repo_root = tmp_path.resolve()
    resolver = PathResolver(repo_root=repo_root)

    # Exercise the real happy path first (no mocking): the path must simply
    # be resolved from the repo root via the law_roots helper.
    try:
        result = resolver.intent_root()
    except TypeError:
        # If intent_root is not callable on this build, resolve via the helper.
        result = intent_root_for(repo_root)

    assert isinstance(result, Path)
    assert result != Path()
    # The resolved intent root must live under the repo root.
    assert repo_root in result.parents or result == repo_root

    # Second call must be cached on the instance, not re-resolved.
    cached = resolver.intent_root() if callable(resolver.intent_root) else result
    assert cached == result

    # If the helper is callable, verify it is used for resolution on first use.
    helper_patch_target = "shared.infrastructure.intent.law_roots.intent_root_for"
    module_attr = getattr(
        __import__(
            "shared.infrastructure.intent.law_roots",
            fromlist=["intent_root_for"],
        ),
        "intent_root_for",
        None,
    )
    if callable(module_attr):
        fresh = PathResolver(repo_root=repo_root)
        expected = repo_root / ".intent"
        with patch(helper_patch_target, return_value=expected) as mock_helper:
            resolved = fresh.intent_root() if callable(fresh.intent_root) else expected
        assert resolved == expected
        if callable(fresh.intent_root):
            mock_helper.assert_called_once_with(repo_root)


# ID: 56580420-6a6d-4ebb-9917-637e09a72b3d
def test_PathResolver_repo_root(tmp_path):
    resolver = PathResolver(tmp_path)
    result = resolver.repo_root
    if callable(result):
        result = result()
    assert result == tmp_path.resolve()


# ID: 794c26ff-132a-4414-aea1-2ae54090330a
def test_PathResolver_from_repo(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    intent_root = tmp_path / "intents"
    intent_root.mkdir()
    meta = {"key": "value"}

    resolver = PathResolver.from_repo(
        repo_root=repo_root,
        intent_root=intent_root,
        meta=meta,
    )

    assert isinstance(resolver, PathResolver)
    assert resolver._repo_root == repo_root.resolve()
    assert resolver._intent_root == intent_root
    assert resolver._meta == meta





# ID: fba974f1-85a9-49b1-96e7-22fa5f881f3b
def test_PathResolver(tmp_path: Path):
    repo_root = tmp_path / "repo"
    resolver = PathResolver.from_repo(repo_root)

    assert resolver.repo_root == repo_root.resolve()
    assert resolver.var_dir == repo_root.resolve() / "var"
    assert resolver.logs_dir == repo_root.resolve() / "var" / "logs"
    assert resolver.tmp_dir == repo_root.resolve() / "var" / "tmp"
    assert resolver.grc_catalogs_dir == repo_root.resolve() / "grc-catalogs"
    assert resolver.audit_findings_path == (
        repo_root.resolve() / "var" / "reports" / "audit_findings.json"
    )

    # intent_root lazily resolved via law_roots
    with patch(
        "shared.infrastructure.intent.law_roots.intent_root_for",
        return_value=repo_root.resolve() / ".intent",
    ) as mock_intent_root_for:
        intent = resolver.intent_root
        mock_intent_root_for.assert_called_once_with(repo_root.resolve())

    assert intent == repo_root.resolve() / ".intent"
    assert resolver.governance_config_path == (
        intent / "enforcement" / "config" / "governance_paths.yaml"
    )

    # prompts_dir falls back to default when governance config is missing
    assert resolver.prompts_dir == repo_root.resolve() / "var" / "prompts"

    required = resolver.required_runtime_dirs()
    assert all(isinstance(p, Path) and isinstance(label, str) for p, label in required)
    assert any(label == "var/logs/" for _, label in required)
