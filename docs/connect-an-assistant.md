# Connect your AI assistant

Your coding assistant (Claude Code, Cursor, or any other that speaks MCP) can
ask CORE about your project instead of guessing, check its own change
before it commits, and submit it to CORE as a proposal that only you can approve. CORE answers from your project's law and decision history,
with sources, and says plainly what it did not check.

The server runs locally, started by the assistant itself. The law, decision and
verdict tools need no database, no API and no other service: the `core-runtime`
package is enough. Submitting a change and `core_status` need a running CORE
(see [Run the full runtime](getting-started.md)).

## What the assistant gets

| Tool | Question it answers |
|---|---|
| `law_rules` | Which rules are in force (optionally one pack or id prefix), how strict each is, and what checks it? |
| `law_rule` | What does this rule say, how is it enforced, and where is it declared? |
| `law_can_write` | May I write this path? What the law says, and what actually enforces it. |
| `decision_adr` | What did this architecture decision record (ADR) decide? |
| `decision_adrs` | Which ADRs exist (optionally only the accepted ones)? |
| `change_verdict` | Does my current change break a blocking rule? |
| `validate_change` | Does my patch pass CORE's full checks? (starts a check run; a few minutes) |
| `submit_change` | If it passed, record it as a pending proposal for the governor. |
| `core_status` | Is the running CORE healthy: workers, open findings, live proposals? (needs a running CORE; otherwise answers `available: false`) |

Seven tools only read. Two, `validate_change` and `submit_change`, ask CORE to check a change and to record it as a pending proposal. None can approve, waive, or act as the governor.

Which path a change takes: with only the package installed (no running CORE), the assistant calls `change_verdict` and commits only if it is not BLOCKED; the full audit then runs on the pull request through CORE's GitHub Action (`core-admin project init` sets it up). Only a project that runs CORE (its API) uses `validate_change` and `submit_change`, which turn the change into a proposal you approve instead of a direct commit.

The same answers are available from the shell, which is the quickest way to
see what the assistant will see:

```bash
core-admin law list
core-admin law show starter.no_bare_except
core-admin law check .intent/rules/packs/core_starter_python.json
core-admin decisions list --status accepted
core-admin code verify
```

## What you need

- `core-admin` on your `PATH` in the shell you start the assistant from: the
  assistant runs `core-admin` itself. Everyone who uses the committed
  `.mcp.json` needs the same.
    - **In your own project:** `pipx install core-runtime` (then `pipx ensurepath`)
      works in every shell; get pipx first with `sudo apt install pipx` on
      Debian/Ubuntu. In a virtual environment, `pip install core-runtime` puts it
      there only while that environment is active.
    - **In a CORE checkout** (a [full install](getting-started.md)): it is already
      in CORE's environment. Start the assistant with `poetry run claude`.
- A project with a `.intent/` directory. To start one, see
  [Start a governed project](start-a-project.md) or
  [Add a rule pack](adopt-a-pack.md).

## Claude Code

**In a CORE checkout there is nothing to add:** `.mcp.json` is already there. Start
`poetry run claude` in the checkout and approve the `core` server when it asks.
(`claude mcp add` would only answer that `core` already exists.)

In your own project, from its root:

```bash
claude mcp add --scope project core -- core-admin mcp run
```

This writes a `.mcp.json` file at the project root; commit it, so everyone
who works on the repository gets the same setup. Its content is equivalent
to this (your Claude Code version may lay it out differently, for example
with `"env": {}` added):

```json
{
  "mcpServers": {
    "core": {
      "type": "stdio",
      "command": "core-admin",
      "args": ["mcp", "run"]
    }
  }
}
```

The next time you start `claude` in the project, it asks once whether to
trust the `core` server. That approval is yours to give; `claude mcp list`
shows the server as pending until you do. To use it only yourself, leave out
`--scope project`: Claude Code then keeps the entry in your own settings.

Non-interactive runs (`claude -p`, scripts, CI) cannot answer a permission
prompt, so each `core` tool is refused until you allow it. Put the prompt
directly after `-p` and the list after it:

```bash
claude -p "Run change_verdict on my current change before I commit." \
  --allowedTools "mcp__core__law_rules,mcp__core__law_rule,mcp__core__law_can_write,mcp__core__decision_adr,mcp__core__decision_adrs,mcp__core__change_verdict,mcp__core__core_status"
```

This list leaves out `validate_change` and `submit_change`, so a non-interactive run cannot submit a change unless you add them.

**How it finds a running CORE.** Nothing to set in the usual cases: `core-admin mcp
run` uses the socket for assistants on a server with separate accounts, or else the
one `install-core.sh` made in the checkout it serves. If CORE runs elsewhere, for
example because you work in a second worktree, name its socket before you start the assistant:

```bash
export CORE_API_URL="unix:///absolute/path/to/CORE/var/run/core-api.sock"
```

## Other assistants

Any MCP client can start the server over stdio. Configure:

- **command:** `core-admin`, or its absolute path (for example
  `/path/to/.venv/bin/core-admin`) when the client is not started from a shell
  where `core-admin` is on `PATH`
- **arguments:** `mcp run --repo /path/to/your/project`

`--repo` names the project to serve. Without it, the server serves the project
around its working directory, which is enough for assistants that start it in
the project root.

## Propose a change

With a running CORE, the assistant can take a change to the repository CORE runs on
(its own checkout) all the way to a commit that you approve:

1. **Check.** `validate_change` runs CORE's full checks on the patch (a few minutes).
   The change needs a test that covers it: when no test runs, the check fails. A
   change to documentation alone therefore cannot go this way; commit it yourself.
2. **Submit.** `submit_change` records it as a pending proposal, naming who produced it
   and why (an issue, an ADR or your request).
3. **Approve.** The background daemon first makes sure the change still applies, within
   about a minute; until then the proposal is not listed and cannot be approved. So
   have CORE's background work running (`make daemon-start` in the CORE checkout, or `./start.sh` after a bare
   install). Then, from your own account, over CORE's Unix
   socket ([Turn on your approvals](getting-started.md#turn-on-your-approvals)):

    ```bash
    export CORE_API_URL="unix://$(pwd)/var/run/core-api.sock"
    poetry run core proposals list
    poetry run core proposals show <id>
    poetry run core proposals approve <id>     # asks you to type the short id
    ```

4. **Commit.** The daemon applies the approved change and commits it, with the assistant
   as author and CORE as committer. If another commit landed after the check, the change
   can no longer run: `approve` refuses it, or, when the commit lands after your approval,
   `core proposals list` and `show` say that it was not carried out. Have the assistant check
   and submit it again, then approve the new proposal.

Nothing lands without step 3. An assistant with its own OS account is refused there (403);
one that runs as you is not, and the approval's record says so.

**Where the change's code runs.** The checks run the change's own code. A server with
separate accounts runs it in a sandbox service whose account holds nothing, and accepts no
other result. A normal install has one account, yours, so the code runs as you. CORE
accepts that only when `/etc/core/principals.yaml` says `mode: solo`, and says so where
you decide: under *Risk Assessment* in `core proposals show` and `approve`.

## What the answers mean

- **Sources and limits.** Every law and decision answer names the files it
  came from and states what it does not establish. A rule or ADR that does
  not exist is answered as *unknown*, never guessed.
- **The verdict is feedback, not a pass.** `change_verdict` judges the
  changed files against the per-file rules and answers `BLOCKED`,
  `CLEAR_IN_SCOPE`, `NO_CHANGES` or `NOT_EVALUATED` (nothing could be judged,
  for example a project with no rules yet). It lists every rule it did not
  evaluate, such as whole-repository checks. It never says PASS: only the full
  audit (`core-admin code audit`, in your commit hook or CI) does.
- **Detected, not prevented.** CORE does not stop an assistant from editing
  files directly. `law_can_write` says so for protected paths: CORE refuses
  such writes on its own write path and detects them in every audit, and a
  protected branch with required checks keeps them from landing.
