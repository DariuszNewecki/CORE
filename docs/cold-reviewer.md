# Cold-reviewer Path

If you want to see CORE govern code in CI without installing anything locally, the shortest path is to add CORE as a GitHub Action and open a pull request.

**One honest prerequisite, stated up front:** the Action audits your repo against the `.intent/` constitution **in that repo** (see below). If your repo doesn't have one yet, scaffold it first — then come back here.

**Govern your own repo (BYOR — Bring Your Own Repository).** Two commands bootstrap a fitted
constitution into your repo. Both are `core-cli` commands (`pip install core-cli`) that talk to a
**running CORE API** — the API needs Postgres + Qdrant behind it (ADR-146). There is no offline
`onboard` today; the [BYOR quickstart](byor-quickstart.md) covers standing the API up.

**Step 1 — Deliver the machinery floor** (schemas, taxonomies, enforcement config):

```bash
core project onboard <path-to-your-repo> --write
```

**Step 2 — Induce and ratify rules** (LLM reads your source, proposes candidates, you confirm each):

```bash
core project scout <path-to-your-repo> --write
```

`project scout` proposes fitted rules when an LLM resource is configured. Without one it presents a curated menu of four
universal rules for you to accept, reject, or adjust — ratification is always required.
Dry-run (no `--write`) previews what would be written in either command. Once both steps are
done, add the workflow below and open a pull request.

Already have a `.intent/`? A ready-made rule pack needs no API: `pip install core-runtime`, then
`core-admin project adopt-pack core/starter-python --write` inside the repo.

To run the full loop locally on CORE itself in one command, see [Getting Started](getting-started.md) (`./install-core.sh`).

---

## What you'll see

CORE reads the `.intent/` directory in your repo, runs the constitutional rules declared there against your `src/` (or whichever paths your rules scope), and posts findings inline on the pull request as GitHub annotations. A failing severity threshold blocks the check; merge protection is yours to configure.

No daemon runs. No database is provisioned. The action is the stateless audit path — Audit tier per ADR-086 D1.

---

## Minimum setup

Your repository needs a `.intent/` directory at the root. If you don't have one, `pip install core-runtime` and run `core-admin project init . --write --yes` and then `core-admin project adopt-pack core/starter-python --write` in the repository. Init delivers `.intent/` with no rules (the audit answers ERROR until a pack is adopted) and the workflow.

`core-admin project init . --write --yes` (and `project new`) writes this workflow for you, pinned to the installed release. To add it by hand, put it at `.github/workflows/core-audit.yml`:

```yaml
name: CORE audit

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: DariuszNewecki/CORE@v3.4.5
        with:
          severity: block
```

Open a pull request that touches a file your rules scope. The check runs, annotates findings on the diff if any exist, and exits with `verdict=PASS` or `verdict=FAIL`.

---

## Inputs

| Input | Default | Notes |
|---|---|---|
| `intent-path` | `.intent/` | MVP supports the default only. Custom paths exit with a clear error. |
| `severity` | `block` | One of `block`, `high`, `medium`, `low`, `info`. Findings below this threshold are suppressed. |
| `format` | `github-annotations` | One of `github-annotations`, `json`, `text`. Other formats are useful when piping the action's logs. |

The action emits one output:

- `verdict` — `PASS` (no findings at severity, every blocking rule evaluated, and the `.intent/` evaluated is the committed law), `DEGRADED` (compliance is unknown, not passed — a *blocking* rule could not be evaluated offline or crashed, a rule that requires an enforcement mapping has none, or the `.intent/` evaluated differs from the committed law, and no rule proved a violation; exit 1), `FAIL` (a blocking finding a rule proved, even when another rule could not run), or `ERROR` (internal failure, or the audit produced no recognisable verdict). The verdict is derived from the audit's JSON result, never from the exit code alone. These meanings are the same for every repository: they come from the CORE package, and your `.intent/` can make them stricter but not weaker (ADR-005 Amendment 2026-10-06).

### Rules a pull request loosens

On a pull request the action also compares `.intent/` with the base branch and lists every rule the change loosens, each as a warning on the file that does it and all of them in the job summary:

- a rule removed, or lowered (blocking to reporting);
- an exclusion added, or the files a rule covers narrowed;
- an enforcement mapping removed;
- a check changed, such as a length limit raised from 400 to 4000. The comparison cannot tell which way a check moved, so it is listed as "may narrow what it finds";
- a symbol added to the dead-code baseline, or its end date moved later.

A rule moved to another file is not listed, unless it is loosened on the way. The list never changes the verdict or the exit code: a person decides. It says "none" when nothing was loosened, and "not compared", with the reason, when the base commit could not be read. The default `actions/checkout` is enough; the action fetches the one commit it needs with the credential the checkout left. With `persist-credentials: false` on a private repository, set `fetch-depth: 0`.

Outside the action: `core-admin code audit --offline --base main`.

---

## Ref stability

Pin the Action to a release tag (`@v3.4.5` above) for reproducible CI. Each tag's `Dockerfile` installs the `core-runtime` release of the same version, so the tag fixes the audit engine too. `@main` follows unreleased changes and can change behaviour between runs. Tags before `v2.10.1` bundled an older engine (2.7.0) than their name suggests — do not pin to them.

---

## Plain `docker run` (no CI required)

If you'd rather observe the audit in your local terminal without setting up a GitHub workflow, pull the published image and mount your repository at `/workspace`:

```bash
docker run --rm \
  -v "$PWD:/workspace" \
  ghcr.io/dariusznewecki/core-audit-gate:latest
```

Output defaults to plain text. Override `CORE_SEVERITY` or `CORE_FORMAT` as env vars:

```bash
docker run --rm \
  -e CORE_SEVERITY=high \
  -e CORE_FORMAT=json \
  -v "$PWD:/workspace" \
  ghcr.io/dariusznewecki/core-audit-gate:latest
```

The image is the same binary as the GitHub Action; the only difference is the output format default (`text` vs `github-annotations`) and the workspace mount point (`/workspace` vs `/github/workspace`). Exit codes are identical.

---

## Known limits

As of v3.4.1, checked against the source at `main` `93cbdebc` on 2026-12-22. Real findings
that show several of these: [Violation gallery](demo/violation-gallery.md).

**The action**

- `intent-path` other than `.intent/` is rejected; file an issue if you need a non-default path.
- `github-annotations` output renders cleanly only inside GitHub's UI. If you run the action's logic outside CI, override `format` to `text` or `json`.

**The audit and the law**

- **The law is protected by process, not made immutable.** An agent may
  propose changes to `.intent/`. In CORE's own repository such a pull request
  merges into `main` on green checks like any other; CI checks that the law
  loads and validates (`law check-tree`, `constitution validate`), not what it
  says. What runs live is gated by a human-approved promotion of `main` to
  `live`, whose summary lists host and law changes under "Look at these first"
  (ADR-171). This is by design.
- **The audit does not judge the law.** It judges code against the law; a
  change that weakens a rule (blocking to reporting, a new exclusion) is not
  an audit finding and no CI check fails on it. On a pull request the action
  lists the rules the change loosens (above), and `code audit --offline --base`
  does the same anywhere; that is information, and the pull request can still
  be merged. The list covers rules, enforcement mappings and the dead-code
  baseline, not other files under `.intent/`, and not a later end date on an
  existing governed exclusion. `core-admin law apply` computes
  such changes and marks a lowered enforcement level as WEAKENING (ADR-170),
  but only one route uses it to stop a change. Law proposed through
  `law apply` needs the governor's typed approval. Law that arrives through a
  merged pull request and an approved promotion is installed by the deploy
  with `law apply-merge`: the merge counts as the approval and nothing waits
  on WEAKENING there. The promotion summary computes the same warnings
  before the deploy and lists them first, under "Rules this promotion
  weakens or exempts code from", together with new exemptions (a governed
  exclusion, a symbol added to the dead-code baseline, a source file that
  newly declares `CORE_ROLE`); it says "none" when there are none. On that
  route the law gate is still the human reading the promotion, but the
  weakening is now in front of them. Every dead-code exemption now carries a
  reason, and an end date while its question is open; other exemptions that
  existed before this check may still lack both (#1392).
- **Modularity is a heuristic.** `modularity.needs_refactor` counts import
  "concern areas" by substring match on import names and flags more than 3;
  `modularity.needs_split` counts lines and matches regular expressions over the
  file's text. Both can over-match (gallery entry 2). No semantic check is
  active: `modularity.unix_philosophy`, an LLM-judged rule, is not part of the
  law.
- **Rule calibration is incomplete.** Many reporting rules have no test that
  shows them firing (#1349), and several rules count as mapped to a fix while
  the mapped action is a stand-in (#1393). Most rules have no automatic fix and
  route to a human. Static checks guess: `purity.no_dead_code` wraps vulture at
  60% confidence and cannot see a call from a script outside `src/` or by
  name; such a symbol is listed, with its reason, in
  `.intent/enforcement/config/dead_code_baseline.yaml`.
- **The offline audit judges the law committed at `HEAD`.** If `.intent/` has
  uncommitted changes, the verdict is never PASS: DEGRADED, or FAIL when a
  blocking rule found a violation.

**What `pip install` does not give you**

- Recording findings, proposing fixes, CORE's own loop and changes submitted
  for approval need the full runtime: PostgreSQL, Qdrant, Docker with Compose v2
  and a clone ([Run the full runtime](getting-started.md)).
- The modules that come with CORE check code; anything else plugs in (ADR-175). The GRC catalogs, the record and
  gap-analysis commands and the pharma example still ship; the four engines that
  do not audit code leave CORE at 4.0 with the gap-analysis command (ADR-178). The record command stays (ADR-175).

---

## What this proves

A successful CORE audit on your repo demonstrates three structural claims simultaneously:

1. The rules declared in your `.intent/` were loaded, parsed, and evaluated by named engines (`ast_gate`, `glob_gate`, etc.).
2. Findings, if any, name the rule that produced them — not a generic linter category.
3. The exit code is deterministic from the result: severity threshold met → fail; a blocking rule not evaluated → degraded (never reported as pass); no findings and full blocking coverage → pass; internal failure → error. No silent passes.

This page lets you observe that evaluation path without standing up the full runtime.
