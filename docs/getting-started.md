# Run the Full Runtime

This page installs and runs the **full CORE runtime** from a clone: PostgreSQL, Qdrant,
the API and the autonomous daemon. It is the path for running the whole thesis —
encounter → audit → remediate → verify — and the prerequisite for
[governing your own repository](byor-quickstart.md) and [GRC gap analysis](grc-gap-analysis.md).

If you only want to audit code against rules, you need none of it: see
[Start a governed project](start-a-project.md), which needs only Python.

## Requirements

| Requirement | Version / state |
|-------------|-----------------|
| Operating system | **Linux**, tested on Ubuntu; checked by the installer. macOS and Windows are not supported: approvals rely on the Linux kernel telling CORE which account is calling (`SO_PEERCRED`) |
| Python      | **3.12+** — hard floor, checked by the installer |
| Docker      | Docker Engine with **Compose v2**, daemon **running** and reachable by your user |
| Poetry      | installed and on `PATH` |
| PostgreSQL  | ≥ 14 — provided by Docker on the default path |
| Qdrant      | 1.18 — provided by Docker on the default path |

**Models.** The offline audit and the consequence-chain demo need no model. Search
(`vectors rebuild`, context builds) needs an **embedding model**, and code and test
generation need a **chat model**. The installer sets both up for you, by default with
[Ollama](https://ollama.com/download) on this machine; see [Configure a model](#configure-a-model)
for another server, an API key, or doing it later.

### Prerequisites on a fresh Ubuntu 24.04

A fresh VM has none of the above except Python. One command per prerequisite, each
followed by the same check `install-core.sh` performs:

```bash
# Python 3.12+ (Ubuntu 24.04 ships 3.12)
python3 --version

# git, to clone CORE
sudo apt-get update && sudo apt-get install -y git

# Docker Engine + Compose v2, daemon running
sudo apt-get install -y docker.io docker-compose-v2
sudo systemctl enable --now docker
docker compose version

# Let your user reach the Docker daemon, then start a NEW login session
# (log out and back in; `newgrp docker` works for the current shell only)
sudo usermod -aG docker "$USER"
docker info

# Poetry, on PATH
sudo apt-get install -y pipx
pipx install poetry
pipx ensurepath   # edits your shell rc files: open a new terminal afterwards
poetry --version
```

`pipx ensurepath` only takes effect in new shells. In a non-login or scripted shell, add
`export PATH="$HOME/.local/bin:$PATH"` before running the installer. These are the commands
a blank observer used on a fresh Ubuntu 24.04 VM in the 2026-09-20 newcomer test (#913).
Other distributions: follow [Docker Engine](https://docs.docker.com/engine/install/) and
[Poetry](https://python-poetry.org/docs/#installation), then run the same checks.

---

## Installation

> **Upgrading an existing database?** Since 2.10.2 the upgrade path is supported and
> operator-run: see [Upgrade a CORE database](upgrading.md). CORE never migrates a database on its own; `install-core.sh` and every service start
> check the schema state read-only and refuse to run against a database that is not current.

**One command** (recommended). Clone, then run the installer — it checks
prerequisites, installs dependencies, starts the services, applies the schema,
and finishes by **offering** the opt-in consequence-chain demo (it never runs
it for you):

```bash
git clone https://github.com/DariuszNewecki/CORE.git
cd CORE
./install-core.sh
```

If that succeeds you can skip to [Key Commands](#key-commands) — CORE is running.
The rest of this section is the same path, done by hand.

**What a healthy fresh install looks like.** The installer's offline audit ends with
`verdict PASS`. Two reporting rules that need the knowledge graph are skipped offline;
they block nothing. Without a model set up you will also see one line saying no LLM
is configured and that LLM-checked rules use a stub. That is not a fault for the
audit; search and code generation need the models in [Configure a model](#configure-a-model). To see
CORE's internal start-up detail on any command, set `LOG_LEVEL=DEBUG`.

### See CORE govern itself (opt-in)

When you want the guided proof, run the isolated demonstration explicitly. It
needs Docker but **no** LLM key, and runs entirely inside a disposable clone and
disposable, loopback-only Postgres + Qdrant — your checkout, git index, database,
and daemon are never touched:

```bash
poetry run core-admin demo consequence-chain
```

It asks for one confirmation before it creates anything. In a non-interactive shell
(CI, `ssh host cmd`, an agent-driven terminal) add `--simulate-confirmation`; the
report records the confirmation as simulated.

In one run it seeds a real `linkage.assign_ids` violation, lets the real sensor,
remediator, proposal route, and executor find → propose → auto-approve (as
*policy-safe*, not "human approved") → fix → verify it, then prints the exact
recorded chain and re-audits clean. It **fails closed**: every link is asserted
and any missing one exits non-zero. See the [`demo`](cli-reference.md) command
reference for options (`--output`, `--keep-workspace`, `--simulate-confirmation`,
`--timeout-seconds`), exit codes, and cleanup.

### Manual installation

```bash
git clone https://github.com/DariuszNewecki/CORE.git
cd CORE
poetry install

cp .env.example .env
# Edit .env: set DATABASE_URL / QDRANT_URL if they differ from the defaults.
# Models are not configured in .env; see "Configure a model" below.
```

---

## Start the Services

CORE requires PostgreSQL and Qdrant running before any commands execute. The
bundled `docker-compose.yml` provides both:

```bash
# Start Postgres + Qdrant
docker compose up -d
```

Create the schema in the fresh `core` database. `src/shared/_migrations/schema.sql` is
the canonical schema for a **fresh** install. (A migration ledger — `src/shared/_migrations/infra/migrations/manifest.yaml`
+ `core._migrations` — the migration ledger; a fresh `schema.sql` load seeds it completely, and
an upgraded database reaches the same ledger through the procedure below.)

```bash
# Apply the canonical schema to the empty database (runs psql inside the container,
# so you don't need a psql client on the host)
docker compose exec -T postgres psql -U postgres -d core < src/shared/_migrations/schema.sql
```

Verify the connection:

```bash
poetry run core-admin database status
```

---

## Turn on your approvals

CORE never approves a risky change by itself: that is the owner's act. It accepts one only
from the account named in `/etc/core/principals.yaml`, a file owned by root and outside the
repository, so that no program and no AI assistant can appoint itself without your password.

`./install-core.sh` asks whether to write that file. It is the installer's only `sudo` step.
If you say no, or run the installer without a terminal, everything else installs and
approvals stay off: approving, rejecting and onboarding a repository answer 403. Re-run the
installer to turn them on. By hand:

```bash
sudo sh -c 'umask 022; mkdir -p /etc/core && cat > /etc/core/principals.yaml' <<EOF
mode: solo
principals:
  '$(id -un)': principal.governor
EOF
```

Run it as the account that runs CORE. Then, in the CORE checkout with the API running:

```bash
export CORE_API_URL="unix://$(pwd)/var/run/core-api.sock"
poetry run core proposals list
poetry run core proposals approve <id>     # asks you to type the short id
```

**What this does not protect against.** On one account CORE cannot tell you from an assistant
that runs as you; every approval is recorded with that remark. Separate OS accounts per role
prevent it; CORE's own server runs that way. To turn approvals off: `sudo rm
/etc/core/principals.yaml`.

---

## Configure a model

CORE uses two models: an **embedding model** for search (it must return
768-dimensional vectors, the size of CORE's vector collections) and a **chat model**
for code, tests and reasoning. They are stored in CORE's database, not in `.env`.
`install-core.sh` runs the step below for you once the API is up; run it yourself after
a manual install, with `--bare` (after `./start.sh`), or to change models.

**What works with which chat model:**

| Chat model | What works | What to know |
|---|---|---|
| None | The offline audit. | No search, no AI checks, no orders, no tests written by CORE. |
| A light local model | Search (it uses the embedding model) and single AI calls. | An order (`core-admin dev refactor`) runs only if its prompts fit the model's window. |
| A strong model | Orders too. | An order costs money with a hosted model; CORE records what each one cost. |

Before CORE writes an order's code, another AI call writes a test for it from the order alone.
The AI that writes the code never sees that test, and the proposal tells you what it checks.

An order's prompts hold all rules that apply to the change. CORE never shortens them: planning
and writing code each need a window of about 17,000 tokens or more, with the answer, and writing
the test about 25,000. A large file needs more. `setup` and `check` say whether orders fit your model, and an order checks it
again before its first AI call. If CORE can't find out the window, it says "unknown" and does not
refuse. Ollama is asked for the window a prompt needs, which takes more memory than its default.

**That it fits does not mean that it is good enough.** What CORE has really been used with:

- `deepseek-chat` planned an order and wrote its code and test, which were approved and merged.
  It also writes the tests that CORE generates.
- `claude-sonnet-5-5` gave the advice that is shown before an order is planned, and wrote the tests
  in the trial for orders. It has not planned an order or written its code.
- `qwen2.5-coder:7b`, the default, has not been tested for orders. Ollama lists it with a window
  of 32K tokens, so the prompts of a small order should fit.

**Local, with Ollama** (the default; no key, nothing leaves your machine):

```bash
ollama pull nomic-embed-text
ollama pull qwen2.5-coder:7b
poetry run core-admin llm-resources setup --write
```

**Another server** (any Ollama or OpenAI-compatible URL you run yourself):

```bash
poetry run core-admin llm-resources setup --write \
  --url http://192.168.1.10:11434 \
  --embedding-model nomic-embed-text --chat-model qwen2.5-coder:7b
```

**A hosted chat model with a key.** Put the key in an environment variable and name
the variable; the key is never typed on the command line. Hosted providers rarely
offer a 768-dimension embedding model (Anthropic offers none), so keep embeddings on
Ollama with `--embedding-url`:

```bash
export MY_LLM_KEY=...        # your provider's API key
poetry run core-admin llm-resources setup --write \
  --url https://api.openai.com/v1 --chat-model gpt-4o --api-key-env MY_LLM_KEY \
  --embedding-url http://localhost:11434 --embedding-model nomic-embed-text
```

The key is stored encrypted with `CORE_MASTER_KEY`, which `install-core.sh` created in
`.secrets/core.env` (owner-only; back it up). Restart the API if you add that file by
hand. An embedding model of another size is refused by `check`, which names both
sizes.

What `setup` does: creates CORE's cognitive roles, its system settings (models on;
remote models allowed when you give a key), and two model entries, `setup_embedding`
and `setup_chat`, then calls each model once. Check them any time:

```bash
poetry run core-admin llm-resources check     # ✓ Embedding model 768 dimensions / ✓ Chat model answered / ✓ Orders fit
```

---

## Your First Audit

Once installed, run a constitutional audit to see the current state of the codebase. Start with the **offline** audit — it needs no running services:

```bash
poetry run core-admin code audit --offline
```

Offline mode skips `knowledge_gate` and `llm_gate` (they require the knowledge
graph and an LLM provider) and reports the skip. Once `core-api` is running
(`./install-core.sh` starts it for you; or run it directly with `make run`), the
full audit runs every engine:

```bash
poetry run core-admin code audit
```

This runs the full constitutional rule library across all enforcement engines and reports:

- **Blocking violations** — must be resolved before autonomous operation
- **Warnings** — tracked but non-blocking
- **Advisory findings** — informational

A clean audit (zero blocking violations) is the precondition for autonomous operation.

**What a fresh install shows.** The offline audit reports PASS (exit 0). If an audit
reports **DEGRADED** (exit 1), it names the blocking rules it could not evaluate:
compliance is unknown for those rules, which is not a violation. CORE refuses to
call such a result a PASS.

Exit codes: `0` PASS · `1` FAIL or DEGRADED · `2` configuration error · `64` internal
error (treat it as the gate not having run). A FAIL always names at least one blocking
violation, with its file and line.

---

Auditing a second checkout or worktree under an editable install: set `PYTHONPATH=<that tree>/src`, or the CLI rules report *could not check*.

## Sync the Vector Layer

CORE uses Qdrant for semantic search across constitutional documents and architectural papers.
Building the vectors calls the embedding model, so [configure a model](#configure-a-model) first. This is needed for the full (non-offline) audit and for context builds — skip it if you only ran `code audit --offline`. Populate the vector collections (on a fresh install they are empty; this asks for confirmation — add `--yes` to skip the prompt):

```bash
poetry run core-admin vectors rebuild --write
```

This embeds the code and tests and indexes `.intent/` governance documents and `.specs/` architectural papers into searchable vector collections. Context builds draw evidence from these collections.

---

## Key Commands

Apply structural fixes and sync state after code changes — `dev sync` first
fixes metadata (symbol IDs, headers, formatting), then syncs the knowledge graph
and vectors:

```bash
poetry run core-admin dev sync --write
```

Check the governor dashboard — five-panel situational awareness:

```bash
poetry run core-admin runtime dashboard
```

Check infrastructure health:

```bash
poetry run core-admin admin status
```

View governance coverage:

```bash
poetry run core-admin constitution status
```

---

## Understanding the Output

CORE's audit output is structured by policy domain. Each finding references:

- The rule that fired
- The file and line where the violation occurred
- The enforcement engine that detected it
- The enforcement strength (Blocking / Reporting / Advisory)

Blocking violations halt autonomous execution. They must be resolved — either by fixing the violation or by amending the constitution through the governed proposal process.

> **CLI severity tokens.** When filtering the audit by severity (`code audit --severity <level>`), the accepted values are `info`, `low`, `medium`, `high`, `block`. The threshold for blocking rules is the lowercase token `block` — not `blocking`.

---

## Going Further

### Turn on autonomy

So far you've driven CORE by hand. Start the daemon and it runs continuously —
finding violations, proposing fixes, and (for risk-classified-safe changes)
executing them, all coordinated on the blackboard:

```bash
make daemon-start            # start (works on a fresh clone)
make daemon-status
make daemon-stop
```

After a `--bare` install, `./start.sh` and `./stop.sh` do this together with the API.

Three processes start:

- **The daemon**, which turns findings into proposals.
- **The audit sensors**, which look for rule violations all the time.
- **The proposal worker**, which tries a proposal, then applies and commits it. A proposal
  is listed for your approval only after this worker has tried it.

If one does not start, the command says so, shows why, stops the others and fails. What you approved goes ahead of what CORE approved
itself, the oldest first.

**After a change to CORE's own `src/`, the work pauses until you restart it.** CORE does not
act on old code: once a file in `src/` differs from what the background work loaded at
start, it carries out nothing more, and approved proposals wait. A change CORE committed
itself counts too, so this is normal on an install where CORE works on its own repository.
`make daemon-status` and `poetry run core proposals approve` say so. Resume with:

```bash
make daemon-restart          # after a --bare install: ./stop.sh && ./start.sh
```

After the restart CORE takes up the approved proposals. A change an assistant submitted runs
only on the commit it was checked against: if another commit landed since, it fails, and the
assistant has to check and submit it again.

**CORE repairs small violations on its own.** For a repair the rules call safe, such as a
missing ID, a missing header or the order of imports, it does not ask: it approves the
repair itself and commits it to the branch you are on. Everything else waits for you:
`poetry run core proposals list`. To have CORE change nothing by itself, do not start
the background work.

**With a model connected, CORE also writes tests on its own.** It proposes tests for code
that has none, approves those itself, and commits them to its own branch, `core/test-gen`,
never to the branch you are on. This uses your model. It starts no new test once the
day's model cost (UTC) reaches `daily_spend_usd_max` under `test_generation` in
`.intent/enforcement/config/generation_budget.yaml`, now USD 0.05. When CORE has no price
for your model, as for a local one, the first call of the day already counts as reaching
the limit. To have no tests written, do not start the background work.

(If you've installed CORE's systemd user units, `core-admin daemon up` starts the
full set — `core-daemon`, `core-api`, and the worker instances — instead.)

(If the units belong to a different account than the one you run `core-admin` from,
set `CORE_SERVICE_USER=<that account>`. The `daemon` commands then go through
`sudo -n -u <that account> /usr/local/bin/core-services`, a root-owned wrapper you
install that allows only `core-*` units. `daemon-reload` is skipped in that mode.
`daemon status` skips the drift check or the stray scan, and says so, when the
wrapper or file permissions don't allow them.)

With the full set of systemd units running, routine maintenance is **automatic**
(`make daemon-start` and `start.sh` do not start `DbSyncWorker`, which needs a process of
its own): `DbSyncWorker`
keeps the symbol tables in PostgreSQL in sync, the embedder workers keep the vectors
in sync, and the
remediation loop proposes fixes for structural violations. You rarely need to
run `dev sync --write` by hand — that command is the synchronous *do-it-now*
version of what the daemon does continuously (useful when the tree isn't clean
yet, or the daemon is stalled).

Observe it working:

```bash
poetry run core-admin runtime dashboard                              # five-panel situational awareness
poetry run core-admin workers show --filter "audit.violation"       # live findings
```

### Let CORE write code (needs an LLM)

The deterministic fixers (symbol IDs, formatting) need no model. To have CORE
*generate* code — natural-language tasks and LLM-driven remediation — it uses the
chat model from [Configure a model](#configure-a-model). Run the remediation
pipeline for a rule:

```bash
poetry run core-admin workers remediate <rule>    # sensor → LLM proposes fix → canary → a PENDING proposal
# Nothing is applied to src/ or committed until the governor approves the proposal.
```

This is governed generation under the same constitutional loop.

---

## Next Steps

- [What CORE does](what-core-does.md) — what CORE is for, before making changes
- [CLI Reference](cli-reference.md) — full command reference
