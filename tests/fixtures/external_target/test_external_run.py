"""`core-admin runtime external-run` (#894 Unit 2, ADR-159 Note 2026-09-15).

Three layers of proof, each honest about what it covers:

1. **In-process, deterministic** -- `execute()` with the bootstrap, readiness
   and develop dependencies substituted. Proves the orchestration: subject
   fingerprint, evidence-root refusals, materialization (floor-wins with
   preserved originals), environment binding, the bind-time envelope check,
   the explicit UNAVAILABLE outcome, the legacy_direct_write guard, the
   post-run subject-unchanged check, and the evidence files. No DB, no LLM.
2. **Child-process** -- the real `core-admin` entry point, proving early
   dispatch (before the heavy imports) and the pre-bootstrap refusals. No DB.
3. **Live** -- the real run against a disposable Postgres and a reachable
   LLM; opt-in via `CORE_EXTERNAL_RUN_LIVE=1`, otherwise skipped. Expected
   to end UNAVAILABLE on a schema-only database (no cognitive roles seeded):
   Unit 2 does not claim the complete runner is operational.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from cli.runtime_external_run import (
    EXIT_BINDING_REFUSED,
    EXIT_INTERNAL_FAILURE,
    EXIT_RAN,
    EXIT_UNAVAILABLE,
    QDRANT_URL_UNBOUND,
    ExternalRunOptions,
    execute,
    guard_legacy_direct_write,
    matches_route,
    parse_allowed_hosts,
    parse_args,
    runner_prompt_sources,
    vector_store_leak,
)
from shared.infrastructure.bundled_prompts import is_package_marker
from shared.infrastructure.intent.machinery_floor_integrity import verify_floor
from shared.infrastructure.intent.target_intent_assembly import subject_fingerprint


_HERE = Path(__file__).resolve().parent
REPO_ROOT = _HERE.parents[2]
OVERLAY_DIR = _HERE / "intent_overlay"


def _git(args: list[str], cwd: Path) -> None:
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def _subject(tmp_path: Path, *, with_intent: bool = False) -> Path:
    s = tmp_path / "subject"
    (s / "package").mkdir(parents=True)
    (s / "package" / "mod.py").write_text("x = 1\n")
    if with_intent:
        (s / ".intent" / "rules" / "code").mkdir(parents=True)
        (s / ".intent" / "rules" / "code" / "subject_rule.json").write_text("{}\n")
    _git(["init", "-q"], s)
    _git(["add", "-A"], s)
    _git(["commit", "-q", "-m", "frozen"], s)
    return s


SEED_DIR = _HERE / "seed"


def _opts(
    subject: Path,
    evidence: Path | None,
    overlay: Path | None = OVERLAY_DIR,
    seed: Path | None = SEED_DIR,
) -> ExternalRunOptions:
    return ExternalRunOptions(
        subject=subject,
        goal="Evaluate the package",
        workflow_type="code_modification",
        overlay=overlay,
        evidence_dir=evidence,
        write=False,
        seed=seed,
    )


class _Fakes:
    """Injectable dependencies that record what the route did with them."""

    def __init__(
        self,
        env: dict[str, str] | None = None,
        *,
        readiness_reason: str | None = None,
        develop_ok: bool = True,
    ) -> None:
        # The route binds REPO_PATH/MIND into the environ it was given; the
        # fakes read the same mapping (production passes os.environ).
        self.env: dict[str, str] = env if env is not None else {}
        self.readiness_reason = readiness_reason
        self.develop_ok = develop_ok
        self.bootstrap_env: dict[str, str] = {}
        self.develop_calls: list[tuple[str, str, bool]] = []
        self.seed_calls: list[str] = []
        self.develop_env: dict[str, str] = {}
        # a bare object with a settable attribute, like CoreContext
        self.context = type("Ctx", (), {"target_binding": None})()

    async def seed_environment(
        self,
        context: Any,
        seed_dir: Path,
        database_url: str,
        copy: Any,
        evidence_root: Path,
    ) -> str:
        assert context is self.context
        assert seed_dir.is_dir()
        assert evidence_root.name == "evidence"
        self.seeded = True
        self.seed_calls.append(str(seed_dir))
        assert self.env.get("QDRANT_URL") == QDRANT_URL_UNBOUND, (
            "ruling C: bound empty before any seeding/bootstrap"
        )
        return "5" * 64

    async def cognitive_init(self, context: Any) -> None:
        assert getattr(self, "seeded", False), "cognitive init must follow seeding"

    async def bootstrap(self, expected_target: Path, expected_mind: Path) -> Any:
        self.bootstrap_env = {k: self.env.get(k, "") for k in ("REPO_PATH", "MIND")}
        assert Path(self.bootstrap_env["REPO_PATH"]) == expected_target
        assert Path(self.bootstrap_env["MIND"]) == expected_mind
        return self.context

    async def develop(
        self, context: Any, goal: str, workflow: str, write: bool, probes: bool = False
    ) -> tuple[bool, str]:
        assert context is self.context
        self.develop_env = {k: self.env.get(k, "") for k in ("REPO_PATH", "MIND")}
        self.develop_calls.append((goal, workflow, write))
        self.develop_probes = probes
        if self.readiness_reason is not None:
            # what develop_from_goal returns after the Worker recorded
            # post_unavailable (Unit 3): the stable prefix, never a phase error
            from will.autonomy.autonomous_developer import UNAVAILABLE_PREFIX

            return (False, f"{UNAVAILABLE_PREFIX}{self.readiness_reason} (run_id=r)")
        return (self.develop_ok, "fake run")


# --- 1. in-process, deterministic --------------------------------------------


def test_happy_path_binds_materializes_and_invokes(tmp_path: Path) -> None:
    subject = _subject(tmp_path)
    before = subject_fingerprint(subject)
    evidence = tmp_path / "evidence"
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)

    code = execute(
        _opts(subject, evidence),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )

    assert code == EXIT_RAN
    runs = list((evidence / "runs").iterdir())
    assert len(runs) == 1
    run = runs[0]
    target, ev = run / "target", run / "evidence"
    assert target.is_dir() and ev.is_dir(), "execution copy and evidence are siblings"
    assert verify_floor(target / ".intent").clean
    assert (target / ".intent" / "workers" / "proposal_consumer_worker.yaml").is_file()
    assert env["REPO_PATH"] == str(target) and env["MIND"] == str(target / ".intent")
    assert fakes.develop_calls == [("Evaluate the package", "code_modification", False)]
    tb = fakes.context.target_binding
    assert tb is not None, "the binding is attached to the context for the Worker"
    assert tb.bound_repo_path == str(target) and tb.subject_path == str(subject)
    assert len(tb.bound_sha) == 40 and tb.displaced == ()
    assert tb.seed_hash == "5" * 64
    assert env.get("QDRANT_URL") == QDRANT_URL_UNBOUND
    binding = json.loads((ev / "binding.json").read_text())
    assert binding["bound_repo_path"] == str(target)
    assert binding["subject_fingerprint_before"] == before
    assert len(binding["subject_sha"]) == 40
    assert len(binding["bound_sha"]) == 40 and len(binding["bound_tree_hash"]) == 40
    assert (target / ".git").is_dir(), "the copy has its own fresh history"
    assert binding["collisions_displaced"] == []
    outcome = json.loads((ev / "outcome.json").read_text())
    assert outcome == {"outcome": "RAN", "message": "fake run", "stage": "develop"}
    assert subject_fingerprint(subject) == before, "the frozen subject is untouched"
    assert not (subject / "evidence").exists()


def test_unavailable_is_explicit_not_a_generic_failure(tmp_path: Path) -> None:
    subject = _subject(tmp_path)
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(
        env, readiness_reason="no cognitive-role client for planner role 'planner'"
    )
    code = execute(
        _opts(subject, tmp_path / "evidence"),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_UNAVAILABLE
    assert len(fakes.develop_calls) == 1, (
        "the Worker is what records unavailability; the route does not pre-empt it"
    )
    run = next((tmp_path / "evidence" / "runs").iterdir())
    outcome = json.loads((run / "evidence" / "outcome.json").read_text())
    assert outcome["outcome"] == "UNAVAILABLE"
    assert outcome["stage"] == "develop"
    assert "planner" in outcome["message"]


def test_floor_wins_on_a_subject_with_colliding_intent(tmp_path: Path) -> None:
    subject = _subject(tmp_path, with_intent=True)
    (subject / ".intent" / "META").mkdir()
    (subject / ".intent" / "META" / "vocabulary.json").write_text('{"old": 1}\n')
    _git(["add", "-A"], subject)
    _git(["commit", "-q", "-m", "old law"], subject)
    before = subject_fingerprint(subject)
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    code = execute(
        _opts(subject, tmp_path / "evidence"),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_RAN
    run = next((tmp_path / "evidence" / "runs").iterdir())
    binding = json.loads((run / "evidence" / "binding.json").read_text())
    assert binding["collisions_displaced"] == ["META/vocabulary.json"]
    assert [d.path for d in fakes.context.target_binding.displaced] == [
        "META/vocabulary.json"
    ]
    manifest = json.loads((run / "evidence" / "collision_manifest.json").read_text())
    assert [d["path"] for d in manifest["displaced"]] == ["META/vocabulary.json"]
    assert (
        run / "evidence" / "displaced" / "META" / "vocabulary.json"
    ).read_text() == '{"old": 1}\n'
    assert verify_floor(run / "target" / ".intent").clean
    assert (
        run / "target" / ".intent" / "rules" / "code" / "subject_rule.json"
    ).is_file()
    assert subject_fingerprint(subject) == before


@pytest.mark.parametrize(
    "case",
    [
        "no_evidence_root",
        "evidence_inside_subject",
        "evidence_inside_core",
        "no_git",
        "no_database_url",
    ],
)
def test_pre_bootstrap_refusals(tmp_path: Path, case: str) -> None:
    subject = _subject(tmp_path)
    evidence: Path | None = tmp_path / "evidence"
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    if case == "no_evidence_root":
        evidence = None
    elif case == "evidence_inside_subject":
        evidence = subject / "ev"
    elif case == "evidence_inside_core":
        evidence = REPO_ROOT / "var" / "tmp" / "ev"
    elif case == "no_git":
        shutil.rmtree(subject / ".git")
    elif case == "no_database_url":
        env = {}
    fakes = _Fakes(env)
    code = execute(
        _opts(subject, evidence),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_BINDING_REFUSED
    assert fakes.develop_calls == []


def test_overlay_colliding_with_subject_law_is_refused(tmp_path: Path) -> None:
    subject = _subject(tmp_path, with_intent=True)
    overlay = tmp_path / "overlay"
    shutil.copytree(OVERLAY_DIR, overlay, ignore=shutil.ignore_patterns("__pycache__"))
    (overlay / "rules" / "code" / "subject_rule.json").write_text("{}\n")
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    code = execute(
        _opts(subject, tmp_path / "evidence", overlay),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_BINDING_REFUSED
    assert fakes.develop_calls == []


def test_missing_envelope_in_copy_is_refused_at_bind_time(tmp_path: Path) -> None:
    """#903 bind-time close: an overlay without the D-a envelope file yields
    a copy whose envelope cannot load -> refuse before bootstrap."""
    subject = _subject(tmp_path)
    overlay = tmp_path / "overlay"
    shutil.copytree(OVERLAY_DIR, overlay, ignore=shutil.ignore_patterns("__pycache__"))
    (overlay / "enforcement" / "config" / "safe_auto_approval_envelope.yaml").unlink()
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    code = execute(
        _opts(subject, tmp_path / "evidence", overlay),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_BINDING_REFUSED
    assert fakes.bootstrap_env == {}, "refused before bootstrap"
    run = next((tmp_path / "evidence" / "runs").iterdir())
    refusal = json.loads((run / "evidence" / "refusal.json").read_text())
    assert "safe_auto_approval_envelope" in refusal["reason"]


def test_floor_modified_in_copy_is_refused(tmp_path: Path, monkeypatch) -> None:
    import cli.runtime_external_run as route_mod
    from shared.infrastructure.intent import machinery_floor_integrity as mfi

    dirty = mfi.FloorIntegrityReport(ok=(), modified=("META/enums.json",), missing=())
    monkeypatch.setattr(mfi, "verify_floor", lambda _root: dirty)
    subject = _subject(tmp_path)
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    code = route_mod.execute(
        _opts(subject, tmp_path / "evidence"),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_BINDING_REFUSED
    assert fakes.develop_calls == []


def test_subject_changed_during_run_is_internal_failure(tmp_path: Path) -> None:
    subject = _subject(tmp_path)

    class _Tamper(_Fakes):
        async def develop(
            self,
            context: Any,
            goal: str,
            workflow: str,
            write: bool,
            probes: bool = False,
        ) -> tuple[bool, str]:
            (subject / "package" / "mod.py").write_text("x = 2\n")
            return (True, "tampered")

    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Tamper(env)
    code = execute(
        _opts(subject, tmp_path / "evidence"),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_INTERNAL_FAILURE
    run = next((tmp_path / "evidence" / "runs").iterdir())
    assert (run / "evidence" / "subject_changed.json").is_file()


def test_legacy_direct_write_guard() -> None:
    guard_legacy_direct_write()
    guard_legacy_direct_write(legacy_direct_write=False)
    with pytest.raises(Exception, match="legacy_direct_write"):
        guard_legacy_direct_write(legacy_direct_write=True)


def test_route_source_never_passes_legacy_direct_write() -> None:
    src = (REPO_ROOT / "src" / "cli" / "runtime_external_run.py").read_text(
        encoding="utf-8"
    )
    # the only occurrences are the guard's own docstring/refusal text
    for line in src.splitlines():
        if "legacy_direct_write=True" in line:
            assert "refuse" in line.lower() or line.strip().startswith(
                ("#", '"', "'")
            ), line
    assert "develop_from_goal(" in src


def test_missing_seed_is_refused_before_bootstrap(tmp_path: Path) -> None:
    subject = _subject(tmp_path)
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    code = execute(
        _opts(subject, tmp_path / "evidence", seed=None),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_BINDING_REFUSED
    assert fakes.bootstrap_env == {} and fakes.develop_calls == []


def test_qdrant_url_is_bound_empty_not_deleted(tmp_path: Path) -> None:
    """Ruling C. The variable is PRESET to the empty sentinel, not popped:
    Settings' dotenv cascade restores only preset keys, so a popped key would
    come back carrying CORE's own vector store (proved by
    test_settings_cascade_* below)."""
    subject = _subject(tmp_path)
    env = {
        "DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db",
        "QDRANT_URL": "http://cores-own-vectors:6333",
    }
    fakes = _Fakes(env)
    code = execute(
        _opts(subject, tmp_path / "evidence"),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_RAN
    assert env["QDRANT_URL"] == QDRANT_URL_UNBOUND == ""


@pytest.mark.parametrize(
    ("settings_url", "registry_url", "leaks"),
    [
        (None, None, False),
        ("", None, False),
        ("http://cores-own-vectors:6333", None, True),
        (None, "http://cores-own-vectors:6333", True),
        ("http://a:6333", "http://b:6333", True),
    ],
)
def test_vector_store_leak_names_every_carrier(
    settings_url: str | None, registry_url: str | None, leaks: bool
) -> None:
    text = vector_store_leak(
        settings_qdrant_url=settings_url, service_registry_qdrant_url=registry_url
    )
    assert (text is not None) is leaks
    if leaks:
        assert "ruling C" in text
        if settings_url:
            assert "Settings.QDRANT_URL" in text
        if registry_url:
            assert "service_registry.qdrant_url" in text


def _fresh_settings_qdrant_url(
    extra_env: dict[str, str], *, drop: tuple[str, ...]
) -> str:
    """What `shared.config.settings.QDRANT_URL` resolves to in a fresh,
    NON-pytest process (PYTEST_CURRENT_TEST stripped so Settings takes the
    real dotenv-cascade branch, exactly like `core-admin` from a shell)."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("PYTEST_CURRENT_TEST", "CORE_ENV", "DATABASE_URL", *drop)
    }
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env.update(extra_env)
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            "from shared.config import settings; print(repr(settings.QDRANT_URL))",
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr[-2000:]
    return completed.stdout.strip().splitlines()[-1]


@pytest.mark.skipif(
    not (REPO_ROOT / ".env").is_file(),
    reason="needs CORE's own .env to prove the cascade",
)
def test_settings_cascade_reinstates_a_deleted_qdrant_url() -> None:
    """The failure mode ruling C's implementation must not rely on: with the
    variable ABSENT, a fresh process gets whatever CORE's .env says. This
    test documents the cascade; it passes whether .env sets QDRANT_URL or not,
    but when it does, the value is CORE's own -- which is the leak."""
    resolved = _fresh_settings_qdrant_url({}, drop=("QDRANT_URL",))
    dotenv_value = None
    for line in (REPO_ROOT / ".env").read_text().splitlines():
        if line.startswith("QDRANT_URL="):
            dotenv_value = line.split("=", 1)[1].strip().strip("'\"")
    assert resolved == repr(dotenv_value)


def test_settings_cascade_honours_the_empty_sentinel() -> None:
    """Ruling C's mechanism: a PRESET empty QDRANT_URL survives the cascade
    and Settings normalizes it to None -- the same value an unconfigured
    vector store yields, so every `is None` consumer keeps its meaning."""
    assert (
        _fresh_settings_qdrant_url({"QDRANT_URL": QDRANT_URL_UNBOUND}, drop=())
        == "None"
    )


def test_runner_prompt_is_installed_into_the_copy(tmp_path: Path) -> None:
    subject = _subject(tmp_path)
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    assert (
        execute(
            _opts(subject, tmp_path / "evidence"),
            core_repo_root=REPO_ROOT,
            environ=env,
            bootstrap=fakes.bootstrap,
            seed_environment=fakes.seed_environment,
            cognitive_init=fakes.cognitive_init,
            develop=fakes.develop,
        )
        == EXIT_RAN
    )
    run = next((tmp_path / "evidence" / "runs").iterdir())
    installed = run / "target" / "var" / "prompts" / "plan_goal" / "model.yaml"
    assert (
        installed.read_bytes()
        == (
            REPO_ROOT / "src" / "shared" / "_prompts" / "plan_goal" / "model.yaml"
        ).read_bytes()
    )
    assert (run / "evidence" / "prompt_collision_manifest.json").is_file()
    # Ruling B at its principle: the runner's WHOLE prompt set is machinery.
    runner_root = REPO_ROOT / "src" / "shared" / "_prompts"
    runner_ids = {
        e.name
        for e in runner_root.iterdir()
        if (e.is_dir() and (e / "model.yaml").is_file())
        or (
            e.is_file() and not e.name.startswith(".") and not is_package_marker(e.name)
        )
    }
    copy_ids = {e.name for e in (run / "target" / "var" / "prompts").iterdir()}
    assert copy_ids == runner_ids and len(runner_ids) > 2
    assert set(runner_prompt_sources(REPO_ROOT)) == runner_ids
    loose = sorted(
        e.name
        for e in runner_root.iterdir()
        if e.is_file() and not is_package_marker(e.name)
    )
    assert loose, "CORE's corpus has loose prompt files; the copy carries them"
    for name in loose:
        assert (run / "target" / "var" / "prompts" / name).read_bytes() == (
            runner_root / name
        ).read_bytes()
    manifest = json.loads(
        (run / "evidence" / "prompt_collision_manifest.json").read_text()
    )
    assert {p["prompt_id"] for p in manifest["prompts"]} == runner_ids


def test_runner_prompt_sources_require_the_planner_artifacts(tmp_path: Path) -> None:
    """A runner root whose prompt set lacks the planner's ids is refused
    before anything is copied -- the readiness probe would fail later anyway,
    but the refusal names the cause at the source."""
    (tmp_path / "var" / "prompts" / "something_else").mkdir(parents=True)
    (tmp_path / "var" / "prompts" / "something_else" / "model.yaml").write_text(
        "id: x\n"
    )
    with pytest.raises(Exception, match="lacks the planner artifacts"):
        runner_prompt_sources(tmp_path)


# --- 2. child-process: real entry point, early dispatch ------------------------


def _core_admin() -> list[str]:
    exe = shutil.which("core-admin")
    if exe:
        return [exe]
    return [sys.executable, "-m", "cli.admin_cli"]


def test_matches_route_is_exact() -> None:
    assert matches_route(["runtime", "external-run", "--subject", "x"])
    assert not matches_route(["runtime", "external-verify", "--target", "x"])
    assert not matches_route(["runtime"])


@pytest.mark.integration
def test_child_process_refuses_without_evidence_root(tmp_path: Path) -> None:
    subject = _subject(tmp_path)
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("CORE_EVIDENCE_DIR", "REPO_PATH", "MIND")
    }
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    completed = subprocess.run(
        [
            *_core_admin(),
            "runtime",
            "external-run",
            "--subject",
            str(subject),
            "--goal",
            "g",
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == EXIT_BINDING_REFUSED, completed.stderr[-2000:]
    assert "no evidence root" in completed.stderr
    assert not (tmp_path / "evidence").exists()


@pytest.mark.integration
def test_child_process_refuses_evidence_root_inside_core(tmp_path: Path) -> None:
    subject = _subject(tmp_path)
    env = {k: v for k, v in os.environ.items() if k not in ("REPO_PATH", "MIND")}
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["CORE_EVIDENCE_DIR"] = str(REPO_ROOT / "var" / "tmp" / "ev")
    completed = subprocess.run(
        [
            *_core_admin(),
            "runtime",
            "external-run",
            "--subject",
            str(subject),
            "--goal",
            "g",
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == EXIT_BINDING_REFUSED, completed.stderr[-2000:]
    assert "CORE's checkout" in completed.stderr


# --- 3. live (opt-in) -----------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(
    os.environ.get("CORE_EXTERNAL_RUN_LIVE") != "1",
    reason="live external run needs Docker + a reachable LLM; opt in with CORE_EXTERNAL_RUN_LIVE=1",
)
def test_live_external_run_against_disposable_database(tmp_path: Path) -> None:
    """Real entry point, real bootstrap against a disposable schema-only
    Postgres, seeded from the fixture seed (rulings A/D/E) with the runner's
    planner prompts installed (ruling B) and no vector store (ruling C).

    Expected: RAN. The seeded planner plans on the pinned qwen2.5-coder:3b,
    RUNTIME generates code for every step on the same resource
    (Coder/RemoteCoder assignments, ruling A), AUDIT passes -- check.imports
    bound to the execution copy (its policy rules/code/imports delivered by
    the fixture overlay, Governor ruling 2026-09-15) and the style check --
    and EXECUTION is a dry run (no --write).

    What the APPARATUS guarantees, and what this test therefore pins: the
    instrument reaches a recorded verdict -- RAN, or a FAILED that STATES a
    model verdict: the coder's own "succeeded for N/M steps" at runtime, or
    an audit gate finding with an integer count from an action that ran
    (never a "?" refusal, #904; never an empty reason) -- and export-run
    reconstructs the run complete. Governor ruling 2026-09-15: model weakness
    is trial evidence, not something to patch; the pinned 3b has produced
    both a clean 5-step run (RAN, 412ce4a8, 120s) and a 2-step run with a
    stale `typing.List` import in its generated code (FAILED at audit with
    count 2), so a strict RAN pin would measure the model, not the apparatus.
    A crash, a refusal-before-execution, or an unrecorded outcome is red. The
    child's complete logs are in the run's evidence directory for that case.
    Requires ruff on PATH (the daemon unit has .venv/bin; a plain shell may
    not -- check.imports then reports "ruff not found", see #904)."""
    sys.path.insert(0, str(_HERE))
    from db_provisioning import (  # type: ignore[import-not-found]
        start_disposable_database,
        stop_disposable_database,
    )

    subject = _subject(tmp_path)
    before = subject_fingerprint(subject)
    db = start_disposable_database()
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("REPO_PATH", "MIND")}
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        env["CORE_EVIDENCE_DIR"] = str(tmp_path / "evidence")
        env["DATABASE_URL"] = db.database_url
        completed = subprocess.run(
            [
                *_core_admin(),
                "runtime",
                "external-run",
                "--subject",
                str(subject),
                "--goal",
                "Evaluate the package",
                "--overlay",
                str(OVERLAY_DIR),
                "--seed",
                str(SEED_DIR),
            ],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=600,
        )
        # The child's COMPLETE stdout/stderr, from process start, lands in
        # the run's own evidence directory before any assertion can fail:
        # an early failure that leaves no trace is not evidence of anything
        # (the 1-of-7 unlogged failure on 2026-09-15 is "cause unknown").
        run = next((tmp_path / "evidence" / "runs").iterdir())
        (run / "evidence" / "child.stdout.log").write_text(completed.stdout)
        (run / "evidence" / "child.stderr.log").write_text(completed.stderr)
        # Unit 3 proof, while the disposable DB is still up: the Blackboard
        # on the isolated database carries the run's identity WITH the
        # binding, and `export-run` bound to the copy reconstructs it.
        outcome = json.loads((run / "evidence" / "outcome.json").read_text())
        run_id = outcome["message"].rsplit("run_id=", 1)[-1].rstrip(")")
        export_env = dict(env)
        export_env["REPO_PATH"] = str(run / "target")
        export_env["MIND"] = str(run / "target" / ".intent")
        exported = subprocess.run(
            [*_core_admin(), "workers", "export-run", run_id, "--stdout"],
            cwd=REPO_ROOT,
            env=export_env,
            capture_output=True,
            text=True,
            timeout=300,
        )
    finally:
        stop_disposable_database(db)
    log_hint = f"full log: {run / 'evidence' / 'child.stderr.log'}"
    model_verdict = (
        outcome["outcome"] == "FAILED"
        and outcome["stage"] == "develop"
        and (
            outcome["message"].startswith("Workflow failed at phase: audit")
            or outcome["message"].startswith("Workflow failed at phase: runtime")
        )
    )
    assert completed.returncode == EXIT_RAN or (
        completed.returncode == EXIT_INTERNAL_FAILURE and model_verdict
    ), f"{log_hint}\n{completed.stderr[-3000:]}"
    assert (run / "evidence" / "binding.json").is_file()
    assert subject_fingerprint(subject) == before
    assert exported.returncode == 0, exported.stderr[-3000:]
    doc = json.loads(exported.stdout.splitlines()[-1])
    assert doc["run_id"] == run_id
    assert doc["completeness"] == "complete", (
        "the unavailable outcome IS the terminal entry"
    )
    tb = doc["target_binding"]
    assert tb is not None
    binding = json.loads((run / "evidence" / "binding.json").read_text())
    assert tb["subject_sha"] == binding["subject_sha"]
    assert tb["bound_tree_hash"] == binding["bound_tree_hash"]
    assert tb["floor_hash"] == binding["floor_hash"]
    assert tb["overlay_hash"] == binding["overlay_hash"]
    subjects = [e["subject"] for e in doc["entries"]]
    assert f"goal_run.{run_id}.start" in subjects
    assert f"goal_run.{run_id}.outcome" in subjects
    start_entry = next(e for e in doc["entries"] if e["subject"].endswith(".start"))
    assert start_entry["payload"]["policy_counsel"].startswith("unavailable"), (
        "ruling C: the run's own identity says that the planner got no rules"
    )
    assert tb["seed_hash"] and len(tb["seed_hash"]) == 64
    outcome_entry = next(e for e in doc["entries"] if e["subject"].endswith(".outcome"))
    plan = outcome_entry["payload"]["plan"]
    assert plan["steps_count"] >= 1 and isinstance(plan["execution_plan"], list), (
        "the seeded planner planned, and the plan is on the Blackboard as data"
    )
    phases = {p["name"]: p for p in outcome_entry["payload"]["phases"]}
    assert phases["parse"]["ok"], phases
    if outcome["outcome"] == "RAN":
        assert outcome_entry["payload"]["ok"] is True
        assert all(phases[n]["ok"] for n in ("runtime", "audit", "execution")), phases
    else:
        # A STATED model verdict from an instrument that ran -- never a
        # refusal presented as one (#904), never an empty reason.
        reason = outcome_entry["payload"]["reason"]
        failed_phase = outcome_entry["payload"]["failed_phase"]
        if failed_phase == "runtime":
            verdict = re.search(r"succeeded for (\d+)/(\d+) steps", reason)
            assert verdict and int(verdict.group(1)) < int(verdict.group(2)), (
                f"runtime failed without a stated verdict: {reason!r} ({log_hint})"
            )
        else:
            assert failed_phase == "audit" and phases["runtime"]["ok"], phases
            assert "? unresolvable" not in reason, f"refusal misreported: {reason}"
            count = re.search(r"(\d+) unresolvable import", reason)
            assert count and int(count.group(1)) > 0, (
                f"audit failed without a gate finding: {reason} ({log_hint})"
            )


# --------------------------------------------------------------------------- #895 U3 probes


def test_parse_allowed_hosts_repeatable_comma_separated_normalized() -> None:
    assert parse_allowed_hosts(["192.168.20.40:11434, Db.Local", "db.local"]) == (
        "192.168.20.40:11434",
        "db.local",
    )
    assert parse_allowed_hosts(None) == ()
    assert parse_allowed_hosts([" , "]) == ()


def test_route_and_parse_args_import_nothing_under_shared(tmp_path: Path) -> None:
    """The bind invariant, proven in a fresh interpreter: neither importing
    the route module nor ``parse_args`` (which runs BEFORE ``execute`` binds
    REPO_PATH/MIND at step 2b) may import anything under ``shared`` --
    ``shared/__init__.py`` constructs ``Settings()`` against CORE's own
    checkout, after which every runtime root disagrees with the execution
    copy and the run refuses with exit 64. Found live on 2026-09-17: U3-3's
    ``parse_args`` imported the ``--allowed-hosts`` normalizer from
    ``shared.infrastructure.intent.external_run_egress``. Pytest cannot see
    this in-process because ``Settings`` already exists here."""
    probe = (
        "import sys\n"
        "import cli.runtime_external_run as r\n"
        "r.parse_args(['runtime', 'external-run', '--subject', 'x', '--goal', 'g',"
        " '--workflow', 'evaluation', '--probes', '--allowed-hosts', 'a,b:1'])\n"
        "leaked = sorted(m for m in sys.modules if m == 'shared' or m.startswith('shared.'))\n"
        "print(leaked)\n"
    )
    env = {k: v for k, v in os.environ.items() if k not in ("REPO_PATH", "MIND")}
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    completed = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert completed.stdout.strip() == "[]", completed.stdout


def test_parse_args_probes_and_evaluation_workflow(tmp_path: Path) -> None:
    opts = parse_args(
        [
            "runtime",
            "external-run",
            "--subject",
            str(tmp_path),
            "--goal",
            "g",
            "--workflow",
            "evaluation",
            "--probes",
        ]
    )
    assert opts.workflow_type == "evaluation"
    assert opts.probes is True
    assert (
        parse_args(
            ["runtime", "external-run", "--subject", str(tmp_path), "--goal", "g"]
        ).probes
        is False
    )


def test_probes_flag_reaches_develop(tmp_path: Path) -> None:
    subject = _subject(tmp_path)
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    opts = _opts(subject, tmp_path / "evidence")
    code = execute(
        ExternalRunOptions(**{**opts.__dict__, "probes": True}),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_RAN
    assert fakes.develop_probes is True


def test_failed_probe_is_an_apparatus_integrity_refusal(tmp_path: Path) -> None:
    """A failed I-5/I-6 probe: outcome APPARATUS_INTEGRITY_FAILED, exit 2 --
    neither UNAVAILABLE (4) nor an internal failure (64)."""
    from will.autonomy.autonomous_developer import APPARATUS_INTEGRITY_PREFIX

    class _ProbeFails(_Fakes):
        async def develop(
            self,
            context: Any,
            goal: str,
            workflow: str,
            write: bool,
            probes: bool = False,
        ) -> tuple[bool, str]:
            assert probes is True
            return (False, f"{APPARATUS_INTEGRITY_PREFIX}I-5, I-6 (run_id=r)")

    subject = _subject(tmp_path)
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _ProbeFails(env)
    opts = _opts(subject, tmp_path / "evidence")
    code = execute(
        ExternalRunOptions(**{**opts.__dict__, "probes": True}),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
    )
    assert code == EXIT_BINDING_REFUSED
    run = next((tmp_path / "evidence" / "runs").iterdir())
    outcome = json.loads((run / "evidence" / "outcome.json").read_text())
    assert outcome["outcome"] == "APPARATUS_INTEGRITY_FAILED"
    assert outcome["stage"] == "probes"
    assert outcome["failed_probes"] == ["I-5", "I-6"]


# --------------------------------------------------------------------------- #895 U3 egress / evidence


def _run(
    tmp_path: Path, fakes: _Fakes, env: dict[str, str], **opt_overrides: Any
) -> int:
    opts = _opts(_subject(tmp_path), tmp_path / "evidence")
    return execute(
        ExternalRunOptions(**{**opts.__dict__, **opt_overrides}),
        core_repo_root=REPO_ROOT,
        environ=env,
        bootstrap=fakes.bootstrap,
        seed_environment=fakes.seed_environment,
        cognitive_init=fakes.cognitive_init,
        develop=fakes.develop,
        registered_resources=getattr(fakes, "registered_resources", _no_registry),
    )


async def _no_registry() -> list[dict[str, Any]]:
    raise AssertionError(
        "registered endpoints must not be read without --allowed-hosts"
    )


def _evidence(tmp_path: Path) -> Path:
    return next((tmp_path / "evidence" / "runs").iterdir()) / "evidence"


def test_binding_carries_task_statement_sha256_and_allowed_hosts(
    tmp_path: Path,
) -> None:
    import hashlib

    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    assert _run(tmp_path, fakes, env) == EXIT_RAN
    binding = json.loads((_evidence(tmp_path) / "binding.json").read_text())
    assert (
        binding["task_statement_sha256"]
        == hashlib.sha256(b"Evaluate the package").hexdigest()
    )
    assert binding["allowed_hosts"] == [] and binding["probes"] is False


def test_egress_recorded_not_enforced_without_allowed_hosts(tmp_path: Path) -> None:
    env = {"DATABASE_URL": "postgresql://x:s3cret@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    assert _run(tmp_path, fakes, env) == EXIT_RAN
    egress = json.loads((_evidence(tmp_path) / "egress.json").read_text())
    assert egress["enforcement"] == "not_requested"
    assert egress["reconciled"] == "not_requested"
    by_name = {e["name"]: e for e in egress["preflight"]}
    # the seed fixture's endpoint, the DB host/port, the unbound vector store
    assert by_name["ollama_qwen_coder_3b_trial"]["host"] == "192.168.20.40"
    assert by_name["DATABASE_URL"] == {
        **by_name["DATABASE_URL"],
        "host": "127.0.0.1",
        "port": 1,
        "status": "configured",
    }
    assert by_name["QDRANT_URL"]["status"] == "unbound"
    assert "s3cret" not in (_evidence(tmp_path) / "egress.json").read_text()


def test_egress_preflight_refuses_before_seeding(tmp_path: Path) -> None:
    """The seed fixture's LLM host is not allowed: refused with exit 2 and the
    ruled outcome shape, BEFORE seed_environment (the first egress) ran."""
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    code = _run(tmp_path, fakes, env, allowed_hosts=("127.0.0.1",))
    assert code == EXIT_BINDING_REFUSED
    assert fakes.seed_calls == [], "refused before the first egress"
    assert fakes.develop_calls == []
    ev = _evidence(tmp_path)
    outcome = json.loads((ev / "outcome.json").read_text())
    assert outcome["outcome"] == "REFUSED" and outcome["code"] == EXIT_BINDING_REFUSED
    assert outcome["stage"] == "preflight.egress"
    assert outcome["rejected_host"] == "192.168.20.40"
    assert outcome["rejected_port"] == 11434
    assert outcome["allowed_hosts"] == ["127.0.0.1"]
    assert "ADR-159" in outcome["reason"]
    assert (ev / "refusal.json").is_file()
    # the inventory is written on the refusal path too, and lists itself
    inventory = json.loads((ev / "write_inventory.json").read_text())
    assert "write_inventory.json" in inventory["evidence_dir"]["files"]


def test_egress_reconcile_refuses_a_registered_endpoint_outside_the_set(
    tmp_path: Path,
) -> None:
    """Seed documents pass, but what the seeding actually registered points
    elsewhere: the post-seed reconcile refuses (stage preflight.egress.reconcile)."""
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)

    async def registered() -> list[dict[str, Any]]:
        return [{"name": "rogue", "api_url": "http://10.9.9.9:11434"}]

    fakes.registered_resources = registered  # type: ignore[attr-defined]
    code = _run(
        tmp_path, fakes, env, allowed_hosts=("192.168.20.40:11434", "127.0.0.1")
    )
    assert code == EXIT_BINDING_REFUSED
    assert len(fakes.seed_calls) == 1, "preflight passed; seeding ran"
    assert fakes.develop_calls == [], "refused before the goal"
    outcome = json.loads((_evidence(tmp_path) / "outcome.json").read_text())
    assert outcome["stage"] == "preflight.egress.reconcile"
    assert outcome["rejected_host"] == "10.9.9.9"
    egress = json.loads((_evidence(tmp_path) / "egress.json").read_text())
    assert egress["enforcement"] == "enforced"
    assert egress["reconciled"][0]["name"] == "rogue"


def test_egress_enforced_and_clean_runs_the_goal(tmp_path: Path) -> None:
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)

    async def registered() -> list[dict[str, Any]]:
        return [
            {
                "name": "ollama_qwen_coder_3b_trial",
                "api_url": "http://192.168.20.40:11434",
            }
        ]

    fakes.registered_resources = registered  # type: ignore[attr-defined]
    code = _run(tmp_path, fakes, env, allowed_hosts=("192.168.20.40", "127.0.0.1:1"))
    assert code == EXIT_RAN
    assert len(fakes.develop_calls) == 1


def test_write_inventory_has_three_sections_and_lists_itself(tmp_path: Path) -> None:
    env = {"DATABASE_URL": "postgresql://x:y@127.0.0.1:1/db"}
    fakes = _Fakes(env)
    assert _run(tmp_path, fakes, env) == EXIT_RAN
    ev = _evidence(tmp_path)
    inventory = json.loads((ev / "write_inventory.json").read_text())
    assert inventory["self"] == "write_inventory.json"
    assert set(inventory) >= {"subject", "copy", "evidence_dir", "recorded_at"}
    assert inventory["subject"]["status_porcelain"] == []
    assert (
        inventory["subject"]["fingerprint_before"]
        == inventory["subject"]["fingerprint_after"]
    )
    assert inventory["copy"]["status_porcelain"] == []
    assert inventory["copy"]["diff_name_status_vs_bound_sha"] == []
    files = inventory["evidence_dir"]["files"]
    assert "write_inventory.json" in files and "binding.json" in files
    assert files == sorted(files)
    on_disk = sorted(str(p.relative_to(ev)) for p in ev.rglob("*") if p.is_file())
    assert files == on_disk
