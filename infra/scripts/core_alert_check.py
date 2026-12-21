#!/usr/bin/env python3
"""Tell the governor when the deploy pipeline is failing (review finding F4).

core-pipeline catches its errors and writes them to its status file; the
issue it opens itself goes out with the governor's own token, and GitHub
sends no email for one's own issue. This check runs every 15 minutes from
core-claude's crontab, as core-claude-bot (the gh login on the closed
credential list), and keeps exactly one open issue per problem, mentioning
the governor so GitHub emails them:

- ``pipeline-error``: the last tick failed (status ``state`` is ``error``);
- ``pipeline-stalled``: no tick wrote the status for STALL_AFTER, or the
  status file cannot be read;
- ``promotion-failed-<sha12>``: the last promotion did not go live;
- ``test-gen-undelivered``: core/test-gen has been ahead of main for more
  than TEST_GEN_AFTER with no open pull request from it (#1252: the 06:00
  job opens that pull request; this says when it did not);
- ``test-gen-check-failed``: that check itself could not run (any GitHub
  failure but a 404 from compare, which means there is no core/test-gen).
- ``private-name-<issue|comment|review-comment>-<id>``: an issue or pull
  request (title and body), an issue comment or a review comment on REPO,
  changed in the last PRIVATE_LOOKBACK, holds a name from the private
  library. The scan uses the private-names hook's configuration and
  enforcer (infra/claude-hooks/core-private-names.py), here on this host,
  so the list is never published; it covers every author and every route
  (a cloud session, the GitHub App, the web), which the hook cannot. It
  alerts, it does not block: the text is public until it is deleted. The
  alert names the item, never the name; it closes when the item is
  deleted or no longer holds the name. Review summaries are not scanned.
- ``private-names-check-failed``: that scan could not run.

An issue already open for a problem is left as it is (no new issue, no new
comment); when the problem is gone it gets a "cleared" comment and is
closed. The gh login is checked by a real call before anything relies on it.

    crontab: */15 * * * * live=$(basename "$(readlink -f /opt/core/current)") && git -C /opt/dev/CORE show "$live:infra/scripts/core_alert_check.py" | python3 -I - >> "$HOME/.cache/core-alert-check.log" 2>&1

``--test`` opens one test alert, to prove the email arrives; the next run
without ``--test`` closes it.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = "DariuszNewecki/CORE"
GOVERNOR = "DariuszNewecki"
STATUS = Path("/var/lib/core-pipeline/status.json")
STALL_AFTER = dt.timedelta(minutes=15)
PREFIX = "[alert] "
TEST_GEN_AFTER = dt.timedelta(hours=24)
PRIVATE_LOOKBACK = dt.timedelta(days=2)
PRIVATE_KEY = "private-name-"
PRIVATE_CONF = "/opt/core/law/private-names/private-names.conf"
PRIVATE_PYTHON = "/opt/core/current/venv/bin/python"
# (alert key kind, list endpoint, single-item endpoint)
_PUBLIC_TEXTS = (
    ("issue", "issues?state=all&", "issues/{}"),
    ("comment", "issues/comments?", "issues/comments/{}"),
    ("review-comment", "pulls/comments?", "pulls/comments/{}"),
)


def problems(status: dict | None, now: dt.datetime) -> dict[str, str]:
    """{key: plain-words text} for each problem *status* shows at *now*."""
    if status is None:
        return {"pipeline-stalled": "core-pipeline's status file cannot be read."}
    found: dict[str, str] = {}
    at = status.get("at")
    try:
        age = now - dt.datetime.fromisoformat(str(at))
    except ValueError:
        age = None
    if age is None or age > STALL_AFTER:
        found["pipeline-stalled"] = (
            f"core-pipeline has not written its status since {at}: "
            "the timer or the runner is not running."
        )
    if status.get("state") == "error":
        found["pipeline-error"] = (
            f"core-pipeline's last run failed: {status.get('error', 'no detail')}"
        )
    last = status.get("last") or {}
    if last.get("result") == "failed" and last.get("sha"):
        sha = str(last["sha"])
        found[f"promotion-failed-{sha[:12]}"] = (
            f"Promotion #{last.get('promotion')} of {sha[:12]} did not go live: "
            f"{last.get('what')}. Details: {last.get('issue') or 'the deploy log'}."
        )
    return found


def test_gen_problem(
    ahead: int, oldest: str | None, open_prs: int, now: dt.datetime
) -> dict[str, str]:
    """The ``test-gen-undelivered`` problem, or none: *ahead* commits on
    core/test-gen not on main, the oldest committed at *oldest*."""
    if ahead <= 0 or open_prs > 0 or not oldest:
        return {}
    try:
        since = dt.datetime.fromisoformat(oldest.replace("Z", "+00:00"))
    except ValueError:
        return {}
    if now - since <= TEST_GEN_AFTER:
        return {}
    return {
        "test-gen-undelivered": (
            f"{ahead} generated test commit(s) on core/test-gen have waited since "
            f"{oldest} with no pull request into main (#1252)."
        )
    }


def _test_gen(now: dt.datetime, gh=None) -> dict[str, str]:
    """test_gen_problem from GitHub. Only a 404 from compare means there is
    no core/test-gen branch (nothing waits); any other failure is the
    problem ``test-gen-check-failed``, so a broken check never reads as
    "nothing waits"."""
    gh = gh or _gh
    try:
        compare = json.loads(gh("api", f"repos/{REPO}/compare/main...core/test-gen"))
    except subprocess.CalledProcessError as exc:
        if "HTTP 404" in str(exc.stderr or ""):
            return {}
        return _check_failed("compare", exc)
    except ValueError as exc:
        return _check_failed("compare", exc)
    try:
        commits = compare.get("commits") or []
        oldest = commits[0]["commit"]["committer"]["date"] if commits else None
        ahead = int(compare.get("ahead_by") or 0)
        open_prs = int(
            gh(
                "pr",
                "list",
                "--repo",
                REPO,
                "--head",
                "core/test-gen",
                "--state",
                "open",
                "--json",
                "number",
                "--jq",
                "length",
            ).strip()
            or 0
        )
    except (subprocess.CalledProcessError, ValueError, KeyError, TypeError) as exc:
        return _check_failed("pr list", exc)
    return test_gen_problem(ahead, oldest, open_prs, now)


def _check_failed(step: str, exc: Exception) -> dict[str, str]:
    detail = getattr(exc, "stderr", None) or str(exc)
    return {
        "test-gen-check-failed": (
            f"The core/test-gen delivery check could not run ({step}): "
            f"{str(detail).strip()[:300]} (#1252)."
        )
    }


def _item(kind: str, raw: dict) -> tuple[str, str]:
    """(alert key, plain-words text) for a GitHub issue, PR or comment."""
    url = raw.get("html_url", "")
    if kind == "issue":
        what = "Pull request" if raw.get("pull_request") else "Issue"
        key, label = f"{PRIVATE_KEY}issue-{raw['number']}", f"{what} #{raw['number']}"
    else:
        key, label = f"{PRIVATE_KEY}{kind}-{raw['id']}", f"A {kind.replace('-', ' ')}"
    return key, (
        f"{label} holds a name from the private library: {url} . Delete it and "
        "post it again without the name (ADR-116: delete and repost, never edit)."
    )


def _text_of(raw: dict) -> str:
    return f"{raw.get('title') or ''}\n{raw.get('body') or ''}"


def private_name_problems(
    open_alerts: dict[str, int], now: dt.datetime, gh=None, check=None
) -> dict[str, str]:
    """{key: text} for each public text on REPO that holds a private name:
    what changed in PRIVATE_LOOKBACK, plus every item an open alert names
    (so an alert closes only when its item is gone or clean, never because
    it aged out). A failure is the problem ``private-names-check-failed``,
    never "clean"; an alert whose item cannot be fetched stays open."""
    gh = gh or _gh
    check = check or _private_hits
    since = (now - PRIVATE_LOOKBACK).strftime("%Y-%m-%dT%H:%M:%SZ")
    texts: dict[str, str] = {}
    alerts: dict[str, str] = {}
    try:
        for kind, listing, _single in _PUBLIC_TEXTS:
            out = gh(
                "api",
                "--paginate",
                f"repos/{REPO}/{listing}since={since}&per_page=100",
                "--jq",
                ".[]",
            )
            for line in filter(None, out.splitlines()):
                raw = json.loads(line)
                key, alerts[key] = _item(kind, raw)
                texts[key] = _text_of(raw)
    except (subprocess.CalledProcessError, ValueError, KeyError, TypeError) as exc:
        return _private_failed("listing", exc) | _keep_open(open_alerts)
    kept: dict[str, str] = {}
    for key in open_alerts:
        if not key.startswith(PRIVATE_KEY) or key in texts:
            continue
        kind, _, ident = key[len(PRIVATE_KEY) :].rpartition("-")
        single = dict((k, one) for k, _l, one in _PUBLIC_TEXTS).get(kind)
        if not single:
            continue
        try:
            raw = json.loads(gh("api", f"repos/{REPO}/{single.format(ident)}"))
        except subprocess.CalledProcessError as exc:
            if not any(f"HTTP {c}" in str(exc.stderr or "") for c in (404, 410)):
                kept[key] = "could not be fetched; kept open"
            continue
        except ValueError:
            kept[key] = "could not be read; kept open"
            continue
        _key, alerts[key] = _item(kind, raw)
        texts[key] = _text_of(raw)
    try:
        hit = check(texts)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        return _private_failed("enforcer", exc) | _keep_open(open_alerts)
    return kept | {key: alerts[key] for key in hit}


def _keep_open(open_alerts: dict[str, int]) -> dict[str, str]:
    """The open private-name alerts, kept as they are: a scan that failed
    proves nothing was deleted."""
    return {k: "kept open" for k in open_alerts if k.startswith(PRIVATE_KEY)}


def _private_failed(step: str, exc: Exception) -> dict[str, str]:
    detail = getattr(exc, "stderr", None) or str(exc)
    return {
        "private-names-check-failed": (
            f"The scan of public issue and pull request text for private names "
            f"could not run ({step}): {str(detail).strip()[:300]}"
        )
    }


def _private_conf() -> dict[str, str]:
    path = Path(os.environ.get("CORE_PRIVATE_NAMES_CONF") or PRIVATE_CONF)
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            out[key.strip()] = os.path.expanduser(value.strip())
    missing = [k for k in ("CHECKOUT", "LIBRARY") if not out.get(k)]
    if missing:
        raise RuntimeError(f"{path} lacks {', '.join(missing)}")
    return out


def _private_hits(texts: dict[str, str]) -> set[str]:
    """The keys of *texts* that hold a private name, by the hook's enforcer
    (scripts/private_names.py as merged on its repository's origin/main)."""
    if not texts:
        return set()
    conf = _private_conf()
    script = subprocess.run(
        ["git", "-C", conf["CHECKOUT"], "show", "origin/main:scripts/private_names.py"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    env = {**os.environ, "PROCGOV_PRIVATE_LIBRARY": conf["LIBRARY"]}
    if conf.get("NAMES"):
        env["PROCGOV_PRIVATE_NAMES"] = conf["NAMES"]
    with tempfile.TemporaryDirectory() as tmp:
        enforcer = Path(tmp, "private_names.py")
        enforcer.write_text(script, encoding="utf-8")
        files = {}
        for key, text in texts.items():
            files[key] = Path(tmp, f"{key}.txt")
            files[key].write_text(text, encoding="utf-8")
        result = subprocess.run(
            [
                os.environ.get("CORE_PRIVATE_NAMES_PYTHON", PRIVATE_PYTHON),
                "-I",
                str(enforcer),
                *map(str, files.values()),
            ],
            env=env,
            capture_output=True,
            text=True,
        )
    if result.returncode not in (0, 1) or "nothing to check" in result.stdout:
        raise RuntimeError((result.stderr or result.stdout).strip()[-300:])
    return {key for key, path in files.items() if f" in {path}\n" in result.stdout}


def _gh(*args: str) -> str:
    return subprocess.run(
        ["gh", *args], check=True, capture_output=True, text=True
    ).stdout


def _open_alerts() -> dict[str, int]:
    """{key: issue number} of the open alert issues core-claude-bot opened.
    Listed, not searched: the search index lags behind a new issue."""
    out = _gh(
        "issue",
        "list",
        "--repo",
        REPO,
        "--state",
        "open",
        "--author",
        "@me",
        "--json",
        "number,title",
        "--limit",
        "100",
    )
    alerts: dict[str, int] = {}
    for issue in json.loads(out):
        title = str(issue["title"])
        if title.startswith(PREFIX):
            alerts[title[len(PREFIX) :].split(":", 1)[0]] = int(issue["number"])
    return alerts


def reconcile(found: dict[str, str], open_alerts: dict[str, int], gh=_gh) -> list[str]:
    """Open an issue for each new problem, close the ones that cleared.
    Returns what was done, one line each."""
    done: list[str] = []
    for key, text in found.items():
        if key in open_alerts:
            continue
        gh(
            "issue",
            "create",
            "--repo",
            REPO,
            "--title",
            f"{PREFIX}{key}: {text[:80]}",
            "--body",
            f"@{GOVERNOR} {text}\n\nThis issue closes by itself when the "
            "problem is gone (infra/scripts/core_alert_check.py, review F4).",
        )
        done.append(f"opened {key}")
    for key, number in open_alerts.items():
        if key not in found:
            gh(
                "issue",
                "close",
                str(number),
                "--repo",
                REPO,
                "--comment",
                "Cleared: the problem is gone.",
            )
            done.append(f"closed {key} (#{number})")
    return done


def _status() -> dict | None:
    try:
        return json.loads(STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def main(argv: list[str]) -> int:
    now = dt.datetime.now(dt.UTC)
    if _gh("api", f"repos/{REPO}", "--jq", ".permissions.push").strip() != "true":
        print(f"{now:%FT%TZ} core-alert-check: the gh login cannot write to {REPO}")
        return 1
    open_alerts = _open_alerts()
    found = (
        problems(_status(), now)
        | _test_gen(now)
        | private_name_problems(open_alerts, now)
    )
    if "--test" in argv:
        found["test"] = "Test alert: if this reached your inbox, alerts work."
    for line in reconcile(found, open_alerts) or ["nothing to do"]:
        print(f"{now:%FT%TZ} core-alert-check: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
