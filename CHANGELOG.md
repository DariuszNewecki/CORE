# Changelog

All notable changes to this project are documented in this file.

This project follows **Keep a Changelog** and **Semantic Versioning**, but with an explicit focus on **governance maturity and autonomy progression**, not just features.

---

## [Unreleased]

### Added

- **One list of everything that waits for you, through the API (#1580).** `GET /v1/waiting` lists findings, proposals, orders
  that ask for go or no, and promotions, the oldest first, each with the command or the link to act on it. When a source
  cannot be read, the list says so and is not `complete`. It also names what waits for you elsewhere.
  `core-admin runtime status` takes its numbers from this list, and now shows orders and promotions too.
- **The story of an order, through the API (#1580).** `GET /v1/orders` lists the newest orders. `GET /v1/orders/{run_id}` tells
  one from request to release: the order, the advice and your answer, the plan, the independent test, the result and its cost,
  the proposal, the commit, and whether the running release contains it. What is not there yet, what never happened and what
  CORE does not record read differently. Nothing is guessed. Both routes only read.
- **An order is proven by a test its author did not write (#1774).** Another AI call writes the test first, from the order
  alone, and CORE runs it on today's code before the change is paid for. The AI that writes the change knows that the test
  exists and never sees it. The proposal shows who wrote the test and the code, and in plain sentences what the test checks.
  If the order does not say enough for a test, it ends with a question for you. The strongest configured model writes the
  test; it needs a window of about 25,000 tokens or more.
- **Advice before an order is planned (#1751).** `core-admin dev refactor "..." --write` first shows facts CORE looked up (who
  uses the files the order names) and, apart from them, the opinion of an AI on the order. You type go or no; only go starts
  the order. This needs a terminal: without one the command stops before anything is spent.

### Fixed

- **A proposal that CORE is busy with no longer drops out of `GET /v1/proposals`.** The list skipped every proposal that
  another process held at that moment, without a word.
- **A missing test goes back to CORE's test writer when its tries were not used up (#1720).** Four files waited for you because of
  runs that failed before the AI was asked. And when the writer did try and gave up, the line in `core-admin runtime status`
  says so, with the number of tries and the last reason.
- **Deleted files leave CORE's file list and the search.** One clean-up of more than 100 files stopped the removal for good, and
  a search kept finding every file that was ever deleted. What git deleted is now removed, however many files it is; files that
  are missing without a deletion in git still stop the removal, and the message names them.
- **CORE sees a fault that comes back.** The sensor for this compared a field that no other sensor wrote, so it never found
  one. It now compares what the findings are about. It reports a fault that came back after its repair, and one that came back
  twice or more within a day, also when it was closed again in between. Its report says how much it looked at, and it says so
  when it could not look. A finding's rule is now always called `rule`, and the chain of a proposal shows the rule of each
  finding, which was empty before.
- **A style fault in an order's independent test no longer ends the order after the change is paid for (#1784).** The test is
  now put in shape and checked by ruff before it is used. What ruff can't fix safely goes back to the AI that wrote the test,
  for its one second try. If ruff can't run, the order ends and says so.
- **An item that waits for you closes when its own cause is gone.** Several faults on one path shared one item, so a solved one
  stayed as long as any other was there. Each now has its own. An installed CORE also no longer reports an exception in the
  rules as useless when it names a rule file that lies beside the code.
- **A prompt that does not fit the model is no longer cut in silence (#1762).** Ollama used its default window, dropped what did
  not fit, and reported no error. CORE now asks for the window it needs. If the model can't hold the prompt and the answer,
  nothing is sent, and CORE says how much is needed, how much the model has, and what to do. `llm-resources setup` and `check`
  say whether orders fit; an order checks it before its first AI call.
- **The planner and the author of an order get the rules that apply (#1734).** The planner used to get empty lines instead of
  rules. The author missed the architecture rules when a change touched one layer. If the rules can't be loaded, the order's
  record says so.
- **An order works in a normal terminal.** CORE starts ruff with its own Python instead of looking for it on `PATH`.
- **Search hits in the law are read where a service keeps the law (#1734).** They were reported as not readable when the law is
  kept beside the code. The planner's warning "Qdrant not available" now appears only when that is so.
- **The advice on an order is clearer.** A go without a reason says "no separate reason given", and the label "Problem:" is no
  longer doubled.

- **A submitted change is no longer refused because its test file also holds integration tests (#1688).** The check leaves
  those tests out on purpose; it now passes when every test that ran passed.

### Changed

- **CORE can use deepseek-flash.** It switches off that model's thinking, which would use up the room for the answer, and knows
  its price. `deepseek-chat` gets the same price, because DeepSeek now answers it with deepseek-flash. CORE counts the peak
  price, so a daily limit is reached sooner. One database migration (`20270101_deepseek_flash_rate`): run
  `core-admin database migrate --write` after upgrading.

- **CORE knows the price of claude-sonnet-5-5.** One database migration (`20261231_claude_sonnet_5_5_rate`): run
  `core-admin database migrate --write` after upgrading. Calls made before it stay without a price.

- **CORE records every try of a generated test (#1719).** `tries` in the proposal's record gives each try's number, result, the
  check that refused it, the reason, and the breaks made and noticed. A symbol that is refused in the end keeps them too.

- **CORE no longer closes an open finding because time passed (#1712).** The busy signal of the violation executor
  closes when a later cycle sees the whole queue and it fits; the crawler's safety stop closes when a later crawl completes
  without tripping its guard, or when the governor resolves it. The keys `delegate_finding_ttl_days` and
  `delegate_finding_subjects` in `operational_config.yaml` are gone; a file that still has them loads as before.

- **"Could not solve" is visible.** When CORE's tries on a finding ran out, `core-admin workers show` and the `/v1/lane`
  API say so, with what was tried and the last reason. The installer brings core-cli 2.1.6, which shows it in
  `core lane next`.

- **CORE's 18 system requirements are in the repository (#1709).** `.intent/requirements/CORE-REQUIREMENTS.md` replaces UR-01 to
  UR-08. They are law: CORE reads them from the law folder, and a project without that file gets "no requirements found". The SPECGAP check reads it, and reports "skipped" with the reason, never "ok", when the requirements or the phase
  mapping are missing or the mapping names an unknown number. A project whose `phase_responsibility.yaml` still names UR
  numbers gets that "skipped" until it takes the new file from the floor.

- **A test that CORE writes must prove itself (#1706).** After it passes, it is run on versions of the function that were
  broken on purpose, in the sandbox copy only. It is accepted when it notices at least two thirds of the breaks; otherwise
  the next try is told which ones it missed. The prompts now ask for the failures too. The two numbers are `test_proof` in
  `operational_config.yaml`; a project that has its own copy of that file must add them, or no generated test is accepted.

- **The unused action log is gone.** Nothing has written to it since the last code that did left. The setting
  `CORE_ACTION_LOG_PATH` no longer does anything; a project that still sets it starts as before.
- **The automatic test writer is shown what a function uses (#1698).** Its prompts now carry the import lines the
  function needs and the methods of the CORE classes behind them. The daily spending limit is unchanged.

- **CORE writes tests for `src/body/` too (#1698).** Left out is the code that changes the law, pushes, resets, commits,
  or is the sandbox itself: `test_coverage.yaml` names those paths.

### Fixed

- **The test writer is told how to call a protected action (#1718).** Such an action refuses a direct call. The prompt now shows
  the authorization that a test needs, with the id of the action. The guard is unchanged.

- **A failure before the AI was asked no longer uses up a symbol's try (#1720).** Such a test now waits: before it starts, CORE
  checks that the prompts want only what the running code gives, and that there is an AI client. Failures of this kind that
  are on record already do not count any more.

- **The violation executor's busy signal is recorded.** The database refused it, because it named no resolution mechanism,
  and only a log line remained.

- **`core-admin code clarity` and `core-admin code complexity` work again and refuse an answer that loses code (#1696).**
  Both ask the AI for the complete file, compare the answer with the original, and tell the AI on the next try what was
  wrong. An extracted helper now counts as simpler, and `code complexity` can split a file; before, it stopped at the
  first step.

- **Files are prepared for AI search by one piece of code.** The sync command and the background worker each had their
  own copy, and repairs reached only one of them. Now both split long test functions, skip empty files, and find law
  files that are kept beside the clone; before, `core-admin vectors rebuild --write` marked those law files as empty.

## [3.4.6] — 2026-12-29

Patch release for plug-ins that bring their own record format: `core-admin record check` now judges them. No database
migration.

### Added

- **`core-admin record check` judges any plug-in's record format (#1672).** A record catalog names the format it judges
  (`catalog.record_format`); a record in another format is refused with the reason (exit 3), never judged.
  `library-snapshot/1` works as before. The `record_catalogs` hook is now part of the promised plug-in contract, and
  `core-admin plugin check` covers it. Example in `examples/plugin-example/`; guide in "Write a CORE plug-in".
- **A record verdict says what produced it (#1672).** The JSON names the CORE version, the catalog (id, version, sha256)
  and each plug-in used (version, fingerprint). Fields are only added; the format stays `record-verdict/1`.

### Changed

- **`core-admin record check` stays in CORE at 4.0 (#1672, ADR-175 D4).** It is the general way to ask for a judgement by
  an installed record engine. This replaces the notice in 3.3.0 that it would leave. The four engines of ADR-178,
  with `publication_gate` and its catalog, and `core-admin grc gap-analysis` still leave.
- **CORE no longer reads the unused column `core.system_config.request_timeout_seconds` (#1390).** The column itself stays
  for now.
- **The test generator is told that settings come from the environment (#1668),** so its tests should no longer assume that
  a setting is empty. Not yet seen in a real run with a model.
- **CORE's own duplicate-code rule covers two more of its files (#1392).** Rules for other projects do not change.

### Fixed

- **A malformed `scope` could turn a failing record into a pass (#1672).** A `scope` given as text or as an object was
  read as a list of item ids, so findings outside it were dropped. It is now refused (exit 3). In a plug-in's own format,
  `scope`, `load_findings` and `pre_findings` have a special meaning only when the catalog says so.
- **Two record catalogs with the same id (#1672, ADR-177 D5):** the last one loaded won silently. CORE now refuses and
  names both engines.

## [3.4.5] — 2026-12-24

Patch release: CORE no longer lets you approve a submitted change that can no longer run. Consumers: everyone who runs
CORE with an assistant that submits changes. One database migration (`20261223_896_blackboard_subject_prefix_index`):
run `core-admin database migrate --write` after upgrading; writes to `core.blackboard_entries` wait while it builds an
index.

### Added

- **A proposal made from a goal carries the planner's reasons (#905).** CORE records why the planner chose its plan, also
  when the plan is refused. The proposal names the run that holds the reasons, and `GET /v1/proposals/{id}` returns them
  as `planner_reasons`. The installer brings core-cli 2.1.5, which prints them in `core proposals show` and `approve`.
  Tested with simulated plans only; not yet seen in a real run with a model.

### Changed

- **Looking up findings by the start of their subject uses an index (#896).** One database migration
  (`20261223_896_blackboard_subject_prefix_index`): it adds an index to `core.blackboard_entries`, and writes to that
  table wait while it is built.
- **`agent_role` is no longer used in CORE's own phase and stage files (#906).** Nothing read it. The schema still accepts
  it, so a project that has the field keeps validating.

### Fixed

- **A submitted change that another commit overtook is no longer approved in vain (#1648):** such a change runs only on the
  commit it was checked against. `core proposals approve` now refuses it with the reason. When the commit lands after the
  approval, `core proposals list` and `show` say that the change was not carried out, and what to do next. Nothing is
  rebased, submitted or approved again automatically. core-cli shows this from version 2.1.4.
- **A coverage priority that never had an effect is refused (#816).** The API accepted `priority: high` and ignored it; it
  now answers 422.
- **A required call in a return expression counts (#858).** The rule check that demands a call no longer reports a function
  that makes it in its `return`.
- **Workflow checks lost a branch that never ran (#869).** A rule that names the `alignment_verification` check, which could
  never report anything, now gets an error.
- **Paths under `.specs/` in the namespace manifest must exist (#1329).** The reference check used to skip them.

## [3.4.4] — 2026-12-23

Patch release: the audit now tells you when a change loosens your rules, and CORE tells you when its work is paused.
Consumers: everyone who runs the GitHub Action on pull requests, everyone who runs CORE from a clone, and the movie
"The AI changes the rules". No database migration.

### Added

- **The audit lists the rules a change loosens (#1640):** `core-admin code audit --offline --base <branch, tag or commit>`
  compares `.intent/` with that version and lists every rule removed, lowered, narrowed or given a new exclusion, in
  every output format. On a pull request the GitHub Action does this by itself: a warning per rule, and the list in the
  job summary. It is information for a person: the verdict and the exit code stay the same. When nothing was loosened it
  says "none"; when the base cannot be read it says "not compared" and why.

### Changed

- **`law apply` and the promotion summary also list a changed check** in the repository's own enforcement mappings (a
  length limit raised from 400 to 4000), as "may narrow what it finds". A rule or mapping moved to another file is no
  longer listed as removed.

### Fixed

- **Paused work no longer looks like working:** after a change to CORE's own `src/`, also one CORE committed itself, the
  background work does nothing more until you restart it, and approved proposals wait (ADR-030, unchanged). Only the log
  said so. `make daemon-status` and `core proposals approve` (core-cli 2.1.3) now say that work is paused, why, and the
  command to resume. The guide explains it. The installer brings core-cli 2.1.3; on an
  existing install: `pip install --upgrade core-cli`.

## [3.4.3] — 2026-12-23

Patch release: a normal full install now finds violations by itself, and the repairs it makes without a person change
only the lines they are for. Consumers: everyone who follows the full install guide (on 3.4.2 these repairs can damage
files, and the approval screen can leave out part of a change). No database migration.

### Changed

- **A normal install finds violations by itself (#1632):** `make daemon-start` and `start.sh` now also start the audit
  sensors, all in one extra process (`core-admin daemon start --sensors`). CORE then repairs what the rules call safe
  and commits it to your branch without asking. `daemon-stop`, `daemon-status` and `stop.sh` cover the new process.
  After a `--bare` install, re-run the installer to get the new `start.sh` and `stop.sh`.
- **`fix.logging` waits for your approval (#1631):** it is now rated `moderate`, also in the law a new project starts
  with. The repair damaged files; the rating can go back to `safe` once the rewritten repair has proven itself.
- **The installer brings core-cli 2.1.2:** `core proposals show` and `approve` print a proposal exactly as it is. Before,
  text in square brackets disappeared (`text[room]` was shown as `text`), so you saw another change than the one you
  approved. Upgrade before you approve: `pip install --upgrade core-cli`. New since 2.1.0: `core proposals reject
  --not-a-problem` says the finding itself is wrong; CORE then stops reporting that rule on that file (#920).
- **One copy of the GRC catalogs:** the root folder `grc-catalogs/` is gone; the repository and the installed package
  both read `src/shared/_grc_catalogs/`. A `grc-catalogs/` folder in your own repository is no longer read: add catalogs
  as a plug-in. The licence-gated text for `core-admin grc ingest` now goes in `var/grc-internal/`.

### Fixed

- **Without a model, test proposals no longer block other work (#1633):** CORE queued hundreds of tests that could only
  fail, and repairs waited behind them. It now proposes none until a model is configured; tests already queued wait.
- **Repairs that run without a person change only the lines they are for:** `fix.headers` no longer writes IDs into
  docstrings and strings, and leaves a file with a shebang alone. `fix.ids` now works on files with such text and
  keeps line endings. `fix.format` only formats: it used to delete unused imports, assignments and comments too. For
  those, run `ruff check --fix` yourself.
- **`fix.logging` changes only the call it repairs (#1631):** it rewrote the whole file, which deleted comments and
  gave functions new `# ID:` values, and a print with several arguments became a log call that fails. Comments, IDs and
  formatting now stay, and the log shows the text the print showed. Calls it cannot convert safely are left for a person.

## [3.4.2] — 2026-12-23

Patch release: on a normal full install, an assistant's change can now go all the way from check to approved commit.
Consumers: everyone who follows the full install guide (3.4.1 cannot approve a proposal or onboard a repository
there); proven on a clean Ubuntu machine by proof run 16. No database migration.

### Fixed

- **A normal full install can approve proposals and onboard a repository (#1609):** since 2.14.3 both answered 403,
  because only a server with separate accounts had a governor. `install-core.sh` now starts the API with its Unix
  socket and asks once, with one sudo step, to name you as the owner in root-owned `/etc/core/principals.yaml`
  (`mode: solo`). Say no and the rest still installs, with approvals off. Existing installations: stop the API
  (`make stop`, or `./stop.sh`) and re-run the installer. No database migration.
- **A normal full install can take an assistant's change from check to commit (#1609):** `validate_change` always
  failed there, because the full audit counted only from the separate sandbox service. In solo mode, set only by
  root-owned `/etc/core/principals.yaml`, a check that ran under the owner's account now counts, and the check run,
  the proposal and `core proposals show` say so. Hosts with separate accounts still need the service.
- **An assistant's change reaches the governor again (#1609):** since 2.15.0 the run that precedes approval refused
  every `assisted.apply_diff`, so each submitted change was rejected on any host. It now checks that the patch still
  applies, and writes nothing.
- **One `.mcp.json` for every host (#1609):** the committed file named the server's socket, so its tools failed on a
  normal install. `core-admin mcp run` now finds CORE's socket itself; `CORE_API_URL` still wins.
- **`make daemon-start` starts working workers (#1609):** it bypassed the command systemd uses, so every worker only
  logged "Session factory not set". It now runs `core-admin daemon start`,
  reports success only once the workers run, and otherwise shows why. Starting it twice no longer loses the PID file.
- **Approved changes are carried out on a normal install (#1609):** the worker that tries, applies and commits
  proposals needs its own process, and only a server with systemd units started it. `make daemon-start` and `start.sh`
  now start it too, `make daemon-stop` and `stop.sh` stop it, and starting fails, with the reason, when either process
  does not start. After a `--bare` install, re-run the installer to get the new `start.sh` and `stop.sh`.
- **Your approved changes go first (#1609):** the queue took the newest approved proposal first. Proposals the governor
  approved now go ahead of automatically approved ones, the oldest first within each group. Tests that wait for the
  next day's money limit no longer hold up other automatic work.
- **A daemon without a database ends (#1609):** it used to keep running and only log errors. It now waits up to 60
  seconds for the database, then exits 1 and says so; systemd starts it again until the database is back.
- **Quickstart installs on Ubuntu (#1609):** it used a bare `pip install`, which Ubuntu refuses. It now installs CORE
  from its checkout, as getting-started does.
- **Texts that no longer matched CORE (#1610):** messages after onboarding name `core project scout` (there is no
  `core-admin project scout`); the pre-commit page and the starter example pin the current release, and the release
  script keeps them there.
- **Supported system stated (#1610):** the full runtime is Linux only, tested on Ubuntu. The README and the
  requirements table say so, `install-core.sh` stops on any other system before it changes anything, and the package
  no longer claims macOS, which was never tested.

- **Commands that only call the API (#1599):** they no longer stop with "QDRANT_URL is not configured" on an account
  without database or Qdrant settings.
- **Coherence report shows the whole candidate (#1600):** each one not reviewed yet is printed with its documents, claim
  and rationale, instead of the first 80 characters. The help of `coherence seed` no longer names an internal
  decision (#1595).
- **Findings that clear themselves (#1607):** a "missing test" finding handed to the governor closes once the source has
  a test or is gone.

### Added

- **Coherence check takes a second look (#1571):** it reads the full texts behind each suspicion and says whether it
  looks false, looks real (with a suggested fix) or cannot be settled. Quotes are checked against the files. It is
  advice: nothing is dismissed or changed without the governor. No database migration.

### Changed

- **Rejecting a proposal says what was wrong (#920):** `POST /v1/proposals/{id}/reject` takes an optional
  `disposition`. `fix_wrong`, the default, gives the findings to the governor with the reason, and CORE does not propose
  the same fix again; `finding_wrong` stops reporting that rule on that file, and can be undone. Existing callers keep
  working.
- **Catalog that names a missing engine (ADR-174 D8):** in 4.0 it will still load, and its rules for that engine
  give the engine-missing finding, as ADR-178 D4 says. The warning no longer announces a refusal.
- **What CORE is (ADR-175):** CORE runs modules, and modules judge things against written rules. The modules that
  check code come with it; any other module plugs in. The texts said "CORE audits code, and only code". No behaviour
  changes.

## [3.4.1] — 2026-12-21

Patch release: one fix. Consumers: pipx and uvx installs (the README's second install path, and the MCP registry
listing, which starts CORE with `uvx`), CI's released-engine audit, and proof run 11. No database migration.

### Fixed

- **Dead-code check on pipx, uvx and un-activated venvs (#1591):** 3.4.0 installed vulture but called it by name
  from `PATH`, so `purity.no_dead_code` failed with "No such file or directory: 'vulture'" when the venv was not
  activated. vulture now runs through the engine's own interpreter (`python -m vulture`).

## [3.4.0] — 2026-12-21

Minor release: CORE in the MCP registry, the dead-code rule able to run on the released engine, and every fix
since 3.3.0. Consumers: proof run 11 (the README new-project path, installed from PyPI) and the MCP registry
listing (#1548). No database migration.

### Added

- **MCP registry listing (#1548):** `server.json`, and `core-runtime` as a second name for the `core-admin` CLI, so
  `uvx core-runtime mcp run` starts CORE's MCP server; the PyPI README carries the `mcp-name` line the registry
  checks.
- **`core-admin runtime models` (#1565):** shows which model each role calls.
- **Rule `architecture.api.contract_current` (#1576):** the committed OpenAPI document is the public contract.
  Reporting and unmapped until the released-engine pin is 3.4.0 (#1575).
- **Autonomous test generation covers `src/shared/` (#1553).**
- **Alert job (#1582):** public issue and PR text is checked against a configured list of names that must not
  appear in it.

### Changed

- **vulture is a runtime dependency (#1585):** `purity.no_dead_code` runs vulture; it was a dev-only dependency,
  so an installed CORE could not evaluate the rule.
- **Dead-code baseline (#1583):** each entry has a symbol, a reason and an end date; the dead code it listed is
  deleted (#1579, #1583, #1584). The rule stays reporting in this release.
- **Promotion summary (#1505, #1508, #1544, #1554):** lists every rule a promotion weakens, bundled packs
  included, and new exemptions on all three routes; reads a renamed file at `live` under its old path.
  `promote propose` refuses to run without `DATABASE_URL` (#1524).
- **Audit output (#1538):** a summary row names each kind of finding.
- **CLI help (#1523):** no internal references in any command's or option's help.
- **Faster CLI start (#1493):** qdrant_client and the MCP SDK load only when used.
- **Embedding (#1566):** batches are sent in windows of 32.
- **Law wording:** `unix_philosophy` is planned, not "currently stubbed" (#1526).
- **Positioning and docs (ADR-179):** README headline, violation gallery, known limits, terminal demo of the
  new-project flow, the new-project path ends on a real violation, first-run gaps from proof run 12, PyPI summary
  and CLI help, what CORE does, cold reviewer (#1503, #1510, #1512, #1513, #1515, #1518, #1525, #1546, #1547,
  #1555); release policy: release only when the minor number changes (#1495), then a patch bump by default, minor or major
  only on the governor's request, set by `scripts/release_pins.py --bump` (#1586); contributor notes (#1542, #1551).
- **CI and build:** the stateless audit step accepts only PASS (#1539); coverage job named "Coverage (combined)"
  (#1556) and its floor text names the enforced 65% (#1500); the expired freeze-scope check removed (#1519);
  ruff lints `tests/` and `scripts/`, F841 no longer ignored (#1536); three mypy overrides that matched nothing
  removed (#1534).
- **Infrastructure:** Postgres and Qdrant published on loopback only (#1475); Qdrant server 1.20.3 to match its
  client (#1491).

### Fixed

- **`ast_gate` (#1520):** a bare `except` that re-raises is not a swallowed exception.
- **`arch.no_raw_sql_in_routes` (#1540):** ignores SQL words inside names.
- **`purity.no_direct_writes` (#1531):** sees writes through a `Path` receiver.
- **`modularity` (#1506):** `pathlib` and `json` no longer count as the file_io concern.
- **`cli_gate` (#1528):** a whitespace-only loader is a missing loader.
- **`workflow_gate` (#1550):** mypy runs against the audited project's environment; a missing declared
  dependency is "not evaluated".
- **Installs (#1507):** carry CORE's current META schemas.
- **`async_command` (#1527):** refuses to run inside a running loop.
- **Test generation:** generated imports resolve against the repo's source tree (#1480); a candidate also runs
  before the tests that import its module (#1499); methods resolve on their class, and a test that only skips is
  not a pass (#1529); a fenced code block ends at a closing fence line (#1552); the stub that reported success
  removed (#1530); `TestGapEvaluator` resolves both paths inside the repository (#1564).
- **Daemon (#1484, #1485):** the watchdog pinger pings at once and starts before startup work; the dedup probe
  reads the catalog, not every blackboard row (a migration `verify` probe only, no schema change).
- **Blackboard (#1487):** retention for old heartbeats and run reports.
- **Release images (#1498):** install the wheel the PyPI wait step downloaded.
- **Coherence check (#1567, #1578):** lists every decision in `DECISIONS.md`, new ones trigger a run; the
  same-concern setup no longer manufactures candidates.
- **LLM (#1570):** the Anthropic provider reads text blocks and works with claude-sonnet-5-5.
- **Hooks (#1562, #1563):** Stop hooks judge the last assistant message; PreToolUse guard hooks refuse the call
  when they cannot run.
- **Paths (#1577):** containment check in the form CodeQL recognises.
- **Specs (#1572):** twelve confirmed coherence findings closed.

### Tests

- CORE's generated tests (#1489, #1560, #1569, #1574).
- No wall-clock margins or repo-wide timeouts; no copied pytest-cov env stripping (#1532, #1533, #1535).

### Security

- **Dependencies (#1477, #1478):** minor and patch updates, among them sqlalchemy 2.1.9, pydantic 2.14.4,
  numpy 2.5.5 and click 8.5.1.

## [3.3.0] — 2026-11-16

Minor release: the engine contract and plug-ins (#1339), and notice that the engines which do not audit code leave
CORE at 4.0 (ADR-178). Consumer: for external plug-ins. No database migration.

### Added

- **Engine contract (#1339, ADR-176):** CORE declares the engine interface version it implements as
  `CORE_ENGINE_API = "1"` (`mind.logic.engines.base`); `BaseEngine.api_version` defaults to `"1"`, so existing
  engines need no change. Every engine enters the registry through one registration point. Two different engines
  with the same `engine_id` stop CORE from starting and are both named; an engine whose `api_version` differs is
  not registered and logs a warning, and its rules give the engine-missing finding. No explicit `engine_id`, an
  id outside lowercase letters, digits and underscores, an id equal to a passive alias, or a constructor that
  requires a parameter CORE does not inject produces a warning in 3.x and becomes a refusal in 4.0.
  `EngineRegistry.engine_class(engine_id)` returns an engine's class without building it.

- **Plug-ins (#1339, #1327, ADR-177):** an installed package with an entry point in the group `core.plugins`
  brings engines, catalogs and governance packs. CORE finds every installed plug-in by itself, checks its
  manifest (`plugin_manifest.schema.json`) and its `core_engine_api`, and takes its engines, catalogs and packs
  through the same checks as its own. A broken plug-in is skipped with a warning; an engine, catalog or pack id
  shared with CORE or another plug-in stops CORE. The log has one line per plug-in with its version and a
  fingerprint, and `code audit --format json` lists the plug-ins a run used. `mind.engine_api` is the one public
  import path for engines; `core-admin plugin list` and `core-admin plugin check <name>` (a report to keep as
  validation evidence) are new. Example in `examples/plugin-example/`; guide in "Write a CORE plug-in".

### Deprecated

- **Engines that do not audit code (ADR-175, ADR-178):** CORE's scope is code auditing. `grc_judge`,
  `attestation_gate`, `schema_gate` and `publication_gate` (with its catalog), and the commands
  `core-admin grc gap-analysis` and `core-admin record check`, are frozen as shipped and leave CORE in 4.0. They
  return as external plug-ins under the same engine ids, so a catalog that names one needs no change; without the
  plug-in installed, such a rule gives the engine-missing finding, never a silent pass. The other 14 engines stay.

### Fixed

- **`knowledge_gate.verify` was not async (ADR-176 D2):** every caller awaits it; found by the new conformance
  check.
- **`artifact_gate` crashed on a `model.yaml` whose top level is not a mapping:** it now reports a violation;
  found by the plug-in run check.
- **Full audit passed an llm_gate rule silently with no LLM (#1454):** it now gives the "no LLM client" warning.
- **Unknown engine id (#1458):** the full audit and gap analysis now give the engine-missing finding (the full
  audit reported a crash; gap analysis stopped).
- **Record engines built once (#1459):** the record path built a new engine for every rule; it now builds each
  engine once per registry initialization, as file audits do.

### Security

- **Dependencies (#1456):** dnspython 2.9.2 and opentelemetry-api 1.45.2 (pip-audit findings).

## [3.2.0] — 2026-11-12

Minor release: the catalog contract for GRC requirement catalogs, and the record contract with its first engine and
command. Consumer: the #1328 proof thread, which runs on both (DEC-2026-154). No database migration.

### Added

- **Catalog contract in warn mode (#1338, ADR-174):** catalog trees are checked against three new format schemas
  (`catalog.schema.json`, `catalog_provenance.schema.json`, `catalog_inventory.schema.json`), shipped in
  `.intent/META/` and in the package, so a fresh install has them. A missing `format_version` or
  `provenance.yaml`, a `catalog.yaml` under `internal/`, or an unknown engine id produces a warning in 3.x and
  becomes a refusal in 4.0. The four bundled catalogs comply.
- **Record contract (#1441, ADR-173):** engines can judge a resolved record instead of a file
  (`supports_records`, `evaluate_record`); `evaluate(record, rules)` returns one part per rule, an aggregated
  verdict (fail, then undecided, then pass) with an honest evidence class, and `record_sha256` over the record's
  RFC 8785 canonical form. `attestation_gate` (always undecided in 3.x), `regex_gate` and the new `schema_gate`
  judge records; file audits are unchanged.
- **Publication engine and its catalog (#1442, ADR-173 D14-D16):** `publication_gate` runs 10 publication rules
  (reference, role, composition, trace, cross_reference, flow, occurrence, raci, dressing, authority) over a
  `library-snapshot/1` record. Its catalog `publication_rules` ships beside the engine, meets the ADR-174 contract
  and sets item kinds, catalogue families and relation names as parameters.
- **`core-admin record check <record.json> --catalog <id>` (#1443, #1328):** judges a resolved record against a
  record catalog and prints the verdict, as plain words or as JSON (`record-verdict/1`). Exit codes: 0 pass,
  1 fail, 2 undecided, 3 could not run. Stores nothing. See "Check a record against a catalog" in the docs.

### Fixed

- **Test generation queued duplicate requests (#1435, #1436):** the per-symbol duplicate check saw only the newest
  500 queued requests; it now sees every one.

## [3.1.0] — 2026-11-03

Minor release for proof run 10: installation changes since 3.0.0, and a new command. One database migration
(`20261102_1390_system_config_row`): it adds the `core.system_config` row where it is missing and is a no-op
elsewhere; writers need not be quiesced. Run `core-admin database migrate --write` after upgrading.

### Added

- **`core-admin llm-resources setup` and `check` (#1374, #1375):** one step to a working embedding model and chat
  model, stored in CORE's database. `install-core.sh` runs it (Ollama by default, or `--llm-url`) and creates
  `CORE_MASTER_KEY` in `.secrets/core.env`. Docs gain "Configure a model".

### Changed

- **Prompts, packs and migrations have one source, inside the package (#1387; #1402, #1403, #1404):** the root
  `schema.sql`, `infra/migrations/` and `packs/` copies are gone; use `src/shared/_migrations/schema.sql` in a
  checkout. A pip install reads the same files it always did. The prompts directory is the setting `prompts.root`
  in `governance_paths.yaml`.
- **A database without its `core.system_config` row is an error, not a silent default (#1390, #1408):** fresh
  databases get the row from `schema.sql`; older ones from the migration above.
- **Each stored vector names the model that made it (#1390, #1412):** the payload's `model` is the model that served
  the embedding, `model_rev` comes from `system_config.embed_model_revision` (empty when not pinned).
- **CORE's own law blocks `type: ignore[attr-defined]` and `[call-arg]` in `src/` (#1386, #1398);** adopters' starter
  law is unchanged.

### Fixed

- **`law apply` / `law apply-merge` start without the full runtime (#1377, #1379),** so a new release's law can be
  applied while the old law is installed.
- **GRC catalog discovery serves only the licensed and public tiers (#1336, #1370).**
- **Calls that failed at runtime behind type suppressions (#1398):** `/decisions/patterns`, the command tree, and the
  remediation validation audit now work.
- **`fix clarity` no longer fails with KeyError on REPO_PATH (#1409).**
- **CORE's test generator rejects a candidate that fails `ruff check` (#1367).**

### Removed

- **Settings nothing read (#1375, #1409, #1412):** the `.env` `LLM_*` settings, `LLM_ENABLED`, `DEBUG`, `VERBOSE`,
  `BODY`, `KEY_STORAGE_DIR`, `LOCAL_EMBEDDING_MODEL_NAME`, `EMBED_MODEL_REVISION`. Models are configured with
  `llm-resources setup`, not `.env`.

### Dependencies

- **Runtime minimums raised (#1383):** sqlalchemy 2.1.6, pydantic 2.14.2, pydantic-settings 2.16.2, python-dotenv
  1.2.4, cryptography 50.0.2, typer 0.27.3, qdrant-client 1.20.0, numpy 2.5.4, msgpack 1.2.4.

## [3.0.0] — 2026-10-30

Major release: CORE 3.0, production ready. Every CORE 3.0 gate is closed (48 issues). No database migrations.
Major because two audit engines are removed (below).

### Removed

- **`action_gate` and `runtime_gate` engines (#1346, #1348):** no rule used them. A rule in your `.intent/` that names
  either engine now gets a blocking engine-missing finding; point it at a remaining engine or delete it. The
  `worker_classification` section of `operational_config.yaml`, read only by `runtime_gate`, is gone from the starter;
  a copy left in your `.intent/` is ignored.
- **Unused code (#1353):** 13 groups that nothing in CORE called, among them `CorrectionEngine` and `HeaderService`.

### Changed

- **Test-coverage scope is a rule, not a file list (#1325, #1340):** `test_coverage.yaml` names `include_paths`
  (`src/mind/`, `src/will/`, `src/api/`) and `exclude_paths`. A config that still uses `include_files` keeps working.
- **Access-register rules name what enforces them (#1346, #1347):** `law show` names the mechanism for each `rbac.*`
  rule, or says that no code checks it.

### Fixed

- **`workers resolve` and `docs generate` run without Qdrant settings (#1055, #1167; #1334, #1342).**

### Security

- **Dependencies:** dnspython 2.9.0 (#1341), filelock 4.2.4 and setuptools 84.2.1 (#1331), each for a published CVE.

### Documentation

- **Docs and decision records match the code (#1351):** claims in `docs/`, `action.yml` and `.specs/DECISIONS.md`
  checked against the code and corrected.

## [2.16.1] — 2026-10-23

Patch release. No database migrations. Fixes from the seventh 'Prove it' run.

### Fixed

- **`--severity` never changes the exit code (#1315):** a PASS audit exits 0 at any `--severity`; FAIL and DEGRADED
  exit 1. `--severity` only chooses which findings are listed, so the README's `--severity info` no longer fails a
  passing project.
- **`project adopt-pack --write` says to commit `.github` too (#1317)** when `project init` wrote the workflow there,
  matching init and the README.

### Documentation

- **How to get pipx (#1316):** where the docs suggest `pipx install core-runtime`, they say `sudo apt install pipx`
  on Debian/Ubuntu.

## [2.16.0] — 2026-10-23

Minor release. No database migrations. The README now says what each install path needs and gives, and the
runtime's own counts, recovery and access checks are verified against independent sources.

### Added

- **`core-admin database recount` (#1114):** counts findings created, resolved and abandoned row by row, apart from
  CORE's own queries, and compares them with `core status` and the thesis measure in one read-only snapshot;
  exits 1 on any difference.
- **The access register covers write deploy keys (#1285):** the repository's write deploy keys are compared with the
  registered count, and a ruleset bypass is a finding unless the register grants it for that ruleset.

### Changed

- **`core status` and the thesis count findings the same way (#1114):** telemetry samples are left out of both, and
  a finding counts as resolved when it was resolved (`resolved_at`), not when it was last touched.

### Fixed

- **Workers retry their first registration (#1271):** a worker started while PostgreSQL is down or recovering (after a
  restore or a power loss) retries after 5 s, backing off to 300 s, instead of staying missing for up to an hour.
- **An access check that could not run keeps its findings (#1285):** without GitHub (no network, an outage, no token)
  open access findings stay open instead of being resolved.

### Documentation

- **Install prerequisites (#1293):** Python 3.12+ and git (and `python3-venv` on Debian/Ubuntu) for `pip install`;
  Docker with Compose v2 and Poetry for the full runtime.
- **What the pip install gives (#1294),** and what needs the full runtime: recorded findings, fixes, the loop and
  submitted changes.
- **The MCP server needs `core-admin` on `PATH` where the assistant starts (#1292):** activate the venv or use `pipx`.
- **Adopting CORE commits `.github` with the law (#1295),** and `--severity info` lists the findings that are only
  counted.

## [2.15.2] — 2026-10-19

Patch release. No database migrations. Fixes from the fifth 'Prove it' run.

### Fixed

- **`code audit --offline` never cuts the rule id or `file:line` (#1187):** in the summary and `--verbose` tables
  only the message wraps; when the table does not fit the terminal (80 columns), each finding prints as a block.
- ***Connect your AI assistant*'s shell examples work in a tutorial project (#1188):** `law show
  starter.no_bare_except` and `law check .intent/rules/packs/core_starter_python.json`.
- **The audit stats panel shows only what the run measured (#1189):** an offline audit prints rules declared and
  executed, crashed, findings and duration, with no `n/a` lines.

## [2.15.1] — 2026-10-19

Patch release. No database migrations. Fixes from the fourth 'Prove it' run.

### Fixed

- **A `project new` project's tests run as created (#1176):** `pyproject.toml` puts `src/` on pytest's path and the
  scaffold ships a starter test, so `pip install pytest` then `python -m pytest` works with no `pip install -e .`.
- **`code audit --offline` with no rules prints its refusal once (#1174)**, not first as a raw
  `ERROR mind.governance.stateless_audit` log record.
- **`project adopt-pack --write` says "Wrote:" / "Updated:" (#1175)**; "Would write:" only without `--write`.
- ***Connect your AI assistant* lists `core_status` (#1177)**, with read-only counts and the `--allowedTools` list
  matching the MCP server.
- **`submit_change` says what it answers (#1178):** the proposal id, its status, the files in scope and the report the
  governor sees, instead of "answers step 0".

## [2.15.0] — 2026-10-19

Minor release. One data migration (`20261016_1105_remove_test_worker_rows`, removes the 19 integration-test worker
rows from a CORE database, #1105); no schema change. Fixes from the third 'Prove it' run, audit robustness, and
the promotion flow for CORE installations.

### Added

- **`core-admin --version` (and `-V`) prints the installed core-runtime version (#1157).**
- **`core-admin --help` separates what works from a plain pip install (#1158):** `project`, `code`, `law`,
  `decisions` and `mcp` sit in their own panel; the operator groups that need PostgreSQL, Qdrant or the API sit in
  a second one.
- **`project new` writes a Python `.gitignore` (#1161)**, so caches stay out of `change_verdict`'s scope and out of
  `git add -A`.
- **`core-admin law verify` checks every custody ledger signature (#1112)**; the state sensor does the same each cycle.
- **Findings per rule over 7 days** in `/v1/status/health` and the `core_status` tool (#1104).
- **Promotions (ADR-171):** `core-admin promote propose` opens the promotion of main's commits for the governor's
  approval; `core-deploy` deploys only an approved promotion.

### Changed

- **`project new --write` asks no confirmation (#1162):** it never overwrites (a non-empty target is refused), and
  `--write` stays required.
- **Assistant-facing MCP texts and CLI help cite no CORE-internal issue or ADR numbers (#1158, #1159).**
- **The README's command blocks work as pasted (#1153, #1154, #1155):** a virtual environment before
  `pip install`, the law committed before the audit, and absolute links that resolve on pypi.org.

### Fixed

- **The "law not committed" audit line says what to run (#1156):** outside a git work tree it now reads
  "run git init, commit .intent/, then audit again."
- **An offline audit, and `project adopt-pack`, leave no `var/` directories in the audited repository (#1052, #1160).**
- **A crashing checker is a finding, never a silent pass (#1150);** rules with no check stop claiming to block.
- **Every metadata-only action passes the metadata proof or is refused (#1151).**
- **A non-text file is not evaluated by regex rules, rather than failing them (#1050).**
- **Configuration:** an unreadable `.env` is skipped instead of crashing at import; an installed release never takes
  its own venv as the repository; a failed operational-config load is logged once.
- **Security:** candidate code's audit runs only in the sandbox; `assisted.apply_diff` needs `--write` and an
  approved proposal.
- **Operators:** the API comes back by itself after a reboot; deploys prune old releases after a verified switch
  and keep core-law's venv on the deployed wheel; a fresh host can be set up in one documented order.

## [2.14.5] — 2026-10-15

Patch release. No database migrations. Fixes from the second 'Prove it' run.

### Added

- **`core-admin project init` and `project new` write CORE's GitHub Action workflow (#1043)**
  (`.github/workflows/core-audit.yml`, pinned to the installed release, never overwriting a file), so an adopter
  repository has the authoritative audit on every pull request.

### Fixed

- **Uncommitted law no longer hides a proven blocking violation (#1045):** it is FAIL, with the law-drift finding
  alongside; drift alone stays DEGRADED. Other DEGRADED causes keep their precedence.
- **`starter.no_secrets` finds prefixed names and short values (#1042)**, e.g. `DB_PASSWORD = "hunter2"`;
  `core/starter-python` and `core/python-hygiene` 1.2.0 (re-adopt the pack to get it).
- **The MCP server says how a change lands (#1044):** without a running CORE, `change_verdict` then commit and the
  pull request's audit decides; `validate_change`/`submit_change` only for projects that run CORE.

## [2.14.4] — 2026-10-15

Patch release. No database migrations. Fixes from the first 'Prove it' run (a fresh project, from PyPI).

### Added

- **`law_rules` (MCP) and `core-admin law list [MATCH]` list the rules in force (#1029):** id, enforcement, a one-line
  statement, the engine and check that run it, and the file; filter by rule-id prefix or pack id.
- **`change_verdict` names the rules it evaluated and the non-blocking findings in scope (#1030)**, so
  CLEAR_IN_SCOPE is checkable.

### Fixed

- **`starter.no_bare_except` catches a bare `except:` (#1026).** The rule forbids a bare `except:` and
  `except Exception: pass`, but its regex mapping matched only `except:` followed by `pass`, so a bare `except:`
  with a body passed the starter pack's only blocking rule. It is now an AST check (`no_swallowed_exceptions`),
  which also stops matching text in strings and comments. `core/starter-python` and `core/python-hygiene` 1.1.0;
  re-adopt the pack to get it.
- **Law that was never committed is one finding, and the audit says so (#1027).** After `project init` and
  `adopt-pack`, the first audit reported every new `.intent/` file as `governance.law_drift` (31 findings, hidden below
  the default severity) and DEGRADED with no visible reason. Now one finding, the reason printed next to the verdict,
  and `init`/`adopt-pack` say to commit `.intent/` before auditing.
- **A standalone install no longer warns about the outside-write ledger on every write (#1028);** the paths are in the
  debug log.
- **`core-admin` shows warnings and errors only (#1021).** `LOG_LEVEL=INFO` brings the runtime's logs back; the daemon
  keeps the level from `core.env`.
- **MCP texts (#1031):** `mcp run --help` names the two tools that act; `law_rule` names the engine's check; the
  README shows how to connect an assistant.
- **`core-admin --help` describes CORE as the PyPI page does (#1022).**
- **Release: the Docker images are built by the PyPI publish run, after it succeeded** (both v2.14.3 images failed
  waiting for PyPI).

## [2.14.3] — 2026-10-15

Patch release. One database migration (`20261012_approver_original.sql`); `core-deploy --migrate` applies it.

### Added

- **`core-admin project init [PATH] --write` brings an existing repository under CORE from `pip install
  core-runtime` alone (#1023).** It copies the machinery floor into `.intent/` (never overwriting one); then
  `project adopt-pack` and `code audit --offline`. Before, an existing repository needed core-cli and a running CORE
  API with Postgres and Qdrant.

### Fixed

- **The CLI rules no longer pass on nothing when the audited tree is not the importable one (#965).** A worktree or
  sandbox audit under an editable install imported the main tree's CLI, dropped every command as out-of-repo, and
  reported the CLI rules clean. They now report `ENFORCEMENT_UNAVAILABLE` (could not check, not a pass); with
  `PYTHONPATH=<tree>/src` they evaluate the tree's own CLI. `cli.discovery_strict` reads source and still runs.
- **The MCP server no longer advertises `validate_change` and `submit_change` as read-only.** Both ask CORE's API to act
  (a check run, a pending proposal); a client could have auto-allowed them.

## [2.14.2] — 2026-10-11

Patch release. No database migrations.

### Fixed

- **`core-admin law apply` writes only `.intent/` and `.specs/` to the release law.** `/opt/core/law` holds the law
  the services read (ADR-132 D10.13), never `CLAUDE.md` or `.claude/`; a proposal changing `CLAUDE.md` failed there
  (root-owned directory) and wrote no ledger line.
- **`core-admin` no longer crashes when started in a directory it cannot read.** `sudo -u core-law core-admin
  law apply` run from the governor's home raised `PermissionError` at import; law discovery now passes over an
  unreadable directory.

## [2.14.1] — 2026-10-11

Patch release. No database migrations.

### Fixed

- **`core-admin law apply` can change `CLAUDE.md`.** With the repository root protected (root-owned, sticky), the
  custodian owns `CLAUDE.md` but cannot create a temporary file beside it; such a file is now rewritten in place.
- **`core-admin law apply --release-law`** names the second destination (default `/opt/core/law`), so the
  installed-wheel test no longer reaches the host's live release law, and it accepts a repository that already
  carries a ledger (law 0024 onward).

## [2.14.0] — 2026-10-11

**An assistant can propose a change, and only the governor can let it land.** A producer — Claude
Code over MCP, or CORE's own loop — submits a patch with who made it and why; CORE runs its own
checks on it and the governor approves at a terminal, typing the proposal's id. The commit names
the producer as author and CORE as committer. This release also carries the pieces of two
hardening steps that are **prepared but not yet active**: law changes approved through a
dedicated account (`core-admin law apply`, ADR-170) and a release runtime that runs only
installed releases (ADR-132 D10 · D2). Minor release. No database migrations: a 2.13.x database
needs no upgrade.

### Added — one way in for every producer (ADR-168, amendment 2026-10-10)

- **`validate_change` and `submit_change`** (MCP tools) and `POST /v1/proposals/submit`: a patch
  not born from a finding becomes a pending proposal. Every proposal records its producer, owner
  and anchor (a finding, an issue, an ADR or a governor request); one without an anchor is
  refused.
- **CORE chooses the checks**: governed text is refused, ruff runs on the touched files, the full
  stateless audit runs on the candidate tree, and the test-integrity rules bind every producer.
- **Step zero**: one report answers what the patch does, what it retires (verified), which
  decisions touch it, and which existing code looks like it. "Could not search" is never shown
  as "nothing found".
- **Deletions are part of a change**: declared deletions reach the main tree and the commit.
- **Approval needs a human at a terminal** (core-cli 2.1.0: `core proposals approve` asks for the
  typed short id).

### Added — prepared, not yet active

- **`core-admin law apply <id>` and `core-admin law check-tree`** (ADR-170 Stage 1). The
  approval command for a law proposal: it runs only as the `core-law` account under sudo, reads
  the proposal once, runs data-only checks on a scratch tree, shows refusals, CORE's computed
  warnings and the proposer's declared warnings, and only with `--write` and the typed id writes
  the law and one signed ledger line. Inert until the governor runs `infra/core-law-setup`.
- **The D2 release runtime** (ADR-132 D10): CORE's own clone that follows upstream by fast-forward
  only, journalled and recoverable; an installed release is its own code identity; services
  refuse to start without law; systemd units and `core-deploy` under `infra/`. Not installed.
- **CORE's git never runs repository-supplied hooks or fsmonitor** (ADR-132 D10.11 step 1).

### Fixed

- **A live sandbox is never swept** by another worker's start-up clean-up, and a vanished one no
  longer falls through to the main repository; copy-back refuses when the main tree moved under
  a target file.
- **Batch embedding** calls the batch method again (broken since July), also through the
  fallback client.
- **The coherence checker (CCC)** names the check classes that did not run, treats an unjudged
  pair as unchecked rather than "no contradiction", skips documents no longer in force, stops
  reporting parser artefacts, and carries a dismissal forward while its documents are unchanged.
- **Proposals**: a malformed proposal is refused at submission; an unknown action is never
  "safe"; a reaper-rebuilt consequence names the findings its proposal addressed.
- **`assisted.validate_diff`** sees the files a patch creates.
- **The import-resolution check** runs in the analysed repository, not the working directory.

### Changed

- **The dead-code check sees**, against a ratchet baseline; 111 unreferenced symbols and 23
  unreachable modules were deleted, with the never-built anchor subsystem.
- **`code audit --verbose`** lists the sample issues behind an aggregate finding (ADR-098 D3).
- Law and specs are read through one root resolver, so a process can run from a tree that holds
  no law of its own.

## [2.13.0] — 2026-10-09

**Your AI assistant can ask CORE instead of guessing.** Claude Code, or any assistant that speaks
MCP, can now ask what the project's law says, whether it may write a file, what was decided and
why, and whether its own change breaks a rule — before it commits. Every answer carries its
sources and names what it did not check (ADR-168). Verified end to end in a cold room: a fresh
Ubuntu 26.04 machine with only public artifacts started a governed project, connected Claude
Code, and got a BLOCKED verdict naming the rule and the line. Minor release. No database
migrations: a 2.12.x database needs no upgrade.

### Added — the assistant surface (ADR-168 D4.3)

- **`core-admin mcp run`** serves five read-only tools over MCP stdio: `law_rule`,
  `law_can_write`, `decision_adr`, `decision_adrs` and `change_verdict`. The assistant starts it
  itself; it needs no database, no API and no other service. `--repo` points it at a project.
- **The same answers from the shell:** `core-admin law show <rule>`, `core-admin law check
  <path>`, `core-admin decisions list|show`, and `core-admin code verify`.
- **The fast verdict** (`change_verdict` / `code verify`) checks only what your change touches
  and answers `BLOCKED`, `CLEAR_IN_SCOPE`, `NO_CHANGES` or `NOT_EVALUATED`. It never says PASS:
  it names the rules it did not evaluate, and the full audit stays authoritative.
- **Answers about the law are honest about authority.** `law_can_write` says separately whether
  the law forbids a write and whether anything prevents it; an edit made outside CORE is not
  prevented, but it is detected as law drift.
- **[Connect your AI assistant](docs/connect-an-assistant.md)**: setup for Claude Code (a
  project-level `.mcp.json`) and for any other MCP client, including non-interactive `claude -p`
  runs, which need `--allowedTools`.
- New dependency: `mcp` 2.3 (the official MCP SDK). The unused `telemetry` extra is removed.

### Fixed

- **The offline audit display tells the truth (cold room, 2026-10-09).** A deterministic finding
  showed as `needs human` because its evidence class was dropped; it now shows `proven`.
  Coverage and dispatch figures the offline audit does not measure show `n/a` instead of
  `0.0%`. The findings tables say `BLOCK`, as the overview does, instead of `ERROR`. Verdicts,
  exit codes and JSON output are unchanged.
- **A file-scoped audit can no longer say PASS while blocking whole-repository rules went
  unevaluated (#961).** `--files` skips context-level rules; a skipped blocking one now makes
  the verdict DEGRADED and is named.
- **An audit that judged nothing is `NOT_EVALUATED`, never `CLEAR_IN_SCOPE`.**
- **An async audit run that crashes is stored as DEGRADED**, not left `pending` forever (#947).
- **`taxonomy_gate` reads `action_risk.yaml` entries under `actions:`**; the check had been
  blind since June.
- **The ruff check in code validation** used a flag ruff rejects, so every snippet came back
  clean. It now reports real findings.
- **A subprocess timeout kills the command's whole process group**, never the caller's.
- **Every secret access leaves an audit row**, including CLI and API access, and a failed audit
  write no longer breaks the caller's transaction (overwrite and rotate failed before).
- **`workers show`** prints the entry ID and no longer swallows `[brackets]` as markup.
- **`workers resolve`** can close an `open` finding delegated to a human (#926).

### Changed

- **Secrets are never exported to the process environment (#962).** `CORE_MASTER_KEY` and other
  secrets that cannot live in the database can live in an owner-only file, `.secrets/core.env`
  (`CORE_SECRETS_FILE` overrides the location), read into settings only. Child processes such as
  test runs no longer inherit them.
- **Every `exclude` entry must still exempt something** (`architecture.intent.excludes_exempt_something`,
  reporting, new `exclusion_gate` engine). 126 dead entries were removed from CORE's own law, and
  the `dangerous_execution_primitives` exclusions went from 30 to 5 by routing those call sites
  through `subprocess_utils`.
- **The var/tmp janitor reaps** stale temporary files (ADR-117 Phase 2), through FileService.
- Internal: several large modules split along their responsibilities (ADR-095), and the unused
  `RuntimeValidatorService` was removed.

## [2.12.1] — 2026-10-06

**Both documented install paths work from public artifacts on a clean Ubuntu 26.04 LTS machine,
and a newcomer's first audit is clean.** These are fixes from a cold-room run (a fresh VM cut off
from the maintainers' network). Patch release: no database migrations, so a 2.12.0 database needs
no upgrade.

### Fixed

- **Adopter projects load their capability taxonomy again (#957).** Since July, the machinery
  floor's `action_risk.yaml` had lacked seven entries for capabilities its own taxonomy declares,
  so in every project built on the floor the taxonomy failed to load and IntentGuard's capability
  check (advisory) switched itself off. The entries are restored; CORE's own repository was not
  affected.
- **No warnings on a clean adopter audit (#957).** A project that does not declare
  `substrate_enforcement.yaml` uses the built-in default quietly; a declared but unreadable one
  still warns.
- **A repository with no commit yet (#958)** is reported in plain words ("commit .intent/ to
  establish" the law of record) instead of a raw git `ambiguous argument 'HEAD'` error.
- **Checks that could not run (#956)** show as `NOT EVALUATED` / `unavailable` in the audit
  tables and overview, instead of `ERROR` / `needs human`. The verdict (DEGRADED) and the JSON
  output are unchanged.
- **`install-core.sh` on a fresh clone** stopped at its install-time audit on 2.12.0: the
  blocking `cli.reference_current` rule needs the declared core-cli release, which the
  installer did not install. It now installs it, as `make install` and CI do (cold-room run,
  Ubuntu 26.04.1). The installer also no longer counts a check that could not run as a blocking
  finding.
- **The "Start a project" tutorial** reaches PASS again. It now commits the adopted law before
  auditing; without a commit, 2.12.0's law-drift check correctly reports DEGRADED.
- **The getting-started guide** states what a fresh install's first audit shows (DEGRADED, exit
  1, one runtime rule unavailable until the daemon has about 24 hours of history) and the audit
  exit codes.

### Changed

- **Faster git-clone install on Python 3.14** (Ubuntu 26.04 LTS): the lockfile moves uvloop
  0.21.0 → 0.23.0, grpcio 1.74.0 → 1.84.0 and httptools 0.6.4 → 0.8.0, each of which ships
  ready-built wheels for Python 3.14 instead of compiling from source (#959). The pip install
  path already resolved newer versions.

## [2.12.0] — 2026-10-06

**CORE knows its own state, and a verdict means the same thing everywhere.** Every audit verdict
now records the law it evaluated against the law of record. An uncommitted `.intent/` edit makes
the verdict DEGRADED and names the file. An append-only state ledger records what CORE observed at
boot, at each audit run and on every cycle where something changed. A daemon running code older
than `src/` on disk stops acting until it is restarted (ADR-169, ADR-030). The substrate also sets
the minimum meaning of PASS, so an adopter project can no longer configure itself a weaker PASS
than CORE's own. Minor release. **Three database migrations**: a 2.10.2 or 2.11.0 database must
be migrated before the services start (see *Operator note*).

### Operator note — database upgrade

- New, additive tables: `core.state_observations`, `core.state_changes`, `core.outside_writes`.
  All three are append-only, enforced by triggers. Migrations `20261005_adr169_state_observations`,
  `20261005b_adr169_cycle_trigger` and `20261005c_adr169_changes_and_outside_writes` are now
  released bytes, pinned as immutable (ADR-162 D10).
- The API, the daemon and `core-engine` refuse to start against a schema that is not current. Stop
  CORE, take a backup, run `core-admin database migrate --write`, and restart only once
  `core-admin database status` exits 0 ([docs/upgrading.md](docs/upgrading.md), "Pending
  migrations on a ledgered database"). A fresh install loads the new `schema.sql` and needs
  nothing more.
- A standalone `pip install core-runtime` with no CORE database (the adopter path) has nothing
  to migrate.

### Changed — verdicts

- **Verdict meaning is substrate-wide (#952, ADR-005 amended).** The machinery floor's
  `audit_verdict.yaml` is read from the installed package and merged into the project's policy.
  A project may add entries but cannot remove one. In practice, an adopter whose `.intent/` has
  uncommitted changes, or whose blocking rules could not run, now gets **DEGRADED** where 2.11.0
  reported PASS. An unreadable floor is DEGRADED.
- **Every verdict states its law (ADR-169 D2).** A new `law_drift` precondition: if the
  evaluated `.intent/` differs from `HEAD`, the verdict is DEGRADED and the differing paths are
  named. If the relation cannot be established (no git work tree), it is reported as UNKNOWN,
  never as a match.
- **A filtered online audit decides its verdict.** `core-admin code audit --rule X`
  (`POST /v1/audit/runs` with filters) used to answer PASS unconditionally. It now uses the
  full audit's verdict logic: a blocking finding gives FAIL, and a rule that raised or could
  not run gives DEGRADED.
- **A persisted audit run stores DEGRADED as DEGRADED.** It was previously recorded as FAIL.
- **Unknown is not a violation.** A mypy or import-check timeout, a pip-audit network failure,
  and a canary import check that could not run are reported as `ENFORCEMENT_UNAVAILABLE`
  (DEGRADED). They are no longer reported as violations (FAIL), and pip-audit no longer counts
  its table header as two vulnerabilities (#876, #870, #904).

### Added

- **State ledger (ADR-169 D1, D4, D5).** `core.state_observations` holds HEAD, dirty paths, the
  law relation and the loaded code identity, recorded at boot, per audit run, and per changed
  cycle. `core.state_changes` records, for every changed path, its governance provenance,
  its git-asserted producer and whether it is committed. `core.outside_writes` records each
  sanctioned write outside the repository (`project new`, `adopt-pack`, `scout`, `onboard`) by
  path and sha256, never by content.
- **`StateSensor` worker.** It posts `governance::law_drift::<path>` while `.intent/` differs from
  `HEAD`, and posts `governance::unattributed_change` for a committed `.intent/` change with no
  known producer.
- **Stale-daemon detection (ADR-030).** Acting workers skip their cycle when the daemon's loaded
  code differs from `src/` on disk, or when that cannot be determined. The sensor escalates after
  30 minutes, and restarting the daemon clears the condition.
- **`core-admin docs generate [--write]`** renders the CLI reference (`docs/reference/`) from the
  live command trees and writes the OpenAPI contract to `docs/reference/openapi.json`. Two rules,
  now blocking, keep documentation in step with the CLIs (`cli.reference_current` and
  `cli.docs_no_phantom_commands`, ADR-167).
- **`core-admin secrets set/get/list/delete`** and **`core-admin vectors status`** are back on the
  operator CLI, because core-cli 2.0 no longer carries them (ADR-146 amendment).
- **The public GRC catalogs ship in the wheel** (`cfr_part_11`, `eu_annex_11`, `nist_800_171`;
  ADR-116 D6). A repository's own corpus still takes precedence.
- **`architecture.intent.references_resolve`** (blocking): references in `.intent/` must point at
  something real. This covers flow actions, coverage files, entry points, worker classes,
  manifest paths, and the remediation map's ACTIVE/DELEGATE targets.
- **`code.imports.no_resolution_suppression`** (blocking): no `type: ignore` that hides an
  unresolvable import in `src/`.
- **Six governed-repository API routes are now public**, each with a declared response model:
  `/v1/lint`, `/v1/quality/imports`, `/v1/quality/tests`, `/v1/integrity/baseline`,
  `/v1/integrity/verify` and `/v1/integrate`.

### Changed

- **No ledger, no outside write (#953, ADR-169 amended).** When a CORE database is configured,
  `project new`, `adopt-pack`, `scout`, `onboard` and `onboard promote` refuse, writing nothing,
  if the outside-write ledger is unreachable. If the ledger is lost after the writes, the command
  fails and names the unrecorded paths; it no longer reports success. A standalone install with
  no database proceeds as before and logs the paths as unrecorded.
- **Autonomous commits carry CORE's identity** (`CORE daemon <core-daemon@core.invalid>`,
  configurable in `operational_config`). They previously carried the identity of the operating
  system account. Human-invoked commits keep the invoker's identity (ADR-101 D1). Existing
  history is not rewritten.
- **An exhausted remediation cap goes to the governor (ADR-104 amended).** A finding is delegated
  once (`indeterminate` + human, with the last failure reason) instead of being abandoned and
  re-posted every cycle. The time-based re-arm is withdrawn; only a governor resolution, a
  clean-pass drain or rule retirement re-arms a lineage.
- **Violations no remediator can act on are delegated to the governor, not dropped.** This
  covers, for example, findings on `.intent/` YAML files.
- **`project adopt-pack`** refuses a target that lacks the machinery floor, and refuses a pack
  whose rule IDs are already declared. Each refusal names the conflict.
- **A rules-only `.intent/`** (no `META/`) now exits 2 with a message naming the machinery floor
  and the commands that deliver it, instead of a traceback (ADR-108 amendment).
- **`core-admin cognitive-roles sync [--write]`** replaces `cognitive-roles diff` and
  `cognitive-roles project --apply`, matching CORE's standard verb and `--write` convention.
  Without `--write` it shows drift and exits 1 when out of sync (as `diff` did). The old names
  still work as hidden, deprecated aliases with their previous behaviour and print a notice;
  they will be removed in a later release.
- **`core-admin daemon`** works when CORE's services run under a different OS account
  (`CORE_SERVICE_USER`).
- **API.** The OpenAPI contract is served at `/v1/openapi.json`, as ADR-087 states.
  `/v1/quality/imports` no longer accepts `target_files`, which it had always silently ignored;
  the check covers the whole repository. Deprecation headers follow RFC 9745 / RFC 8594.
- **typer 0.16.1 → 0.27.2.** Positional-argument help appears in `--help` again.
- **Documentation** is reorganised by user journey: start, tutorials, how-to, reference.

### Deprecated

- `POST /v1/project/docs`, `GET /v1/analysis/clusters` and `GET /v1/analysis/common-knowledge`
  are deprecated (ADR-087 D4). Each keeps its response, now with `Deprecation` and `Sunset`
  headers; removal comes only at `/v2/`.

### Fixed

- **Write guard:** a path that starts in scratch space (`var/tmp/../../.intent/x`) can no longer
  reach `.intent/`. Paths are resolved before they are classified (#949).
- **Rollback** restores the index and the worktree from the pre-execution baseline (it
  previously restored from the index), leaves unrelated edits alone, and records "ROLLBACK
  INCOMPLETE" on the proposal when it cannot verify the restore (#871).
- **A safe-auto-approved proposal is not executed** once its approval envelope can no longer
  load. Governor-approved execution is unaffected (#903).
- `GET /v1/analysis/test-targets` returns real classifications. It had always answered
  `available=false`.
- `POST /v1/quality/imports` returned 500 on every call: it bypassed the action executor.
- The daemon's LLM remediation route crashed when its context carried no action executor.
- Test generation: the free-name gate now resolves names with the compiler (`symtable`) and
  fails closed when it cannot check them. A re-mint loop that shadowed generated tests is fixed.
- The published starter (`examples/starter-intent`) runs again, and CI runs its `verify.sh`.
- The machinery floor's constitution stub describes a repository with no rules, not the
  starter's rule set.

### Removed

- The `core-runtime[migration]` extra and its only user, an unused helper. Database migrations
  are unaffected.
- 152 dead files under `src/`: unregistered CLI command trees, stale re-export stubs, and
  modules with no importer. No registered command or route is removed; every module's successor is
  recorded in its commit.

## [2.11.0] — 2026-10-02

**A new governed project with no services at all; adopt-pack works from a pip install.** With
`pip install core-runtime` alone — no database, no vector store, no LLM — `core-admin project new`
creates a repository carrying CORE's machinery floor, `project adopt-pack` adds a ready-made rule
pack, and `code audit --offline` enforces it. In 2.10.x that path was broken at every step for a
pip user. Minor release (new command); no database migrations — a 2.10.2 database needs no upgrade.

### Added

- **`core-admin project new <name> --write`** (#892). Creates `<name>/` with the machinery floor in
  `.intent/` and a minimal Python skeleton — no rules. File-only: needs no database, Qdrant or LLM.
- **The open governance packs ship in the wheel** (`core/starter-python`, `core/python-hygiene`,
  `core/architectural-boundaries`), as package data mirroring `packs/`. A source checkout still reads
  its own `packs/`; a pip install reads the bundled copy.

### Fixed

- **`project adopt-pack` from a pip install.** Every pack was "not found" (the 2.10.x wheels shipped
  none), and `--write` was always refused with "overlaps CORE's own repo root" when run inside the
  user's own repository, because the guard located CORE by walking up from the current directory.
  The guard now protects only a real CORE source checkout.
- **`project new` from a pip install** crashed with `QDRANT_URL is not configured`: the command
  wrapper warmed Qdrant for a command that only writes files. It also located CORE by the same
  directory walk as above.
- **`--help` on any subcommand** no longer bootstraps the whole runtime context first; the
  ~40 "Action … registered successfully" lines every call printed are now debug-level (#914).
- **A confirmation prompt with no terminal** (CI, `ssh host cmd`, agent shells) no longer crashes with
  `EOFError`; it prints one line naming the non-interactive option (`--yes`, or
  `--simulate-confirmation` for the demo) and exits 2 (#912).
- **Logging under systemd.** The daemon and API logged through Rich, so journald stored wrapped
  80-column text and every line at priority 6 (`journalctl -p err` returned nothing). The shared
  logger is now a plain stream handler with real priorities; Rich rendering stays in the CLI.
- **`install-core.sh` verify step** now reads the offline audit's JSON verdict instead of its exit
  code: a healthy install reports DEGRADED honestly (blocking rules that need services) rather than
  "offline audit reported findings"; it also checks the Docker daemon and states requirements up
  front.

### Changed

- **An audit with zero declared rules fails closed** — verdict ERROR, exit code 2 — instead of a
  vacuous PASS. A repository with only the machinery floor (fresh from `project new` or
  `project onboard`) has nothing to enforce, and "nothing checked" is not a pass. Adopt a pack or
  ratify rules first.
- **Autonomous test generation can be self-approved** inside the safe-auto-approval envelope
  (ADR-163 D1/D2): a `flow.build_test_for_symbol` proposal that writes only the governed test file
  for one symbol and passes the sandbox validation step no longer waits for a human.
- **Remediation that keeps producing no change** now ends in the governor inbox (`indeterminate`,
  needs a human) instead of `abandoned` (ADR-104 D10, #901).
- **Worker declarations gain `implementation.launch` (`daemon` | `on_demand`)** (#898). `metadata.status`
  now means constitutional availability only; `launch` declares activation. Absent means `daemon`
  (every existing declaration is unchanged). An `on_demand` worker is constructed per invocation by
  its own caller: the daemon no longer tries to instantiate it (the `could not instantiate
  'goal_execution_worker'` boot `ERROR` is gone), liveness supervision no longer flags it
  `worker.silent` between invocations, `core-admin workers run` and `daemon start --only` refuse it
  with the true reason, and the runtime health view labels it `on-demand`. Schema constraints:
  `on_demand` may not declare `requires_dedicated_process: true` or `mandate.schedule`. The
  machinery floor carries the same vocabulary.

## [2.10.2] — 2026-09-19

**Supported database upgrades.** This release completes ADR-162 (U0–U8): the migration ledger is
atomic and complete, every released baseline (v2.9.1, v2.10.1) has a verified, operator-run upgrade
path to this schema, the API/daemon/`core-engine` refuse to start against a non-current schema,
`install-core.sh` no longer skips an existing schema, and migration assets ship inside the wheel and
the `core-engine` image. The 2.10.1 "upgrading an existing database is unsupported" warning is
lifted; the procedure is in `docs/getting-started.md#upgrading-an-existing-core-database`. CORE
still never migrates a database on its own — upgrading is a deliberate operator step, and a
service that starts is proof of a matching schema when the database is reachable.

- **Production-readiness gate G11 → `met`**, Governor-attested 2026-09-19 on the executable
  evidence listed in `.specs/attestations/production-readiness.yaml`. Governor ruling: the declared
  `updated_at` changes during a v2.9.1 upgrade (touch triggers fired by the `20260722` backfill;
  `#885` `draft` → `pending`) are acceptable — G11 requires preservation of governance history
  (records, identities, content, relationships), not byte-identical storage.
- **Released migration bytes.** The five `20260919*` migrations are now released and pinned
  immutable (`tests/fixtures/schema/released_migrations_sha256.json`, ADR-162 D10).
- **Operator note.** Upgrading requires stopping CORE first (`core-admin daemon down`, `./stop.sh`
  or `make daemon-stop` + `make stop`, per installation), running the documented `database migrate`
  sequence for your baseline, and restarting only after `database status` exits 0. The live
  environment is not migrated by the release itself.

### Was — the 2.10.1 known issue, now resolved

- Recorded in ADR-162 (accepted 2026-09-19). Under 2.10.1 an existing database could not be
  upgraded by any documented route: re-running `install-core.sh` skipped schema work when tables
  already existed; `core-admin database migrate` without a mutation flag was a dry run;
  `--bootstrap` could mark migrations applied without executing them; and CORE could start
  against a stale schema and then fail during API/daemon work. G11 was set to `not_met` (from
  `not_started`), per ADR-159 D7 and ADR-162. Every item is addressed by the changes below.
- Documentation corrections: `core-admin db …` → `core-admin database …`; the nonexistent
  `infra/sql/db_schema_live.sql` → `schema.sql`.

### Changed — migration ledger engine (ADR-162 U2–U4)

- **Atomic migrations (D7).** `core-admin database migrate --write` runs each migration's
  statements and its `core._migrations` row in one transaction under a fixed advisory lock,
  re-reading the ledger inside the lock: a failure leaves that migration rolled back and
  unrecorded, earlier ones recorded, re-running safe; concurrent invocations apply each
  migration exactly once. A migration file may keep a leading `BEGIN;` / trailing `COMMIT;`
  (stripped); any other transaction control or a statement PostgreSQL cannot run inside a
  transaction block is refused before anything executes. `core._migrations` gains
  `reconciled boolean` through `20260919_adr162_migrations_reconciled.sql` — the only authority
  for the ledger's structure; the engine never alters an existing ledger out of band.
- **Manifest completeness (D6, D12).** `20260722_active_finding_dedup.sql` and
  `20260722_active_finding_reconcile.sql` are ledgered in date position. Every `.sql` file in
  the migrations directory appears exactly once in the manifest (no unmanaged list) — the
  loader refuses otherwise. Every entry after v2.9.1 carries a `verify` probe; only the two
  hand-applied files and the ledger column are `reconcilable` (recorded without execution when
  the probe already proves the complete postcondition).
- **Flags (D1).** `--write` is the mutation flag (`--apply` is a deprecated alias for one
  release); `--bootstrap` is removed. `--adopt-baseline <tag>` records the manifest through a
  declared baseline (v2.9.1, v2.10.1) only after every probe of that baseline holds and no later
  baseline holds; it never records beyond the baseline. `--write` refuses an empty ledger on a
  populated schema and any ledger/schema contradiction.
- **Read-only status (D2/D3).** `database status` never creates the ledger; it reports probe
  failures and a baseline suggestion, `--format json` adds `ledger_present`, `probe_failures`,
  `baseline_suggestion`, `current`; exit 2 when not current.
- **Fresh-install ledger seed (D9).** `schema.sql` carries an `INSERT` block seeding
  `core._migrations` with every manifest entry (regenerated by `infra/scripts/reset_test_db.sh`);
  a fresh install never has an empty ledger. Tests prove seed == manifest.
- **Bundled migration assets (D8).** The wheel carries `infra/migrations/manifest.yaml`, the
  manifest's SQL files and `schema.sql` as package data (`src/shared/_migrations/`, byte-parity
  tested and verified from a clean install); `database status|migrate` work without a checkout
  and the `core-engine` entrypoint gains `status` / `migrate` wrappers. Source tree wins when the
  package is the checkout; the bundle is authoritative on a wheel.
- **Startup gate (D2).** The API lifespan and the daemon refuse to start against a schema the
  code does not match — pending migrations, an empty ledger on a populated schema, a
  ledger/schema contradiction, no CORE schema, or unreadable migration assets — naming the
  remedy; the daemon and the `core-engine` container exit 78 (`EX_CONFIG`), the API's startup
  fails under uvicorn (exit 3 — ADR-162 Governor clarification 2026-09-19: the invariant is
  refusal before serving with the remedy logged, and `os._exit` is never used to force 78). Read-only, unaffected by `CORE_STRICT_MODE`; an unreachable database keeps
  the previous connectivity behaviour. **Operators on `main`: run `core-admin database migrate
  --write` before restarting services** (an existing ledger-bootstrapped database has the two
  `20260722` entries and the ledger column pending).
- **Hop equivalence (D5).** CI proves `schema.sql`@previous release + manifest replay ==
  current `schema.sql` (normalised `pg_dump`) for every declared baseline: v2.10.1 → current and
  v2.9.1 → current are both equivalent.
- **Historical reconstruction (U5a).** Four changes reached the live schema between v2.9.1 and
  v2.10.1 without migration files; they are now ledgered as append-only backfills, each with a
  probe and reconciled (no DDL re-run) on databases that already carry them:
  `20260919b_adr052_core_archive_schema.sql` (ADR-052 archiver schema),
  `20260919c_adr054_audit_findings_run_id.sql` (ADR-054 amendment 2026-07-07 / #345 — pre-#345
  scratch rows are preserved under one labelled `audit_runs` row, `source =
  'pre_adr054_scratch_backfill'`), `20260919d_users_display_name.sql`, and
  `20260919e_adr052_phase4_drop_runtime_settings.sql` (ADR-052 Phase 4 — encodes the historical
  gate: refuses, recording nothing, while any `runtime_settings` key is not marked migrated or
  retired in `config_migration_log`; never `CASCADE`; the log is retained).
- **Reconciliation probes hardened (U5b).** The `audit_findings.run_id` and `users.display_name`
  probes shipped in U5a proved presence by name (an FK constraint with the expected name, four
  index names, a `text` column) — not the complete postcondition D12 §2 requires, so a same-named
  object of a different shape could have been reconciled without execution. They now prove the
  canonical structure from the catalog: column type, nullability and default; the FK's columns,
  referenced relation and columns (`core.audit_runs(run_id)`), validation, deferrability and
  action semantics; each index's exact ordered key columns, `btree`, non-unique, no predicate,
  expression, `INCLUDE` or ordering options; `display_name` nullable with no default. A wrong
  same-named index or FK, or a `NOT NULL display_name`, no longer reconciles: the append-only DDL
  cannot repair it, the post-probe fails, the engine rolls back, the pre-existing structure is
  left as found and no ledger row is written (proven on disposable PostgreSQL). Canonical
  v2.10.1 databases still reconcile all four backfills with zero executed statements; both hop
  equivalences remain exact. No migration SQL changed.
- **Installer schema-state gate (U8a, D2/D10).** `install-core.sh` (Docker and `--bare`) no longer
  assumes "schema already present — skipping". It makes one read-only decision: no `core`
  namespace → `schema.sql` is loaded in a single transaction (`psql -v ON_ERROR_STOP=1
  --single-transaction`; a failed load leaves nothing and the installer refuses — the Docker path's
  `DROP SCHEMA IF EXISTS core CASCADE` retry loop is gone) and the real `core-admin database
  status` must then report CURRENT; an existing `core` namespace → `database status` decides:
  current continues, anything else (pending, empty ledger, contradiction, partial/unrecognised
  schema, or a check that cannot run) exits non-zero **before** the API or daemon starts. The
  installer never runs `database migrate`, `--adopt-baseline` or `--write`, never guesses a
  repair, and in bare mode inspects the supplied `--db-url` (not a pre-existing `.env`). Proven
  with fake-executable control-flow tests for both paths and real disposable-PostgreSQL tests for
  every state.
- **G11 release-candidate evidence (U8a).** Disposable-PostgreSQL proofs for all four URS G11
  criteria with the real manifest, files and CLI route: v2.9.1 → current and v2.10.1 → current
  each end CURRENT with 0 schema-diff lines and with seeded `blackboard_entries`,
  `autonomous_proposals` and `proposal_consequences` rows and their relationships preserved
  column-for-column (the only changes are the ones the migrations declare: `draft` → `pending`
  per #885, and `updated_at` touched by the 20260722 backfill); a failing release migration is
  rolled back and unrecorded with earlier ones kept, retries exactly once after correction, and
  concurrent upgraders apply each migration once; the installed wheel migrates both baselines with
  only `DATABASE_URL`, using its bundled assets. Landed as U8a (`912bee9d`) ahead of the
  Governor checkpoint that authorised this release (U8b).
- Verified against a disposable PostgreSQL: rollback/retry/concurrency of the engine, the
  hand-applied `20260722` state reconciled without re-running SQL, and the executable
  v2.9.1 → current upgrade (`--adopt-baseline v2.9.1 --write` then `migrate --write`).

## [2.10.1] — 2026-09-19

### ⚠️ Known issue (recorded 2026-09-19) — do not upgrade an existing database to this release

Upgrading an existing database to 2.10.1 is unsupported; a clean installation is not affected.
See the 2.10.2 entry above (which resolves it) and ADR-162 for the full statement.

### 🔧 GitHub Action `uses:` form now delivers the 2.10.0 fixes

Patch release; no runtime code change. `action.yml` builds the repository `Dockerfile`
at the referenced ref, and the `Dockerfile` stored at the immutable `v2.10.0` tag still
carried `CORE_RUNTIME_VERSION=2.7.0` — the pin bump (`a7413ff9`) landed on `main`
*after* the tag. Result: PyPI `core-runtime 2.10.0` and `core-audit-gate:2.10.0` were
correct, but `uses: DariuszNewecki/CORE@v2.10.0` installed 2.7.0 and did not carry #907
(offline audit DEGRADED verdict) or #909 (prompt corpus in the wheel).

- **`Dockerfile` default pin bumped to `2.10.1` in the same commit as the version bump**,
  so the tag that publishes this version also builds it. `uses: DariuszNewecki/CORE@v2.10.1`
  installs `core-runtime==2.10.1`, which is 2.10.0 plus this changelog.
- The `v2.10.0` tag is not moved or recreated (`docs/release.md`: versions are immutable;
  mistakes ship as a new patch). Its GitHub Release is annotated as superseded for GitHub
  Action users only.

## [2.10.0] — 2026-09-18

### 🚦 Offline audit verdicts are truthful (#907)

- `core-admin code audit --offline` returns **DEGRADED** (`passed=false`, exit 1), never
  PASS, whenever a *blocking* rule could not be evaluated in stateless mode. Every skipped
  rule carries `enforcement` (blocking / reporting / advisory) and its reason in the JSON
  payload; `stats` gains `skipped_blocking_rules_count` / `skipped_blocking_rule_ids`. Text
  output names the skipped blocking rules under the verdict; `github-annotations` emits a
  `::warning` per skipped blocking rule. Skipped advisory/reporting rules stay visible without
  gating. "Not evaluated" is never counted or presented as "passed".
- The `core-audit-gate` GitHub Action / Docker image derives its `verdict` output from the
  audit's JSON result instead of the exit code, so DEGRADED is reported as DEGRADED — not FAIL.
  Unknown or malformed output fails closed (`ERROR`, exit 64).
- CORE's own CI gates on the JSON verdict: PASS and DEGRADED continue (DEGRADED with a
  warning and the skipped ids in the job summary), everything else fails closed.

### 📦 The prompt corpus ships in the wheel (#909)

- `pip install core-runtime` now carries the full prompt corpus as package data
  (`shared/_prompts/`, a byte-identical mirror of the repository's `var/prompts/`, enforced by
  a standing parity test). `PromptModel.load`, `PathResolver.prompt` and the external runner
  resolve **repository first, bundled second** — an adopter's own prompts always win, and a
  missing prompt still raises the existing clear `FileNotFoundError`. Proven from a clean
  virtualenv with no checkout and no `var/prompts/`.

### ⚠️ Compatibility note

- The `DRAFT` proposal status was retired (#885); proposals are now created in `PENDING`.
- The legacy body-contract and legacy-tag mechanisms were retired (`17ec2a42`).
- Neither was classified as a governed public-surface break under the current ADR-088 D5 /
  F-48.4 definition (no promoted Python public surface; no `/v1/` → `/v2/` wire bump), so this
  release is a minor bump. Consumers that used those internal or wire-visible values should
  review compatibility before upgrading.

### Also in this release

- 468 commits since 2.9.1 (2026-07-12), including the ADR-155…ADR-160 governance arc, the
  #895 external-run apparatus and its cold-run fixes, `linkage.no_orphan_ids`, and the
  production-readiness truth chain below. See `git log v2.9.1..v2.10.0`.

### 🧭 Production-readiness truth chain

A single, self-checking chain now carries CORE's production-readiness claim:
**URS definition → attestation manifest → generated public status.**

- **Definition and evidence separated.** `URS-production-readiness.md` is now the
  stable *definition* only — the inline "Current status" paragraphs (which had gone
  stale: #562/#671 closed, integration tests miscounted, `SECURITY.md` mis-described)
  and the subjective "8.5 / 10" score are removed. The verdict is binary:
  **`Production readiness: NOT ATTESTED`** until every gate holds.
- **New attestation manifest** (`.specs/attestations/production-readiness.yaml`)
  records the per-gate verdict, evidence, and blockers. A gate may read `met`/`mostly_met`
  only with dated, **human-signed** evidence — an AI-produced status is never an
  attestation. Enforced by `scripts/production_readiness.py` + a blocking CI job.
- **README status is generated**, not hand-maintained — it cannot silently drift from
  the manifest.
- **Gates revised 13 → 15**: G2/G9 de-duplicated (G9 → "enforcement integrity fails
  closed", modelling #820/#822), G5 → "mutation-lane equivalence and lifecycle safety"
  (ADR-154), G12 rescoped to the runtime trust boundary, plus new G14 (source
  reversibility) and G15 (release integrity).

### 🧹 Truth-surface consolidation

- README release badge → **2.9.1** (matching PyPI + the `v2.9.1` tag); coverage floor
  reconciled to the enforced **38** across Makefile/pyproject; `docs/release.md`
  corrected (PyPI project exists, PEP 621 `[project]` field, past 1.0).
- **Two pre-existing CI reds cleared** that had sat on `main` since the #820 demotions
  (07-21): the README rule-count drift (247 mapped + 8 advisory/mapping-exempt = 255)
  and a missing namespace classification for the Internal-Truthfulness paper.

---

## [2.9.1] — 2026-07-12

### 🐛 BYOR write-flow fixes (Phase 5 smoke-test follow-up)

Fixes arising from the `core-cli 1.0.1` release smoke test's Phase 5
write-flow exercise (`.specs/planning/CORE-CLI-2.9.0-Followups.md`).

- **Clean 4xx instead of a raw 500 on `onboard`/`promote` failures —
  `f17c7a8f`, `0a0d5701`.** Two distinct bugs, both server-side
  (`src/cli/logic/byor.py`, `src/api/v1/project_routes.py`): (1)
  `mkdir`/`shutil.copy2` and the pre-write `target_intent.exists()`
  overwrite-guard check could both raise a raw `OSError` (e.g. a
  permission-denied target path) that leaked straight into the HTTP
  response body as a 500; (2) `typer.Exit` is `click.exceptions.Exit` →
  `RuntimeError` in the installed Typer (0.16.1), **not** a `SystemExit`
  subclass, so `except SystemExit` in the API routes had never actually
  caught it — every known `byor.py` failure mode, not just this one, fell
  through to the generic 500 branch. Both routes now catch
  `(SystemExit, typer.Exit)`. Verified live against a restarted `core-api`.
- **F-1 (topology) closed — `8437c15e`.** `onboard`/`promote`/`scout --write`
  require the CLI and `core-api` to be co-located (ADR-054 D3: loopback-only,
  single-operator, no auth); documented in the API docstrings rather than
  built around, since a content-upload path would mean accepting writes to
  an arbitrary server-side path from an unauthenticated client.
- **`CORE_API_URL` now actually wired — `8437c15e`.** `CoreApiClient`
  (`src/api/cli/client.py`) advertised the env var everywhere but never read
  it; every call site does `CoreApiClient()` with no args, so it silently
  always used the hardcoded `127.0.0.1:8000` default. `base_url` now
  resolves explicit arg → `CORE_API_URL` → loopback default.
- **`docs/byor-quickstart.md` rewritten — `8437c15e`.** Had been broken for
  5 days (since the ADR-146 consumer/operator CLI split, `608d8f72`) —
  `onboard`/`scout` no longer exist under `core-admin`. Corrected to the
  `core-cli`/`core project` command surface and the real infra requirement
  (a reachable `core-api`; only `core-admin code audit --offline` is
  genuinely infra-free).

---

## [2.9.0] — 2026-07-12

### 🎯 OSS Runtime — Commercial Track Dissolved

Post-2.8.0 work completing the open-source extraction. CORE is now a pure,
auth-free governance runtime; authentication, multi-tenancy, and SaaS delivery
infrastructure live in `core-platform` (a separate repo).

#### OSS extraction

- **UAC extraction (ADR-124/132 successor) — `8a97e54e`.** JWT auth stack, 5-role
  model, `get_current_user`, `body.services.auth.*`, and `will.governance.auth_runner`
  moved to `core-platform`. CORE API is now unauthenticated at the runtime layer;
  auth is an operator/platform concern.
- **web/ dropped — `a349e8af` (ADR-125 successor).** SPA frontend belongs in
  `core-platform`, not the governance runtime.
- **Commercial track dissolved — `45ec53f9`.** All commercial-track references
  scrubbed from `.specs/` and `.intent/`; ADR-131/132 redacted. CORE is clean OSS.

#### Governance maturity (shipped post-2.8.0)

- **ADR-135 — Dual-mode generation.** `single_shot` and `iterative` code-generation
  modes; `IterativeCoderAgent` primitive live. `flow.build_test_for_symbol` v2.0.0.
- **ADR-139 — Type-safety at zero.** 435 → 0 mypy errors; `quality.type_safety`
  promoted to blocking.
- **ADR-140 — Cognitive-Write Separation.** Cognitive delegation and file mutation
  decoupled; governed write path enforced structurally.
- **ADR-142 — passive_gate attestation.** 7 previously unmapped passive-gate rules
  given declared attestation records.
- **ADR-090 — Cognitive roles structural enforcement.** Role taxonomy enforced at
  the AST level; stale role literals no longer pass audit.

#### Engineering health

- Smoke test suite: 93 pre-existing failures unmasked and cleared; 2987 passing.
- `governance.namespace.classification_complete`: 45 unregistered `.intent/` files
  backfilled into `namespace_manifest.yaml`.
- Vocabulary projection: stale `authoritative_paper` paths (`NorthStar`,
  `OptimizerWorker`) corrected in `CORE-Vocabulary.md` and `vocabulary.json`;
  `source_hash` resynced.

---

## [2.8.0] — 2026-06-30

### 🎯 Governed Delivery

The external-adoption surface opens and the governance machinery itself becomes governed.
BYOR users can now `pip install core-runtime` and run `project onboard` without a source
checkout. A full SaaS auth stack (JWT, refresh tokens, 5-role model, SPA frontend) makes
the platform accessible to external users. And CORE's own prompts, operator roles, and
command-exposure axis each acquire a governing rule set — closing the gap between what CORE
enforces on others and what it enforces on itself.

#### BYOR delivery — pip users can onboard

- **ADR-108 D3 — machinery floor in wheel (T3 closed).** The `core-runtime` wheel now bundles
  the machinery floor with a loader fallback. A `pip install` adopter can run
  `project onboard` end-to-end without a source-tree checkout.
- **BYOR quickstart.** A seven-step guide takes a naked machine from `pip install` to a
  PASS audit verdict. Docs updated to remove stale source-tree assumptions.
- **ADR-119 — Scout.** LLM-driven rule induction + human ratification (BYOR Path 1).
  `project scout <path>` observes an external repo's conventions, proposes rules, and
  writes `scout_inducted.json` only after per-rule governor confirmation.
- **ADR-111 — `project onboard` delivers the authored starter.** The command writes a
  four-rule constitution into `<target>/.intent/` directly; the previous generator path
  is removed.
- **ADR-123 — `--stage` airlock.** `project onboard --stage` redirects writes to
  `work/staged/<name>/`; `project onboard promote <path>` completes delivery.

#### SaaS delivery — auth stack

- **ADR-124 — User Access Control foundation.** bcrypt password hashing (cost 12), JWT
  access tokens (1 hr, HS256, httpOnly cookie), opaque refresh tokens (30 d, SHA-256
  stored), 5-role model (VISITOR / ANALYST / AUDITOR / ORG_ADMIN / PLATFORM_ADMIN), org
  + org membership tables, invitation flow, API key management, audit event log. 14 REST
  endpoints under `/auth/`. Sliding-window rate limiting on login/register/password-reset.
- **ADR-125 — SPA frontend scaffold.** Vite 8, React 19, TypeScript 6, Tailwind v4,
  shadcn/ui, TanStack Router v1 (file-based routing), TanStack Query v5, Orval v8 (typed
  API client from OpenAPI). Auth screens (login / register / forgot-password / reset).
- **ADR-132 — Governor authentication boundary.** Operator-tier routes (invite, promote,
  API key management) gated with `require_operator`; governor routes with
  `require_governor`. CLI session persistence + auth commands. ROUTER_EXPOSURE /
  `require_governor` agreement enforced as a blocking audit rule.
- **CORS narrowed** from `["*"]` to `settings.CORS_ORIGINS`; all `/v1/` routes gated with
  `Depends(get_current_user)`; `/health` and `/auth/*` remain public.
- **Resend transactional email.** `core-governance.com` domain verified; invitation and
  password-reset emails delivered. Graceful dev-mode degradation (tokens returned in
  response when `RESEND_API_KEY` absent).

#### Prompt governance

- **ADR-134 — Prompt content governance.** Three new blocking/reporting rules:
  `prompt.adr_anchor` (every prompt must cite a governing ADR), `prompt.registered`
  (prompts must appear in the governed registry), `prompt.drift` (content must not drift
  from the registered hash). `PromptDriftSensor` worker posts findings on each cycle.
  Five existing prompt manifests updated to carry `adr_anchor` and hash.

#### Governance machinery

- **ADR-133 — Symbol-granular test generation.** `TestGapEvaluator` targets individual
  public symbols rather than whole files; generated tests track symbol-level coverage.
- **ADR-131 — Governance Application Data Model.** Typed data model for governance
  applications built on CORE's finding + proposal surfaces.
- **ADR-130 — Constitutional artifact staging.** Governor-applied draft pattern:
  `var/drafts/` as a staging area before intent artifacts land in `.intent/`.
- **ADR-129 — Commit authorship integrity (D1/D2/D4/D5/D6).** All async git operations
  centralised in `GitService` sanctuary; staging-contamination detection; commit set
  derives from declared production output, not worktree diff.
- **ADR-128 — CoreContext DI typing.** Git, knowledge, and file-handler services promoted
  from `Optional` to mandatory DI fields; `CoreContext` construction now fails fast on
  missing services rather than silently deferring.
- **CommandExposure axis (#671).** Every CLI command and API endpoint carries an `exposure`
  field; accessibility overview generated from the registry.
- **Write-safety rails on directed AI-mutation path (#672).** `ExecutionPhase._execute_deterministic_split`
  propagates `write=False` correctly; non-interactive mutation paths gated.

#### Performance and infrastructure

- **Evaluation-level cache in `rule_executor` (#720, ADR-039 Option F).** Rule results
  are cached per `(rule_id, file_path)` within an audit cycle; redundant re-evaluation
  eliminated.
- **Keyset pagination (#699).** `proposals`, `decisions`, and `audit-runs` list endpoints
  switch from offset to keyset pagination; stable under concurrent writes.
- **Systemd watchdog pinger.** Reads `WATCHDOG_USEC`, pings `sd_notify(WATCHDOG=1)` at
  half the watchdog interval; prevents the 120-second SIGABRT restart cycle on loaded
  instances.
- **ToolRunner sanctuary + AuthRunner Will facade (#718/#719).** Subprocess and auth
  operations isolated into dedicated sanctuary modules in Will.

#### Security and bug fixes

- **`SECURITY.md` added.** Supported versions, vulnerability reporting process, disclosure
  contact, and known security boundaries documented at repo root.
- asyncpg cast fixes: `::jsonb` binding (`_log_event`), `:count` cast in `to_jsonb()`,
  `bindparam` replacement for `_query_recent_symbol_failures` (#721).
- `Depends` double-wrap fix on `require_governor` — `require_role()` returns a `Depends`
  already; unwrapping prevented a FastAPI startup crash.
- Rule evaluation failures now surface as `HIGH` findings on the blackboard rather than
  being swallowed silently.
- `parents[4]` replaced with `get_intent_repository().root.parent` in GRC services
  (fragile path arithmetic removed).

## Closes

- ADR-119, ADR-123, ADR-124, ADR-125, ADR-128, ADR-129, ADR-130, ADR-131, ADR-132,
  ADR-133, ADR-134
- #670 (CLI auth gap), #671 (CommandExposure axis), #672 (write-safety rails),
  #674 (ADR-108 D3 wheel packaging), #699 (keyset pagination), #718, #719, #720, #721

PyPI `core-runtime==2.8.0`; Docker `ghcr.io/dariusznewecki/core-engine:2.8.0`;
classifier `Development Status :: 4 - Beta`.

---

## [2.7.0] — 2026-06-14

### 🎯 Bounded Autonomy

The autonomous remediation loop becomes real *and* safe. CORE's daemon finds constitutional violations in its own codebase, proposes fixes, and executes approved ones — this release puts hard bounds around that capability so it can run unattended without escaping its lane.

#### Autonomy, bounded

- **ADR-106 — Sandboxed flow proposals.** Autonomous flow proposals execute in a hermetic git worktree; a failed remediation rolls back instead of reflowing the working tree. Closes the gap where flows skipped the per-action sandbox single actions already had (ADR-071).
- **ADR-107 — Declared-production commit set.** A flow commits only the files its steps declared as produced, not whatever the worktree diff happens to contain.
- **ADR-104 — Orphaned-claim reaper.** Claim lifecycle is process-scoped; a dead worker's claims are reclaimed under a lease (D8), so slow *live* workers are never reaped mid-run.
- **Remediation-attempt cap (#637).** A proposal that fails repeatedly is abandoned with attestations rather than retried forever (ADR-104 D9).
- **Test-generation loop unblocked end-to-end.** Risk compute reads governed `action_risk` instead of an executor-init overlay, and every generated test is sandbox-validated before it counts.

#### ADR-101 — Commit authorship integrity

A commit's diff must contain only bytes its author produced — constitutional, applied to every committer. Supersedes ADR-021's path-shaped guards: the commit set derives from production, not permission scope.

#### ADR-105 — `.specs/` document model

`.specs/` gains a typed, fail-closed document model with a forked vocabulary (`doctrine_tier`, distinct from `.intent`'s operational `authority`). 181 documents migrated to machine-readable headers; a structural validator enforces them.

#### Outward-facing — the open on-ramp

- **ADR-108 — Minimal starter-intent** for external adoption (a 4-rule authored starter vs the full 248-artifact `.intent`).
- One-command on-ramp (`install-core.sh`) plus a reviewer-reproducible consequence-chain demo.

#### Packaging & distribution

- **PEP 621 migration (#543).** `pyproject.toml` moves to the standard `[project]` table; license declared as the SPDX expression `MIT`.
- **Semver policy (#541).** An authoritative versioning contract (`.specs/planning/CORE-Semver-Policy.md`) anchored on ADR-086 D7 + ADR-088 D5.
- **`core-engine` Docker image (#539).** The Solo+ runtime image publishes to GHCR on every tag — `core-engine:X.Y.Z` exists if and only if `core-runtime X.Y.Z` is on PyPI (ADR-086 D7 iff invariant now satisfied).

#### Engineering health

Type-safety drain: mypy errors 756 → 547, including a DI construction-guarantee pass (#643) making `CoreContext`'s git/knowledge/file-handler services mandatory rather than Optional.

PyPI `core-runtime==2.7.0`; Docker `ghcr.io/dariusznewecki/core-engine:2.7.0`; classifier `Development Status :: 4 - Beta`.

## Closes

- #539 (core-engine Docker image + GHCR workflow), #541 (semver policy doc), #543 (PEP 621 migration)
- ADR-101, ADR-104, ADR-105, ADR-106, ADR-107, ADR-108

---

## [2.6.0] — 2026-06-02

### 🎯 Declared Surface

First release on the aligned PyPI/GitHub version track (ADR-088). The `core-runtime` package now publishes from a declared `__all__` rather than the unbounded source tree, and the runtime chokepoint that authorizes filesystem writes is observable per capability and per mode.

#### F-48.4 — Public Python API surface (#540)

The first explicit declaration of CORE's published Python contract per ADR-084 D4. `__all__` is declared in every top-level package; forks pin against this contract, and every symbol outside it is internal. Public surface: 6 symbols across 6 packages (`shared`'s `@atomic_action` extension contract plus `mind.run_stateless_audit`); `api`/`body`/`cli`/`will` export nothing until promoted via ADR.

#### ADR-079 D10 Stage 2 — Capability-scoped chokepoint at blocking

`governance.taxonomy.operational_capabilities_decorator_backing` promotes from reporting to blocking: every capability id in `.intent/taxonomies/operational_capabilities.yaml` must be backed by exactly one `@atomic_action`. Stages 3–5 (per-capability denial, `.intent`/`.specs` atomic swap, legacy `FileService` retirement) carry forward.

#### ADR-088 — Aligned PyPI/GitHub version track

`pyproject.toml`'s version and GitHub's release track agree from this release forward. The `v0.1.0`–`v0.1.6` PyPI tags were F-48 publish-bootstrap iterations — honest history, not a parallel `0.x` track, and no future `0.x` tags are created. The `v2.x` track is continued, not reset; the Beta classifier surfaces the residual SemVer concession (ADR-088 D2).

PyPI `core-runtime==2.6.0`; classifier `Development Status :: 4 - Beta`.

## Closes

- #540 (F-48.4 — public-vs-internal API distinction)
- ADR-079 D10 Stage 2, ADR-088

---

## [2.5.0] — 2026-05-12

### 🎯 Engine Integrity

Band D closed. CORE's governance engine is now constitutionally coherent: no enforcement logic lives in `src/`, no impact classification lives in decorators, no operational threshold lives as a hardcoded literal. The rules that govern autonomous behaviour are declared in `.intent/` and enforced from there.

This release closes the gap between a system that *behaves* constitutionally and one that *is auditable as* constitutional.

#### G4 — Governance in `.intent/` (closed)

**ADR-008 — `impact_level` constitutionalization.**
The field that determines whether a proposal auto-executes or requires human approval was declared in `@register_action()` Python decorators — governance logic in `src/`. Externalized to `.intent/enforcement/config/action_risk.yaml`, keyed by `action_id`. A loader at `shared.infrastructure.intent.action_risk` overlays the mapping at `ActionExecutor` init time. Any `action_id` absent from the mapping raises `ConstitutionalError` at startup. 23 actions registered; 22 decorator literals removed.

**ADR-040 — Operational config wiring campaign.**
32 categories of operational thresholds and scoring weights moved from hardcoded `src/` literals to `.intent/enforcement/config/operational_config.yaml`. 23 commits, 122 files touched, 113 `src/` files now importing `load_operational_config`, 48 typed frozen dataclasses backing every section. Enum ordinals, loop bounds, and loader fallback defaults explicitly exempted per ADR-040 exclusion list. Audit verdict held PASS throughout the campaign.

#### G2 — Convergence (closed)

**ADR-038 — Circuit-breaker on repeated proposal failures (#281).**
The autonomous loop previously had no protection against a systematic error producing unbounded proposal churn. The circuit-breaker trips on repeated failures against the same `(action_id, file)` signature within a configurable lookback window. Thresholds governed via `.intent/`; fallback constants are the fail-safe path only.

#### Path governance

**ADR-031 — No hardcoded runtime directory paths.**
A blocking `regex_gate` rule prevents any `src/` file from declaring raw `var/` path strings. All runtime path resolution routes through `PathResolver`. The 40 pre-existing findings surfaced by ADR-031 served as the training corpus for autonomous remediation; all resolved.

#### Autonomous loop integrity

- **ADR-033** — Flow→step parameter routing contract. Routing behaviour auditable from YAML without reading Python source.
- **ADR-035** — One proposal per `(action, file)` at a time. Eliminates parallel-proposal races on the same target.
- **ADR-036** — PathResolver exclusion from modularity enforcement.
- **ADR-037** — Flow refs exempt from per-file scoping rules.
- **ADR-039** — Per-cycle audit-input cache invalidation. Eliminates stale findings surviving across cycles.

#### Gate state after this release

| Gate | Meaning | Status |
|------|---------|--------|
| G1 — Loop closure | Round-trip autonomous fix demonstrated | ✅ |
| G2 — Convergence | Circuit-breaker; resolution rate > creation rate | ✅ closed |
| G3 — Consequence chain | Causality queryable end-to-end | ✅ |
| G4 — Governance in `.intent/` | No enforcement logic or thresholds in `src/` | ✅ closed |

Closes milestone 16 (Band D — Engine Integrity), 107 issues.

---

## [2.4.0] — 2026-05-01

### 🎯 Consequence Chain

Band B closed. CORE's autonomous-operation gate G3 (Consequence Chain) is materialized. The Finding → Proposal → Approval → Execution → File changes → New findings causality chain is now queryable end-to-end.

This release closes the operational form of the two-log problem — the gap between what was decided (action log) and what changed because of it (consequence log). Without that chain, autonomous operation cannot be audited, debugged, or trusted in regulated environments.

#### G3 — Consequence Chain (closed)

All six edges of the chain delivered:

- **Edge 1** — Finding ↔ Proposal linkage (`finding_ids` jsonb on `constitutional_constraints`).
- **Edge 2** — Approval attribution. `approved_by`, `approved_at`, `approval_authority` non-omittable; DB CHECK constraint enforced.
- **Edge 3** — Claim attribution via `claim.proposal` atomic action (ADR-017). CLI sentinel UUID distinguishes human-driven claims from autonomous worker claims.
- **Edge 5** — Execution → file changes. Orphan-commit detection via new `CommitReachabilityAuditor`; commit-message proposal-id prefix widened from 8 to 16 chars (ADR-019).
- **Edge 6** — File changes → new findings. `AuditViolationSensor` threads `causing_proposal_id`, `causing_commit_sha`, `cause_attribution` into every new finding payload.

Hygiene fix: `BlackboardService.update_entry_status` corrected as the fifth terminal-state write site (#135).

#### Decomposed crawler/embedder (ADR-018)

The autonomous repository-to-vectors path moves from a single composite worker to a decomposed pair: `repo_crawler` writes structural facts and enqueues work by zeroing `chunk_count`; `repo_embedder` dequeues, chunks, embeds, and upserts. The manual `core-admin dev sync --write` CLI path is preserved unchanged. ~1,640 artifacts embedded across six Qdrant collections post-activation.

#### Dashboard truthfulness (#173)

`core-admin runtime health` now renders workers with stale heartbeats as `stale`, not `active`. Previously the `_worker_colour` function graded by heartbeat age but the cell text was the raw status column, masking staleness in pipes and screenshots.

#### Gate state after this release

| Gate | Meaning | Status |
|------|---------|--------|
| G1 — Loop closure | Round-trip autonomous fix demonstrated | ✅ |
| G2 — Convergence | Resolution rate > creation rate, sustained | parked |
| G3 — Consequence chain | Causality queryable end-to-end | ✅ closed |
| G4 — Governance in `.intent/` | No enforcement logic in `src/` | 🔄 in progress |

Closes epic #110, milestone 14 (Band B — Consequence Chain).

---

## [2.3.0] — 2026-04-17

### 🎯 Governed Attribution

Intermediate release during the Band B campaign. Established the attribution write-path contracts and schema foundations that the consequence chain (v2.4.0) completed. ADR-015 coordination plan landed; sub-issue attribution edges (D1–D7) scoped and tracked.

---

## [2.2.2] — 2026-02-28

### 🎯 Self-Compliance & Hygiene Edition

**Historic milestone**: CORE successfully governed its own major refactoring cycle with **zero constitutional violations** maintained throughout.

#### Changed
- Completed deep modularity refactoring (4 big files → 17 focused single-responsibility modules)
- Hardened Mind/Will/Body separation (fixed layer leaks, tracing exclusions, race conditions)
- Switched planning to deterministic `passive_gate` (no more unnecessary LLM calls)
- Unified `IntentGuard.check_transaction` API for cleaner constitutional validation
- Major repository hygiene cleanup (removed `.archive/`, binary/temp files, updated `.gitignore`)

#### Removed
- Legacy `.archive/` directory
- Temporary refactor cast files (`core-refactor.cast`)
- Any leftover sensitive or unnecessary files

#### Notes
- Real self-governance in action: the constitutional runtime actively flagged issues during development
- Technical debt reduced further, codebase now even cleaner and more maintainable
- Ready for next leap toward A3 strategic autonomy

---

## [2.2.1] — 2026-01-26

### 🎯 Modularity Refactoring — Constitutional Debt Elimination

This release achieves **zero constitutional violations** through systematic modularity refactoring and establishes **DRY-by-design** infrastructure for validation and path operations.

### Fixed

#### Constitutional Compliance

* **Zero Violations Achieved** (2026-01-26)
  - Eliminated last modularity violation (proposal_repository: 63.6 → compliant)
  - 100% compliance with modularity.refactor_score_threshold (all files < 60)
  - Technical debt reduction: 46% (13 warnings → 7 warnings)
  - Refactored 4 high-complexity files into 17 focused modules

#### Modularity Refactoring

* **proposal_repository.py** → 4 modules (63.6 → <35 per module)
  - `proposal_repository.py`: Pure CRUD operations (130 lines)
  - `proposal_mapper.py`: Domain/DB conversion (150 lines)
  - `proposal_state_manager.py`: Lifecycle transitions (160 lines)
  - `proposal_service.py`: High-level facade (120 lines)

* **validate.py** → 3 modules (51.6 → <25 per module)
  - `intent_schema_validator.py`: Pure validation logic (180 lines)
  - `policy_expression_evaluator.py`: Safe expression evaluation (120 lines)
  - `validate.py`: Thin CLI layer (70 lines)

* **intent_guard.py** → 4 modules (55.8 → <30 per module)
  - `rule_conflict_detector.py`: Constitutional conflict detection (120 lines)
  - `path_validator.py`: Path-level validation (180 lines)
  - `code_validator.py`: Generated code validation (90 lines)
  - `intent_guard.py`: Thin coordinator (150 lines)

* **complexity_service.py** → 4 modules (50.3 → <25 per module)
  - `capability_parser.py`: Capability tag extraction (60 lines)
  - `refactoring_proposal_writer.py`: Constitutional proposal creation (90 lines)
  - `capability_reconciliation_service.py`: AI-powered reconciliation (100 lines)
  - `complexity_service.py`: Thin orchestrator (140 lines)

### Added

#### DRY Infrastructure

* **constitutional_validation.py** - Standardized validation result models
* **path_utils.py** - Reusable file discovery and pattern matching
* **policy_resolver.py** - Constitutional path compliance

### Changed

* Single Responsibility Principle enforced across all refactored modules
* Separation of Concerns: clear boundaries between CRUD, validation, coordination, and execution

### Performance & Metrics

| Metric | Before | After |
|--------|--------|-------|
| Constitutional violations | 1 | 0 ✅ |
| Technical debt warnings | 13 | 7 (−46%) |
| Avg responsibilities/file | 4–5 | 1–2 |
| Total new modules | — | 17 |

---

## [2.2.0] — 2026-01-08

### 🎯 Universal Workflow Pattern — The Operating System

This release establishes the **foundational architecture for autonomous operations at scale**. CORE now has a universal orchestration model that closes all loops, enables self-correction everywhere, and provides the substrate for fully autonomous conversational operation.

### Added

#### Constitutional Architecture

* **INTERPRET Phase — 6th Constitutional Phase**
* **Dynamic Phase Registry** — phase discovery from constitutional definitions, not hardcoded imports
* **Universal Workflow Pattern** (`INTERPRET → ANALYZE → STRATEGIZE → GENERATE → EVALUATE → DECIDE`)

#### Component Types Formalized

* Interpreters, Analyzers, Evaluators, Strategists, Orchestrators — all defined with constitutional phase boundaries
* `ComponentResult` contract — universal return structure with confidence scoring

### Changed

* `core` CLI positioned as primary conversational interface
* `core-admin` CLI positioned as developer tooling
* Component phases given strict constitutional boundaries

---

## [2.1.0] — 2025-01

### 🎯 Consolidation Release — Governance First

Stabilisation, credibility, and enforcement depth. Transition from capability discovery to governance consolidation.

### Added

* Enforcement coverage tracking as first-class governance signal
* Explicit distinction between declared vs enforced constitutional rules
* Formalisation of A2 Governed Autonomy (coverage-bounded)

### Changed

* Reframed A2 status from "achieved" to "governed and bounded"
* Tightened language around autonomy, authority, and responsibility

---

## [2.0.0] — 2024-11-28

### 🎯 Major Milestone: A2 Governed Code Generation (Foundational)

First operational realization of A2 autonomy: the ability to autonomously generate new code under constitutional governance, with semantic awareness and enforced constraints.

### Added

* **CoderAgent v1** — context-aware autonomous code generation (70–80% success)
* **Semantic Infrastructure** — 500+ symbols vectorized, 60+ module anchors
* **Constitutional Audit System** — continuous validation with violation tracking
* **Micro-Proposal Loop** — autonomous remediation proposals (governed)
* **PostgreSQL Knowledge Graph** — symbols and relations as SSOT
* **Vector Store Integration** — semantic search over code and policies

---

## [1.0.0] — 2024-10-01

### 🎯 Major Milestone: A1 Self-Healing Autonomy

Initial public release establishing governed self-healing as a first-class capability.

### Added

* Autonomous docstring generation, header and metadata compliance, import organisation
* Mind–Body–Will architecture
* Constitutional governance via `.intent/`
* `core-admin` CLI with constitutional audit commands

---

## Autonomy Levels (Reference)

* **A0 — Self-Awareness**: Knowledge graph, symbol discovery ✅
* **A1 — Self-Healing**: Autonomous compliance and drift repair ✅
* **A2 — Governed Generation**: Code generation under enforced rules ✅
* **A3 — Governed Autonomy**: Daemon finds, proposes, and fixes violations unattended ✅ current
* **A4 — Self-Replication**: CORE generates CORE.NG from its own understanding of itself 🔮

---

[Unreleased]: https://github.com/DariuszNewecki/CORE/compare/v3.4.6...HEAD
[3.4.6]: https://github.com/DariuszNewecki/CORE/compare/v3.4.5...v3.4.6
[3.4.5]: https://github.com/DariuszNewecki/CORE/compare/v3.4.4...v3.4.5
[3.4.4]: https://github.com/DariuszNewecki/CORE/compare/v3.4.3...v3.4.4
[3.4.3]: https://github.com/DariuszNewecki/CORE/compare/v3.4.2...v3.4.3
[3.4.2]: https://github.com/DariuszNewecki/CORE/compare/v3.4.1...v3.4.2
[3.4.1]: https://github.com/DariuszNewecki/CORE/compare/v3.4.0...v3.4.1
[3.4.0]: https://github.com/DariuszNewecki/CORE/compare/v3.3.0...v3.4.0
[3.3.0]: https://github.com/DariuszNewecki/CORE/compare/v3.2.0...v3.3.0
[3.2.0]: https://github.com/DariuszNewecki/CORE/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/DariuszNewecki/CORE/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/DariuszNewecki/CORE/compare/v2.16.1...v3.0.0
[2.16.1]: https://github.com/DariuszNewecki/CORE/compare/v2.16.0...v2.16.1
[2.16.0]: https://github.com/DariuszNewecki/CORE/compare/v2.15.2...v2.16.0
[2.15.2]: https://github.com/DariuszNewecki/CORE/compare/v2.15.1...v2.15.2
[2.15.1]: https://github.com/DariuszNewecki/CORE/compare/v2.15.0...v2.15.1
[2.15.0]: https://github.com/DariuszNewecki/CORE/compare/v2.14.5...v2.15.0
[2.14.5]: https://github.com/DariuszNewecki/CORE/compare/v2.14.4...v2.14.5
[2.14.4]: https://github.com/DariuszNewecki/CORE/compare/v2.14.3...v2.14.4
[2.14.3]: https://github.com/DariuszNewecki/CORE/compare/v2.14.2...v2.14.3
[2.14.2]: https://github.com/DariuszNewecki/CORE/compare/v2.14.1...v2.14.2
[2.14.1]: https://github.com/DariuszNewecki/CORE/compare/v2.14.0...v2.14.1
[2.14.0]: https://github.com/DariuszNewecki/CORE/compare/v2.13.0...v2.14.0
[2.13.0]: https://github.com/DariuszNewecki/CORE/compare/v2.12.1...v2.13.0
[2.12.1]: https://github.com/DariuszNewecki/CORE/compare/v2.12.0...v2.12.1
[2.12.0]: https://github.com/DariuszNewecki/CORE/compare/v2.11.0...v2.12.0
[2.11.0]: https://github.com/DariuszNewecki/CORE/compare/v2.10.2...v2.11.0
[2.10.2]: https://github.com/DariuszNewecki/CORE/compare/v2.10.1...v2.10.2
[2.8.0]: https://github.com/DariuszNewecki/CORE/compare/v2.7.0...v2.8.0
[2.7.0]: https://github.com/DariuszNewecki/CORE/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/DariuszNewecki/CORE/compare/v2.5.0...v2.6.0
[2.5.0]: https://github.com/DariuszNewecki/CORE/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/DariuszNewecki/CORE/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/DariuszNewecki/CORE/compare/v2.2.2...v2.3.0
[2.2.2]: https://github.com/DariuszNewecki/CORE/compare/v2.2.1...v2.2.2
[2.2.1]: https://github.com/DariuszNewecki/CORE/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/DariuszNewecki/CORE/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/DariuszNewecki/CORE/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/DariuszNewecki/CORE/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/DariuszNewecki/CORE/releases/tag/v1.0.0
