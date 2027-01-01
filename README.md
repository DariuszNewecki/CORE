# CORE

> **CORE is the rulebook your AI agent has to pass before its changes merge.**

[![CORE says no, 42-second movie: an AI assistant puts an API key into the code; tests and code style pass, but CORE refuses the change, shows the rule it breaks, and nothing is committed](https://raw.githubusercontent.com/DariuszNewecki/CORE/main/docs/demo/core-says-no.gif)](https://youtu.be/JFUtcRQcP7M)

*An AI assistant puts a secret key into the code. The tests pass, but CORE refuses the change. [Watch the movie](https://youtu.be/JFUtcRQcP7M): a real run of the full install, with the bad change planted on purpose and the wait sped up.*

Not another swarm of agents: CORE is constitutional code governance for AI
coding agents. Your rules are committed with your code in `.intent/`, checked
by engines outside the agent, and a human decides what ships. With `pip
install` you get a verdict on every pull request, plus your merge (required
only if you set branch protection); with the full runtime, a promotion only
the governor can approve. An agent can propose changes, including changes to
that law. In CORE's own repository ordinary changes merge into `main` on green
checks, and a change to the law also needs the governor's approval; nothing
runs live until a human approves the promotion, whose summary puts host and
law changes at the top. Within five minutes of install you see
what your agent's code violates; [Known limits](https://dariusznewecki.github.io/CORE/cold-reviewer/#known-limits)
says where CORE gets it wrong.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/DariuszNewecki/CORE/blob/main/LICENSE)
[![Release](https://img.shields.io/badge/Release-v3.4.6-blue)](https://github.com/DariuszNewecki/CORE/releases)
[![Docs](https://img.shields.io/badge/Docs-online-green)](https://dariusznewecki.github.io/CORE/)

**Current Release:** v3.4.6 — see [CHANGELOG.md](https://github.com/DariuszNewecki/CORE/blob/main/CHANGELOG.md).

<!-- mcp-name: io.github.DariuszNewecki/core -->

## What CORE is

CORE audits a codebase against declared rules in `.intent/`, records every
violation, proposes fixes, and logs the chain from finding to commit. AI
assistants and CORE's own loop can propose changes. In CORE's own repository,
pull requests into `main` merge themselves when the required checks pass; only
the promotion of `main` to `live` needs the human governor's approval. What it is
for, in plain words: [What CORE does](https://dariusznewecki.github.io/CORE/what-core-does/).
Real findings, with their limits: [Violation gallery](https://dariusznewecki.github.io/CORE/demo/violation-gallery/).
What CORE does not do yet: [Known limits](https://dariusznewecki.github.io/CORE/cold-reviewer/#known-limits).

![CORE terminal demo: a new project audits PASS, a bare except makes it FAIL on starter.no_bare_except line 9, naming the exception makes it PASS](https://raw.githubusercontent.com/DariuszNewecki/CORE/main/docs/demo/core-demo.gif)

*This demo runs the "A new project" commands in [Install and first run](#install-and-first-run) on core-runtime 3.3.0 from PyPI.*

The `pip install` below gives you the offline audit, CORE's audit on every pull
request (GitHub Action) and, for your AI assistant, the rules and a verdict on
its change before it commits. Recording findings, proposing fixes, CORE's own
loop and changes submitted for your approval need the full local runtime (last
block of this section).

## Install and first run

You need Python 3.12 or later and git. CORE is tested on Linux only. On Debian and Ubuntu, `python3 -m venv`
also needs the `python3-venv` package (`sudo apt install python3-venv git`).

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install core-runtime
```

Current Ubuntu and Debian refuse a bare `pip install` outside a virtual
environment ("externally-managed-environment"); the first line creates one
(`pipx install core-runtime` works too). This gives you the `core-admin` CLI. In a repository that already has a
`.intent/` constitution, audit it with no services running:

```bash
core-admin code audit --offline
```

To bring CORE into an existing repository, no services are needed either:

```bash
cd your-repo
core-admin project init . --write --yes
core-admin project adopt-pack core/starter-python --write
git add .intent .github && git commit -m "Adopt CORE"
core-admin code audit --offline
```

`project init --write` asks for confirmation at a terminal; `--yes` skips the
question, and without a terminal (CI, scripts, AI agents) it stops at once
unless `--yes` is given.

The audit judges the law committed at `HEAD`, so commit `.intent/` first;
uncommitted law never reads PASS (a broken blocking rule is FAIL, otherwise
the verdict is DEGRADED). `project init` also writes CORE's
GitHub Action (`.github/workflows/core-audit.yml`); commit it with the law. The
audit lists blocking and high findings; reporting and advisory ones are only
counted. Add `--severity info` to list them too.

The starter pack's one blocking rule, `starter.no_bare_except`, flags a bare
`except:` that does not re-raise and an `except Exception:` (or `BaseException`)
that only passes. To
add more rules, such as `core/architectural-boundaries` for layered projects, see
[Add a Rule Pack](https://dariusznewecki.github.io/CORE/adopt-a-pack/).

Connect your AI assistant (Claude Code shown; any MCP client works) so it asks
CORE about your project's rules and checks its change before committing; see
[Connect your AI assistant](https://dariusznewecki.github.io/CORE/connect-an-assistant/):

```bash
claude mcp add --scope project core -- core-admin mcp run
```

Claude Code starts `core-admin` itself, so it must be on `PATH` in the shell
you start `claude` from: activate the virtual environment first, or install
with `pipx install core-runtime` (then `pipx ensurepath`) so it is on `PATH` in
every shell; get pipx first with `sudo apt install pipx` on Debian/Ubuntu. Everyone who uses the committed `.mcp.json` needs the same.

A new project:

```bash
core-admin project new myproject --write
cd myproject
git init
core-admin project adopt-pack core/starter-python --write
git add -A && git commit -m "Adopt core/starter-python"
core-admin code audit --offline
```

The new project is clean, so that audit passes. Add a file with the kind of
code an agent often writes, a bare `except:`, and audit again:

```bash
cat > src/myproject/agent_code.py <<'EOF'
"""Code an AI agent might write."""


def read_config(path):
    """Return the file's text, or an empty string if it cannot be read."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except:
        return ""
EOF
core-admin code audit --offline
```

The verdict is FAIL, with one blocking finding: `starter.no_bare_except`, line 9
(add `--verbose` to see the file). Name the exception and the audit passes again:

```bash
sed -i.bak 's/except:/except OSError:/' src/myproject/agent_code.py && rm src/myproject/agent_code.py.bak
core-admin code audit --offline
```

To run the full local runtime (Postgres + Qdrant) from a clone, you need **Linux**
(tested on Ubuntu; not macOS or Windows), Docker with Compose v2 and Poetry. Every
prerequisite is in
[Run the full runtime](https://dariusznewecki.github.io/CORE/getting-started/):

```bash
git clone https://github.com/DariuszNewecki/CORE.git
cd CORE
./install-core.sh
```

## More

- Decisions: [.specs/DECISIONS.md](https://github.com/DariuszNewecki/CORE/blob/main/.specs/DECISIONS.md)
- Add a rule pack: [Add a Rule Pack](https://dariusznewecki.github.io/CORE/adopt-a-pack/)
- Documentation: [docs/](https://github.com/DariuszNewecki/CORE/blob/main/docs/index.md), published at [dariusznewecki.github.io/CORE](https://dariusznewecki.github.io/CORE/)

## License

MIT — see [LICENSE](https://github.com/DariuszNewecki/CORE/blob/main/LICENSE).
