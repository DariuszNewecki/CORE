"""The daily promotion proposal (ADR-171): main's newest green merge since
live, high-risk changes first, one branch per proposal, promote/<sha>, into live."""

from __future__ import annotations

import base64
import json

import httpx
import pytest

from body.services.promotion import (
    build_proposal,
    live_commit,
    publish,
    risk_class,
)
from body.services.thesis.github import GitHub


LIVE = "a" * 40
M1, M2, M3 = "1" * 40, "2" * 40, "3" * 40
FEATURE = "f" * 40


def _merge(sha: str, number: int) -> dict:
    return {
        "sha": sha,
        "commit": {"message": f"Merge pull request #{number} from o/branch\n\nx"},
    }


class _GitHub:
    def __init__(self) -> None:
        self.status = "ahead"
        # Chronological, as GitHub lists them: a feature commit, then merges.
        self.commits = [
            {"sha": FEATURE, "commit": {"message": "fix: a thing"}},
            _merge(M1, 11),
            _merge(M2, 12),
            _merge(M3, 13),
        ]
        self.ci = {M1: "success", M2: "success", M3: "success"}
        self.more_runs: dict[str, list[dict]] = {}
        # A path, or GitHub's own entry (a rename carries previous_filename).
        self.files: dict[int, list] = {
            11: ["infra/core-deploy", "tests/infra/test_core_deploy.py"],
            12: ["src/api/dependencies.py", ".intent/rules/a.json"],
            13: ["infra/scripts/migrations/20261019_x.sql", "README.md"],
        }
        self.branches: dict[str, str] = {}  # promote/... -> sha
        self.live_ref: str | None = None
        self.open_pulls: list[dict] = []
        self.calls: list[tuple[str, str, dict | None]] = []
        self.contents: dict[tuple[str, str], bytes] = {}  # (path, ref) -> bytes

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/o/r/")
        if request.url.query:
            path += "?" + request.url.query.decode()
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, path, body))
        if path == f"compare/{LIVE}...main":
            return httpx.Response(
                200, json={"status": self.status, "commits": self.commits}
            )
        if path.startswith("commits/") and "check-runs" in path:
            sha = path.split("/")[1]
            conclusion = self.ci[sha]
            status = "in_progress" if conclusion is None else "completed"
            run = {"id": 1, "name": "ci", "status": status, "conclusion": conclusion}
            return httpx.Response(
                200, json={"check_runs": [run, *self.more_runs.get(sha, [])]}
            )
        if path.startswith("pulls/") and path.endswith("/files?per_page=100"):
            number = int(path.split("/")[1])
            return httpx.Response(
                200,
                json=[
                    f if isinstance(f, dict) else {"filename": f}
                    for f in self.files[number]
                ],
            )
        if path.startswith("pulls/") and request.method == "GET" and path[6:].isdigit():
            return httpx.Response(200, json={"title": f"PR {path[6:]}"})
        if path.startswith("contents/"):
            name, _, ref = path.removeprefix("contents/").partition("?ref=")
            data = self.contents.get((name, ref))
            if data is None:
                return httpx.Response(404)
            content = base64.b64encode(data).decode()
            return httpx.Response(200, json={"encoding": "base64", "content": content})
        if path == "git/ref/heads/live":
            if self.live_ref is None:
                return httpx.Response(404)
            return httpx.Response(200, json={"object": {"sha": self.live_ref}})
        if path.startswith("git/ref/heads/promote/"):
            sha = self.branches.get(path.removeprefix("git/ref/heads/"))
            if sha is None:
                return httpx.Response(404)
            return httpx.Response(200, json={"object": {"sha": sha}})
        if request.method == "DELETE":
            return httpx.Response(204)
        if path.startswith("pulls?state=open"):
            return httpx.Response(200, json=self.open_pulls)
        if request.method in ("POST", "PATCH"):
            return httpx.Response(
                201, json={"html_url": "https://github.com/o/r/pull/99"}
            )
        return httpx.Response(500, json={})

    def writes(self) -> list[tuple[str, str, dict | None]]:
        return [c for c in self.calls if c[0] in ("POST", "PATCH", "DELETE")]


async def _build(fake: _GitHub, **kwargs):
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)) as c:
        return await build_proposal(GitHub("o/r", "t", c), LIVE, **kwargs)


async def _publish(fake: _GitHub, proposal) -> str:
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)) as c:
        return await publish(GitHub("o/r", "t", c), proposal)


@pytest.mark.parametrize(
    "path, kind",
    [
        ("infra/core-pipeline", "host"),
        ("infra/systemd/core-api.service", "host"),
        (".intent/rules/x.json", "law"),
        ("infra/scripts/migrations/2026.sql", "migration"),
        ("src/shared/_migrations/infra/migrations/manifest.yaml", "migration"),
        ("src/api/dependencies.py", "security"),
        ("src/body/sandbox/runner.py", "security"),
        ("src/body/governance/law_custody/writer.py", "security"),
        ("src/mind/logic/engines/ast_gate/checks/modularity_checks.py", "gates"),
        ("src/mind/governance/auditor.py", "gates"),
        (".github/workflows/core-ci.yml", "gates"),
        ("src/mind/logic/engines/ast_gate/base.py", None),
        ("src/cli/resources/law/apply.py", None),
        ("tests/body/sandbox/test_x.py", None),
        ("README.md", None),
    ],
)
def test_risk_classes(path: str, kind: str | None) -> None:
    assert risk_class(path) == kind


async def test_the_newest_green_merge_is_proposed_with_every_change() -> None:
    proposal = await _build(_GitHub())
    assert proposal.candidate == M3
    assert [c.number for c in proposal.changes] == [11, 12, 13]


async def test_a_newer_merge_without_green_ci_is_skipped_and_named() -> None:
    fake = _GitHub()
    fake.ci[M3] = None  # still running
    fake.ci[M2] = "failure"
    proposal = await _build(fake)
    assert proposal.candidate == M1
    assert [c.number for c in proposal.changes] == [11]
    assert proposal.skipped == [M3, M2]
    assert f"`{M3[:12]}`" in proposal.body()


def _extra(name: str, app: int = 15368) -> dict:
    return {
        "id": 2,
        "name": name,
        "app": {"id": app},
        "status": "completed",
        "conclusion": "failure",
    }


async def test_a_failed_dependabot_update_attempt_does_not_hide_a_commit() -> None:
    # 2026-12-22: Dependabot's own update job failed on main's newest commit,
    # and the 06:00 run said there was nothing to promote.
    fake = _GitHub()
    fake.more_runs[M3] = [_extra("Dependabot")]
    assert (await _build(fake)).candidate == M3


async def test_other_failed_checks_and_another_apps_dependabot_still_count() -> None:
    for run in (_extra("Analyze (python)"), _extra("Dependabot", app=99)):
        fake = _GitHub()
        fake.more_runs[M3] = [run]
        assert (await _build(fake)).candidate == M2


async def test_nothing_new_or_nothing_green_proposes_nothing() -> None:
    fake = _GitHub()
    fake.status = "identical"
    assert await _build(fake) is None
    fake = _GitHub()
    fake.ci = {M1: "failure", M2: None, M3: "cancelled"}
    assert await _build(fake) is None


async def test_the_body_lists_high_risk_changes_first_in_the_adr_order() -> None:
    body = (await _build(_GitHub())).body()
    order = [
        body.index("**Host and infra changes"),
        body.index("**Law (.intent/)**"),
        body.index("**Database migrations**"),
        body.index("**Login, permissions and security**"),
        body.index("## Checks"),
        body.index("## All changes"),
        body.index("## Your decision"),
    ]
    assert order == sorted(order)
    assert "`infra/core-deploy` — #11 PR 11" in body
    assert "tests/infra" not in body.split("## Checks")[0]  # tests are not high risk


async def test_reject_promises_only_what_the_code_does() -> None:
    # Review finding F6: no code reverts a rejected promotion's changes.
    decision = (await _build(_GitHub())).body().split("## Your decision")[1]
    assert "then reverted" not in decision
    assert "the next daily proposal carries these changes again" in decision


async def test_a_change_to_a_check_the_governance_engine_or_ci_is_high_risk() -> None:
    fake = _GitHub()
    fake.files[13] = [
        "src/mind/logic/engines/ast_gate/checks/purity_checks.py",
        "src/mind/governance/auditor.py",
        ".github/workflows/core-ci.yml",
    ]
    high_risk = (await _build(fake)).body().split("## Checks")[0]
    assert "**Checks and gates" in high_risk
    for path in fake.files[13]:
        assert f"`{path}` — #13 PR 13" in high_risk


async def test_the_sandbox_line_reports_the_last_post_deploy_check() -> None:
    passed = {"last": {"result": "live", "sha": LIVE}}
    body = (await _build(_GitHub(), pipeline=passed)).body()
    assert f"Last deploy (`{LIVE[:12]}`): passed" in body
    failed = {"last": {"result": "failed", "sha": LIVE, "what": "probes failed"}}
    assert "probes failed" in (await _build(_GitHub(), pipeline=failed)).body()


async def test_urgent_is_named_in_the_title() -> None:
    assert (await _build(_GitHub(), urgent=True)).title().startswith("Urgent promotion")


BRANCH = f"promote/{M3[:12]}"


def _open(number: int, ref: str, sha: str) -> dict:
    return {"number": number, "head": {"ref": ref, "sha": sha}}


async def test_publish_opens_a_pull_request_from_the_candidates_own_branch() -> None:
    fake = _GitHub()
    proposal = await _build(fake)
    fake.calls.clear()
    assert await _publish(fake, proposal) == "https://github.com/o/r/pull/99"
    (ref, pull) = fake.writes()
    assert ref == ("POST", "git/refs", {"ref": f"refs/heads/{BRANCH}", "sha": M3})
    assert pull[:2] == ("POST", "pulls")
    assert pull[2]["head"] == BRANCH and pull[2]["base"] == "live"


async def test_an_open_promotions_head_never_moves() -> None:
    # Review finding F13: a newer candidate gets a new pull request; the
    # older one is closed and its branch deleted, never force-moved.
    fake = _GitHub()
    fake.open_pulls = [_open(98, "promote/next", M1)]
    fake.branches = {"promote/next": M1}
    proposal = await _build(fake)
    fake.calls.clear()
    await _publish(fake, proposal)
    assert [c[:2] for c in fake.writes()] == [
        ("POST", "git/refs"),
        ("POST", "pulls"),
        ("PATCH", "pulls/98"),
        ("DELETE", "git/refs/heads/promote/next"),
    ]
    assert fake.writes()[2][2] == {"state": "closed"}
    assert not any(c[2] and c[2].get("force") for c in fake.writes())


async def test_publish_for_the_same_candidate_only_updates_the_text() -> None:
    fake = _GitHub()
    fake.open_pulls = [_open(98, BRANCH, M3)]
    fake.branches = {BRANCH: M3}
    proposal = await _build(fake)
    fake.calls.clear()
    await _publish(fake, proposal)
    assert [c[:2] for c in fake.writes()] == [("PATCH", "pulls/98")]
    assert set(fake.writes()[0][2]) == {"title", "body"}


async def test_an_open_promotion_of_the_deployed_commit_is_left_open() -> None:
    # Deployed, but live not moved yet: GitHub marks it merged once it is.
    fake = _GitHub()
    fake.open_pulls = [_open(97, f"promote/{LIVE[:12]}", LIVE)]
    proposal = await _build(fake)
    fake.calls.clear()
    await _publish(fake, proposal)
    assert [c[:2] for c in fake.writes()] == [("POST", "git/refs"), ("POST", "pulls")]


async def test_pull_requests_into_live_not_from_promote_are_untouched() -> None:
    fake = _GitHub()
    fake.open_pulls = [_open(96, "hotfix", M1)]
    proposal = await _build(fake)
    fake.calls.clear()
    await _publish(fake, proposal)
    assert ("PATCH", "pulls/96") not in [c[:2] for c in fake.writes()]


async def _live(fake: _GitHub, pipeline):
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)) as c:
        return await live_commit(GitHub("o/r", "t", c), pipeline)


async def test_the_proposal_starts_from_the_deployed_commit_not_the_branch() -> None:
    # The live branch does not move without the runner's token: it lags.
    fake = _GitHub()
    fake.live_ref = "b" * 40
    assert await _live(fake, {"live": LIVE}) == (LIVE, None)
    assert not [c for c in fake.calls if "git/ref/heads/live" in c[1]]


async def test_without_the_status_the_branch_is_used_and_the_summary_says_so() -> None:
    fake = _GitHub()
    fake.live_ref = LIVE
    live, note = await _live(fake, None)
    assert live == LIVE and "could not be read" in note
    proposal = await _build(fake, note=note)
    assert "**Note:** core-pipeline's status could not be read" in proposal.body()


async def test_no_status_and_no_branch_knows_no_live_commit() -> None:
    assert await _live(_GitHub(), None) == (None, None)


async def test_alarms_come_first_and_only_when_there_are_any() -> None:
    body = (await _build(_GitHub(), alarms=["clone is behind main"])).body()
    assert "## CORE needs you first\n- clone is behind main" in body
    assert body.index("## CORE needs you first") < body.index("## Look at these first")
    assert "CORE needs you first" not in (await _build(_GitHub())).body()


def _rules(level: str) -> bytes:
    return json.dumps({"rules": [{"id": "x.rule", "enforcement": level}]}).encode()


async def test_summary_lists_rules_the_promotion_weakens_first() -> None:
    # The deploy installs merged law with `law apply-merge`, which computes
    # WEAKENING but waits on nothing; the promotion is where the governor
    # reads it, above everything else.
    fake = _GitHub()
    fake.contents[(".intent/rules/a.json", LIVE)] = _rules("blocking")
    fake.contents[(".intent/rules/a.json", M3)] = _rules("reporting")
    proposal = await _build(fake)
    assert proposal is not None
    body = proposal.body()
    assert "## Rules this promotion weakens or exempts code from" in body
    assert "rule x.rule: blocking -> reporting (WEAKENING)" in body
    assert body.index(
        "## Rules this promotion weakens or exempts code from"
    ) < body.index("## Look at these first")


async def test_a_stronger_rule_is_not_listed_as_weakening() -> None:
    fake = _GitHub()
    fake.contents[(".intent/rules/a.json", LIVE)] = _rules("reporting")
    fake.contents[(".intent/rules/a.json", M3)] = _rules("blocking")
    proposal = await _build(fake)
    assert proposal is not None
    assert proposal.weakened == []
    # Shown as "none", never left out: an empty result must not look like a
    # check that did not run.
    assert "Weakened rules / new exemptions: none." in proposal.body()


async def test_a_new_core_role_is_listed_as_an_exemption() -> None:
    # #1392: CORE_ROLE lives in src/, which merges without a law gate; it
    # exempts the file from the modularity size checks.
    fake = _GitHub()
    fake.files[12] = ["src/body/big.py", "src/body/same.py", "src/body/plain.py"]
    fake.contents[("src/body/big.py", M3)] = (
        b'x = 1\nCORE_ROLE = "facade"  # ADR-095 D3\n'
    )
    fake.contents[("src/body/big.py", LIVE)] = b"x = 1\n"
    fake.contents[("src/body/same.py", M3)] = b'CORE_ROLE = "catalog"\n'
    fake.contents[("src/body/same.py", LIVE)] = b'CORE_ROLE = "catalog"\n'
    fake.contents[("src/body/plain.py", M3)] = b"x = 1\n"
    proposal = await _build(fake)
    assert proposal is not None
    assert [w.path for w in proposal.weakened] == ["src/body/big.py"]
    assert "src/body/big.py declares CORE_ROLE = 'facade'" in proposal.body()
    # A file without CORE_ROLE at the candidate is not read at live.
    assert ("GET", f"contents/src/body/plain.py?ref={LIVE}", None) not in fake.calls


async def test_no_law_change_reads_no_law_files() -> None:
    fake = _GitHub()
    fake.files[12] = ["src/api/dependencies.py"]
    proposal = await _build(fake)
    assert proposal is not None
    assert proposal.weakened == []
    assert not any(path.startswith("contents/.intent/") for _, path, _ in fake.calls)


_PACK = "src/shared/_packs/architectural_boundaries.yaml"


def _raw_sql_pack(pattern: str) -> bytes:
    return (
        "rules:\n"
        "  - {id: arch.no_raw_sql_in_routes, enforcement: reporting}\n"
        "enforcement_mappings:\n"
        "  arch.no_raw_sql_in_routes:\n"
        "    engine: regex_gate\n"
        "    params:\n"
        "      forbidden_patterns:\n"
        f"        - '{pattern}'\n"
        "    scope: {applies_to: ['**/routes/**/*.py']}\n"
    ).encode()


# The pattern before and after #1540 (5d5440f4).
_SQL = (
    r"(?i)\b(SELECT|INSERT|UPDATE|DELETE|CREATE TABLE|DROP TABLE|ALTER TABLE)\b.{0,200}"
)


async def test_a_bundled_pack_change_that_narrows_a_rule_is_listed() -> None:
    # #1541: packs merge without a law gate and are what adopters install.
    # #1540 (5d5440f4) narrowed arch.no_raw_sql_in_routes's pattern.
    fake = _GitHub()
    fake.files[12] = [_PACK]
    fake.contents[(_PACK, LIVE)] = _raw_sql_pack(_SQL + "(FROM|INTO|TABLE|WHERE|SET)")
    fake.contents[(_PACK, M3)] = _raw_sql_pack(
        _SQL + r"\b(FROM|INTO|TABLE|WHERE|SET)\b"
    )
    proposal = await _build(fake)
    assert proposal is not None
    assert [w.category for w in proposal.weakened] == ["check_changed"]
    assert "arch.no_raw_sql_in_routes: check changed" in proposal.body()


async def test_a_pack_rule_lowered_removed_or_excluded_is_listed() -> None:
    live = b"""rules:
  - {id: p.a, enforcement: blocking}
  - {id: p.b, enforcement: reporting}
enforcement_mappings:
  p.a: {engine: regex_gate, scope: {applies_to: ["src/**"], excludes: []}}
  p.b: {engine: regex_gate, scope: {applies_to: ["src/**"]}}
"""
    candidate = b"""rules:
  - {id: p.a, enforcement: reporting}
enforcement_mappings:
  p.a: {engine: regex_gate, scope: {applies_to: ["src/**"], excludes: ["src/x.py"]}}
"""
    fake = _GitHub()
    fake.files[12] = ["src/shared/_packs/p.yaml"]
    fake.contents[("src/shared/_packs/p.yaml", LIVE)] = live
    fake.contents[("src/shared/_packs/p.yaml", M3)] = candidate
    proposal = await _build(fake)
    assert proposal is not None
    assert sorted(w.category for w in proposal.weakened) == [
        "enforcement_changed",
        "exclude_added",
        "mapping_removed",
        "rule_removed",
    ]
    # Strengthening the same pack lists nothing.
    fake.contents[("src/shared/_packs/p.yaml", LIVE)] = candidate
    fake.contents[("src/shared/_packs/p.yaml", M3)] = live
    proposal = await _build(fake)
    assert proposal is not None
    assert proposal.weakened == []


def _renamed(old: str, new: str) -> dict:
    return {"filename": new, "previous_filename": old, "status": "renamed"}


async def test_a_pack_renamed_and_weakened_in_one_change_is_listed() -> None:
    # #1545: GitHub lists a rename under the new name; at live the pack is
    # under the old one. Read there, the lowered rule shows.
    old, new = "src/shared/_packs/p.yaml", "src/shared/_packs/p2.yaml"
    fake = _GitHub()
    fake.files[12] = [_renamed(old, new)]
    fake.contents[(old, LIVE)] = b"rules:\n  - {id: p.a, enforcement: blocking}\n"
    fake.contents[(new, M3)] = b"rules:\n  - {id: p.a, enforcement: reporting}\n"
    proposal = await _build(fake)
    assert proposal is not None
    assert [(w.category, w.path) for w in proposal.weakened] == [
        ("enforcement_changed", new)
    ]
    assert "## Rules this promotion weakens or exempts code from" in proposal.body()
    assert [c.files for c in proposal.changes if c.number == 12] == [[new]]


async def test_a_law_file_renamed_and_weakened_in_one_change_is_listed() -> None:
    old, new = ".intent/rules/a.json", ".intent/rules/b.json"
    fake = _GitHub()
    fake.files[12] = [_renamed(old, new)]
    fake.contents[(old, LIVE)] = _rules("blocking")
    fake.contents[(new, M3)] = _rules("reporting")
    proposal = await _build(fake)
    assert proposal is not None
    assert "rule x.rule: blocking -> reporting (WEAKENING)" in proposal.body()


async def test_a_file_renamed_twice_is_read_at_live_under_its_first_name() -> None:
    a, b, c = (f"src/shared/_packs/{n}.yaml" for n in "abc")
    fake = _GitHub()
    fake.files[12] = [_renamed(a, b)]
    fake.files[13] = [_renamed(b, c)]
    fake.contents[(a, LIVE)] = b"rules:\n  - {id: p.a, enforcement: blocking}\n"
    fake.contents[(c, M3)] = b"rules:\n  - {id: p.a, enforcement: advisory}\n"
    proposal = await _build(fake)
    assert proposal is not None
    assert [w.path for w in proposal.weakened] == [c]
