"""core_alert_check.py: one issue per pipeline problem (review finding F4)."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import subprocess
from pathlib import Path


_PATH = Path(__file__).resolve().parents[2] / "infra/scripts/core_alert_check.py"
_SPEC = importlib.util.spec_from_file_location("core_alert_check", _PATH)
assert _SPEC and _SPEC.loader
ac = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ac)

NOW = dt.datetime(2026, 10, 23, 12, 0, tzinfo=dt.UTC)
SHA = "a" * 40


def _status(**fields) -> dict:
    return {
        "at": (NOW - dt.timedelta(minutes=2)).isoformat(),
        "state": "idle",
        **fields,
    }


def test_a_healthy_pipeline_has_no_problem() -> None:
    assert ac.problems(_status(last={"result": "live", "sha": SHA}), NOW) == {}


def test_each_failure_is_its_own_problem() -> None:
    found = ac.problems(
        _status(
            state="error",
            error="HTTP 403",
            last={
                "result": "failed",
                "sha": SHA,
                "promotion": 1254,
                "what": "CI is red",
            },
        ),
        NOW,
    )
    assert set(found) == {"pipeline-error", f"promotion-failed-{SHA[:12]}"}
    assert "HTTP 403" in found["pipeline-error"]
    assert "#1254" in found[f"promotion-failed-{SHA[:12]}"]


def test_a_status_not_written_for_15_minutes_is_a_stall() -> None:
    old = _status(at=(NOW - dt.timedelta(minutes=16)).isoformat())
    assert set(ac.problems(old, NOW)) == {"pipeline-stalled"}
    assert set(ac.problems(None, NOW)) == {"pipeline-stalled"}
    assert set(ac.problems(_status(at="garbage"), NOW)) == {"pipeline-stalled"}


class _Gh:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        return ""


def test_a_new_problem_opens_one_issue_that_mentions_the_governor() -> None:
    gh = _Gh()
    done = ac.reconcile({"pipeline-error": "it failed"}, {}, gh)
    assert done == ["opened pipeline-error"]
    (call,) = gh.calls
    assert call[:2] == ("issue", "create")
    assert call[call.index("--title") + 1].startswith("[alert] pipeline-error: ")
    assert call[call.index("--body") + 1].startswith(f"@{ac.GOVERNOR} ")


def test_an_open_problem_is_not_raised_again() -> None:
    # The dedupe: every 15 minutes, the same problem, still one issue.
    gh = _Gh()
    assert (
        ac.reconcile({"pipeline-error": "it failed"}, {"pipeline-error": 7}, gh) == []
    )
    assert gh.calls == []


def test_a_cleared_problem_closes_its_issue() -> None:
    gh = _Gh()
    assert ac.reconcile({}, {"pipeline-stalled": 9}, gh) == [
        "closed pipeline-stalled (#9)"
    ]
    assert gh.calls[0][:3] == ("issue", "close", "9")


# -- #1252: generated tests that never got their pull request -------------------

OLD = (NOW - dt.timedelta(hours=25)).isoformat()
RECENT = (NOW - dt.timedelta(hours=2)).isoformat()


def test_test_gen_ahead_for_a_day_without_a_pr_is_a_problem() -> None:
    found = ac.test_gen_problem(3, OLD, 0, NOW)
    assert set(found) == {"test-gen-undelivered"}
    assert "3 generated test commit(s)" in found["test-gen-undelivered"]


def test_test_gen_is_not_a_problem_otherwise() -> None:
    assert ac.test_gen_problem(3, RECENT, 0, NOW) == {}  # under 24 h
    assert ac.test_gen_problem(3, OLD, 1, NOW) == {}  # a PR is open
    assert ac.test_gen_problem(0, OLD, 0, NOW) == {}  # nothing ahead
    assert ac.test_gen_problem(3, None, 0, NOW) == {}


def test_the_test_gen_alert_dedupes_and_closes_like_the_others() -> None:
    gh = _Gh()
    found = ac.test_gen_problem(3, OLD, 0, NOW)
    assert ac.reconcile(found, {"test-gen-undelivered": 11}, gh) == []
    assert ac.reconcile({}, {"test-gen-undelivered": 11}, gh) == [
        "closed test-gen-undelivered (#11)"
    ]


def _fake_gh(compare=None, prs="0", compare_err=None, prs_err=None):
    def gh(*args: str) -> str:
        if args[0] == "api":
            if compare_err:
                raise subprocess.CalledProcessError(1, "gh", stderr=compare_err)
            return json.dumps(compare)
        if prs_err:
            raise subprocess.CalledProcessError(1, "gh", stderr=prs_err)
        return prs

    return gh


def test_a_404_from_compare_means_no_test_branch() -> None:
    gh = _fake_gh(compare_err="gh: Not Found (HTTP 404)")
    assert ac._test_gen(NOW, gh) == {}


def test_any_other_compare_failure_is_a_problem() -> None:
    gh = _fake_gh(compare_err="gh: Bad credentials (HTTP 401)")
    found = ac._test_gen(NOW, gh)
    assert set(found) == {"test-gen-check-failed"}
    assert "HTTP 401" in found["test-gen-check-failed"]


def test_a_pr_list_failure_is_a_problem() -> None:
    compare = {"ahead_by": 1, "commits": [{"commit": {"committer": {"date": OLD}}}]}
    gh = _fake_gh(compare=compare, prs_err="error connecting to api.github.com")
    found = ac._test_gen(NOW, gh)
    assert set(found) == {"test-gen-check-failed"}
    assert "pr list" in found["test-gen-check-failed"]


def test_a_working_check_reports_through_test_gen_problem() -> None:
    compare = {"ahead_by": 2, "commits": [{"commit": {"committer": {"date": OLD}}}]}
    assert set(ac._test_gen(NOW, _fake_gh(compare=compare))) == {"test-gen-undelivered"}
    assert ac._test_gen(NOW, _fake_gh(compare=compare, prs="1")) == {}


def test_the_check_failed_alert_dedupes_and_closes_like_the_others() -> None:
    gh = _Gh()
    found = ac._test_gen(NOW, _fake_gh(compare_err="HTTP 502"))
    assert ac.reconcile(found, {"test-gen-check-failed": 12}, gh) == []
    assert ac.reconcile({}, {"test-gen-check-failed": 12}, gh) == [
        "closed test-gen-check-failed (#12)"
    ]


# -- private names in public issue and pull request text -------------------------

ISSUE = {"number": 1580, "title": "t", "body": "b", "html_url": "https://x/1580"}
COMMENT = {"id": 77, "body": "c", "html_url": "https://x/1580#c77"}


def _lists(issues=(), comments=(), reviews=(), single=None, single_err=None):
    """A fake gh: the three listings, and one item fetched by its endpoint."""

    def gh(*args: str) -> str:
        path = args[2] if args[1] == "--paginate" else args[1]
        if args[1] != "--paginate":
            if single_err:
                raise subprocess.CalledProcessError(1, "gh", stderr=single_err)
            return json.dumps(single)
        items = (
            reviews
            if "pulls/comments" in path
            else comments
            if "issues/comments" in path
            else issues
        )
        return "".join(json.dumps(i) + "\n" for i in items)

    return gh


def _hits(*bad: str):
    return lambda texts: {k for k in texts if any(b in texts[k] for b in bad)}


def test_a_private_name_in_an_issue_or_comment_is_a_problem_naming_the_item() -> None:
    gh = _lists(
        issues=[ISSUE, {**ISSUE, "number": 2, "body": "ok"}], comments=[COMMENT]
    )
    found = ac.private_name_problems({}, NOW, gh, _hits("b", "c"))
    assert set(found) == {"private-name-issue-1580", "private-name-comment-77"}
    assert "Issue #1580" in found["private-name-issue-1580"]
    assert "https://x/1580" in found["private-name-issue-1580"]


def test_the_enforcer_sees_title_and_body() -> None:
    seen = {}

    def check(texts):
        seen.update(texts)
        return set()

    ac.private_name_problems({}, NOW, _lists(issues=[ISSUE]), check)
    assert seen == {"private-name-issue-1580": "t\nb"}


def test_an_alert_whose_item_aged_out_is_rechecked_not_closed() -> None:
    gh = _lists(single=ISSUE)
    alerts = {"private-name-issue-1580": 9}
    assert set(ac.private_name_problems(alerts, NOW, gh, _hits("b"))) == set(alerts)
    assert ac.private_name_problems(alerts, NOW, gh, _hits("zzz")) == {}


def test_a_deleted_item_clears_its_alert_and_a_fetch_error_keeps_it() -> None:
    alerts = {"private-name-comment-77": 9}
    gone = _lists(single_err="gh: Not Found (HTTP 404)")
    assert ac.private_name_problems(alerts, NOW, gone, _hits("c")) == {}
    flaky = _lists(single_err="gh: HTTP 502")
    assert set(ac.private_name_problems(alerts, NOW, flaky, _hits("c"))) == set(alerts)


def test_a_failed_scan_is_a_problem_and_keeps_open_alerts() -> None:
    alerts = {"private-name-issue-1580": 9, "pipeline-error": 3}

    def broken(texts):
        raise RuntimeError("PROCGOV_PRIVATE_LIBRARY not set; nothing to check")

    found = ac.private_name_problems(alerts, NOW, _lists(issues=[ISSUE]), broken)
    assert set(found) == {"private-names-check-failed", "private-name-issue-1580"}

    def no_listing(*args):
        raise subprocess.CalledProcessError(1, "gh", stderr="HTTP 401")

    found = ac.private_name_problems(alerts, NOW, no_listing, _hits("b"))
    assert set(found) == {"private-names-check-failed", "private-name-issue-1580"}
