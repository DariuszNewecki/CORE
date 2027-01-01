# CLAUDE.md — CORE

## Where work goes

New issues go in milestone Backlog; a release milestone (CORE 3.x) holds only work for
that release. New infrastructure (timers, crons, credentials, services) needs the
governor's yes first.

CORE is a Python runtime that audits a codebase against rules in `.intent/`, records
violations in PostgreSQL, proposes fixes, and logs the chain from finding to commit.

## Layout

```
src/api/     FastAPI routes; DB access only via api/dependencies.py
src/body/    atomic actions, services, workers (execution)
src/mind/    rule engines; read .intent/, no I/O or execution
src/will/    agents and autonomous orchestration
src/shared/  common substrate; must not import mind/body/will
src/cli/     Typer commands; Rich rendering only here
.intent/     rules and config the runtime reads (YAML/JSON)
.specs/      design history (ADRs, papers); reference, not instructions
```

## Facts (update when they change)

- PyPI: `core-runtime` 3.4.6 (2026-12-29; `core-admin record check` judges a plug-in's own
  record format, #1672; consumer: plug-ins that bring their own record format). MCP registry
  listing: `io.github.DariuszNewecki/core`. CI's released-engine pin (`RELEASED_ENGINE`) is 3.4.6.
- Latest proof run: 16 (2026-12-22, main fa8abb74; summary on #1609): full install on a
  clean Ubuntu machine, from the installer to an approved commit; passed. Runs 14 and 15
  found the faults it confirms fixed; run 13 (on 3.4.1 from PyPI, #1053) met the gate for
  the README paths. Next number: 17. The reports live with the cold-room session, which
  sets run numbers.
- Production-ready (docs/release.md): stays Beta until an independent person, not an AI
  agent, installs CORE from the README and uses it.
- Credentials: a closed list (governor 2026-10-23). No new token, no permission
  change, never asked of the governor. A job uses one of these and checks it at
  start, failing loudly if it does not work.
  - core-claude-bot gh login (core-claude; scopes repo, read:org, gist; without
    `workflow` on purpose, so it cannot push CI workflow files, ADR-180):
    pushes branches, opens PRs into main and turns on their auto-merge,
    creates `promote/<sha>` branches, opens or updates the promotion PR, and
    closes a superseded one and deletes its branch. After
    review finding F2: also opens the PR for CORE's generated tests. The 06:00
    job hands this login's token to `promote propose` as `CORE_GITHUB_TOKEN`.
    Every 15 minutes `infra/scripts/core_alert_check.py` opens and closes the
    `[alert]` issues that mention the governor (review F4); no new credential.
  - CORE's own token (CORE daemon): read as `CORE_GITHUB_TOKEN` from the
    environment, else the unit credential `github-token`
    (`delivery_branch.py`). Pushes CORE's branches; cannot open PRs (#1252).
    Same variable name as above, a different credential.
  - `/etc/core/pipeline-github-token` (core-runner): an issues-only token on
    the governor's own account (#1198); it opens the issue for a failed
    promotion, and every other pipeline read is unauthenticated. GitHub sends
    no email for one's own issue, so an alert meant to reach the governor is
    opened as core-claude-bot (#1201 was opened as the governor).
  - `/etc/core/pipeline-deploy-key` (core-runner): the write deploy key; moves
    `live`. Ruleset `live-writers` lets any write deploy key do so; this is
    the only one (governor counted, 2026-10-23), and it stays the only one.
  - Deliberately not on the list: the governor's own GitHub login, the
    built-in `GITHUB_TOKEN` of Actions jobs, and PyPI (Trusted Publishing, no
    stored token).

## Commands

```
make install                          # poetry install
poetry run pytest tests/path -q       # run the tests you touched
poetry run ruff check <files>         # lint what you touched
poetry run core-admin code audit --offline
poetry run core-admin law check-tree  # validate .intent/ and .specs/
```

## Rules that fail CI

- Every public `def`/`class` in `src/` has a `# ID: <uuid4>` comment above it
  (`hooks/check_symbol_ids.py`); private `_names` are exempt.
- Layer boundaries above; the full list is in `.intent/rules/`.
- `@atomic_action` functions return `ActionResult` and accept `**kwargs`.
- `from __future__ import annotations` in every file; log via `shared.logger.getLogger`.

## Working here

- Ask before editing `.intent/` or `.specs/`; such a change reaches main only with the
  governor's approval (ADR-180).
- Ask before running the full test suite, or anything touching the live DB or daemon.
- Change tests together with the code they cover.
- Stage files by name; don't commit other people's uncommitted work.
- Temporary files go in `var/tmp/`.
- A host command for the governor names its account: `docs/recovery.md`, "Which account for
  which task".

## Working rules

- Fixes on a branch that touch only `src/`, `tests/` or `infra/` scripts:
  do them and report afterwards. A fix needs no permission;
  new infrastructure (timers, crons, credentials, services) is not a fix and
  needs the governor's yes first.
- Everything the governor must act on goes in one list: at most once a day, at most 3 items.
- Never push while CI is red.
- Main is integration and not live (ADR-171 promotion flow, ruleset switched
  2026-10-18): core-claude's PRs merge themselves when the required checks are
  green, except a PR that touches a path in `.github/CODEOWNERS` (the law, CI,
  this file, the assistant's hooks, the law setup): that one also needs the
  governor's approval of its last commit (ADR-180). The governor approves those
  PRs and the daily promotion PR (a main SHA fast-forwarded to `live`), no other
  PR; only an approved promotion runs live. Never tell the governor that any
  other PR waits for their merge or approval.
- Keep a change to a CODEOWNERS path in its own PR, so ordinary code does not wait for it.
- When main has green merges that are not live, open or update the promotion PR
  (`promote/<sha>` → `live`) with `core-admin promote propose`'s summary, as
  core-claude-bot: at most once a day, plus urgent ones on the governor's request.
- Never wait for CI in the foreground. After opening a PR, turn on auto-merge
  (`gh pr merge --auto --merge`), watch CI in the background, take the next task.
  Report a PR only when its CI goes red.
- Record decisions in the commit message, not in new documents.
- Every fix names its cause and says whether it removed it (commit message: "Cause: …;
  removed" or "Cause: …; guarded only, #<issue>"). A fix that only guards (adds a copy,
  an exception, a sync test, a fallback, more slack) opens an issue for the cause in the
  same PR, labelled `unfinished-fix` (governor 2026-11-01, #1381).
- Reports: outcome first, at most 5 lines, no narration.
- Never ask the governor to approve law or CLAUDE.md text in chat: open the PR;
  the governor's approval of that PR lets it into main, and the approved promotion
  that carries it makes it live (ADR-180).
- Never ask whether to proceed with work the governor asked for, or whether to push
  your own branch: run the offline audit, push, open the PR. Fix red CI before reporting.
- Branch work happens in a worktree under `var/tmp/wt-*`. Read-only git, `gh` and
  `core-admin` status queries need no permission.
- The governor decides only: design and policy choices, pushes or releases outside a PR,
  credentials, live-database writes, and stopping running processes.
- A release is a patch bump by default (X.Y.Z -> X.Y.Z+1, `scripts/release_pins.py
  --bump`); minor or major only when the governor explicitly asks (governor 2026-12-21;
  docs/release.md "Which version"). A release needs a named consumer: a proof run, or a
  user who needs the fix.
  The release request names that consumer and lists every change since the last release.
  The governor's "go" is the approval.

## What we measure (governor 2026-10-18)
Every task and PR serves at least one of these; say which in the PR's first line after any "Host change:".
1. Features vs gap fixes
2. Infra issues closed
3. Tests written autonomously by CORE
4. Bugs fixed
5. Progress to CORE goals
6. Maturity
7. Robustness
8. Product vs factory time: prefer product work
9. Incidents: log every one, and anything needing manual hands
10. Ceremony: a control that does not block, undo, or alert is removed, not added
