# CORE

> **CORE is the rulebook your AI agent has to pass before its changes merge.**

AI can write code. It cannot be trusted to build complete, correct software autonomously.

CORE surrounds AI with a deterministic governance system. It does not make AI perfect — it makes AI mistakes detectable, traceable, and fixable in a controlled loop.

**LLMs operate inside CORE. Never above it.**

![CORE terminal demo: a new project audits PASS, a bare except makes it FAIL on starter.no_bare_except line 9, naming the exception makes it PASS](demo/core-demo.gif)

*The demo runs the "A new project" commands in the README's [Install and first run](https://github.com/DariuszNewecki/CORE#install-and-first-run) section on core-runtime 3.3.0 from PyPI.*

---

## What CORE Does

CORE is a governance runtime. When an AI agent proposes a change, CORE:

1. Validates it against constitutional rules before execution
2. Blocks what a *blocking* rule forbids — the change halts before it is applied; reporting and advisory rules surface findings and let it continue
3. Records decisions and the finding → proposal → approval → execution chain (recording is best-effort: a database failure does not stop execution)
4. Remediates automatically where rules permit; anything outside the narrow safe-auto-approval envelope waits for a human

The aim: AI-assisted development that is auditable and governed. For CORE 3.0 it governed a real project (a small private repository) for 14 days, 2026-10-16 to 2026-10-29: on that project the governor only approved pull requests, with one logged exception ([#1054](https://github.com/DariuszNewecki/CORE/issues/1054)). In CORE itself the governor closed 117 findings from that window by hand, with one bulk command on 2026-10-26 ([#1055](https://github.com/DariuszNewecki/CORE/issues/1055)). It stays **Beta** until an independent person, not an AI agent, has installed it from the README and used it ([release policy](release.md#semver)).

The goal is that the governor's job shrinks to two things: check the dashboard (`core-admin runtime dashboard`), and write constitutional intent. That is the design target, not today's measured state.

---

## What CORE Is Not

- ❌ Not a generic LLM wrapper
- ❌ Not an autonomous coding agent you deploy and forget
- ❌ Not a CI system
- ❌ Not a replacement for human judgment

CORE is a **controlled production pipeline** whose purpose is to converge toward working, constitutionally compliant software.

---

## Choose your path

| You want to… | Start here | You need |
|---|---|---|
| Audit code against rules on your machine | [Start a governed project](start-a-project.md) | Python 3.12+ |
| Add ready-made rules to a governed repository | [Add a rule pack](adopt-a-pack.md) | Python 3.12+ |
| Block pull requests that break the rules | [Audit in CI](cold-reviewer.md) (GitHub) · [pre-commit or GitLab](other-ci.md) | A repository with a `.intent/` |
| Bring an existing repository under governance, with rules fitted to it | [Govern your own repository](byor-quickstart.md) | `core-cli` and a running CORE |
| Run the whole loop — audit, propose, approve, fix, verify — and see CORE govern itself | [Run the full runtime](getting-started.md) | Docker, Poetry; a model for search and code generation (the installer sets up a local one) |
| Let your AI assistant ask CORE and propose changes | [Connect your AI assistant](connect-an-assistant.md) | Python 3.12+; a running CORE to submit changes |
| Check compliance documents against a regulation (frozen; leaves CORE at 4.0, ADR-178) | [Run a GRC gap analysis](grc-gap-analysis.md) | The full runtime |
| Upgrade an existing installation | [Upgrade a CORE database](upgrading.md) | — |
| Build on CORE's API | [API contract](reference/api.md) | — |

CORE ships two command-line tools. `core-admin` (`pip install core-runtime`) runs CORE
on your machine and operates a CORE installation. `core` (`pip install core-cli`) is a
small client for a running CORE: proposals, the remediation lane, onboarding. See
[which one you need](cli-reference.md).

## Know this first

- **Not production-attested.** Do not leave CORE unattended on code that matters.
- **Detects, does not prevent, by default.** On a single account (solo mode) CORE sees every
  change to your law and code, but cannot stop you or your assistant from making one. Separate
  OS accounts per role (solo-separated) let it prevent them; CORE's own server runs that way.
  CORE does not yet check that the machine matches the declared mode.
- **No identity over TCP.** The API binds to `127.0.0.1`; a TCP caller is not identified, so
  governor and producer acts are refused there (403). Those are accepted only on CORE's Unix
  socket, from the OS account bound to that role. Keep the TCP port on `127.0.0.1`.
- **A model is optional for auditing.** Auditing, rule packs, CI gating and the
  deterministic fixes need none. Search, code generation, rule induction and judged GRC
  verdicts do; CORE names no vendor and works with a local model server or an external
  API ([Configure a model](getting-started.md#configure-a-model)).
- **Open and complete.** Everything on this site is in the open-source product (MIT),
  free indefinitely. Commercial offerings add usability and scale around it, never a
  missing capability (ADR-084). Open CORE is the command line, the API and the MCP server;
  any web interface belongs to core-platform, a separate product.

## Understand it

- [**What CORE does**](what-core-does.md) — what CORE is for, in plain language
- [Requirements](https://github.com/DariuszNewecki/CORE/blob/main/src/mind/coherence/data/CORE-REQUIREMENTS.md) — what CORE must do, and when each point counts as done
- [Decisions](https://github.com/DariuszNewecki/CORE/blob/main/.specs/DECISIONS.md) — every accepted decision and what enforces it
