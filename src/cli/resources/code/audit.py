# src/cli/resources/code/audit.py
"""Constitutional Audit CLI Command.

ADR-054 Phase 1: this CLI is a thin client over `POST /v1/audit/runs`
with `wait=true`. The server runs the audit, persists the
`core.audit_runs` row, and writes the report files; the CLI only
renders the result and sets the exit code.

Display-only options (`--severity`, `--verbose`, `--classify`) stay
client-side. Audit-shaping options (`--rule`, `--policy`, `--files`,
`--force-llm`) are forwarded to the server.
"""

from __future__ import annotations

import json
import logging
import sys

import typer
from rich.console import Console

from api.cli.client import CoreApiClient
from body.governance.law_custody.loosened_rules import loosened_rules, not_compared
from body.services.coherence_service import CoherenceService
from body.services.representation_coherence_service import (
    RepresentationCoherenceService,
)
from cli.commands.check.converters import parse_min_severity
from cli.commands.check.formatters import (
    print_context_build_hints,
    print_hidden_findings_hint,
    print_summary_findings,
    print_verbose_findings,
)
from cli.logic.audit_renderer import AuditStats, render_overview, to_audit_finding
from cli.utils import core_command
from cli.utils.annotation_formatter import format_loosened as github_loosened
from cli.utils.annotation_formatter import format_payload as format_github_payload
from cli.utils.codeclimate_formatter import format_loosened as codeclimate_loosened
from cli.utils.codeclimate_formatter import format_payload as format_codeclimate_payload
from cli.utils.exit_codes import (
    EXIT_CONFIG_ERROR,
    EXIT_FINDINGS,
    EXIT_INTERNAL_ERROR,
    EXIT_OK,
)
from cli.utils.loosened_text import loosened_lines
from mind.governance.stateless_audit import run_stateless_audit
from shared.infrastructure.database.session_manager import get_session
from shared.infrastructure.intent.intent_repository import (
    IntentRepository,
    get_intent_repository,
)
from shared.models import AuditSeverity
from shared.path_utils import get_repo_root

from .hub import app


console = Console()
logger = logging.getLogger(__name__)


@app.command("audit")
@core_command(dangerous=False, requires_context=False, offline_capable=True)
# ID: 67107783-c506-4634-a23c-c118e86befa8
async def audit_command(
    ctx: typer.Context,
    severity: str = typer.Option("high", "--severity", "-s"),
    rule: list[str] = typer.Option([], "--rule", "-r"),
    policy: list[str] = typer.Option([], "--policy", "-p"),
    files: list[str] = typer.Option(
        [],
        "--files",
        "-f",
        help=(
            "Scope per-file rules to these paths (repo-relative or "
            "absolute, repeatable). Context-level rules skip with a "
            "warning. Use it for focused, pre-commit-style audits."
        ),
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
    classify: bool = typer.Option(
        False,
        "--classify",
        help="Print context build commands for all findings.",
    ),
    force_llm: bool = typer.Option(
        False,
        "--force-llm",
        help=(
            "Bypass the llm_gate verdict cache for this run. "
            "Every llm_gate rule re-evaluates every pre-selected file via "
            "Ollama; cache rows are still updated with fresh verdicts. "
            "Use after suspect cache state or to validate a model upgrade."
        ),
    ),
    offline: bool = typer.Option(
        False,
        "--offline",
        help=(
            "Run the audit without core-api, core-daemon, PostgreSQL or "
            "Qdrant: the mode for CI and pre-commit hooks. Rules that need "
            "the knowledge graph or an LLM (knowledge_gate, llm_gate) are "
            "skipped, each with its reason, and listed in skipped_rules."
        ),
    ),
    target: str | None = typer.Option(
        None,
        "--target",
        help=(
            "Path to another repository to audit. Requires --offline. "
            "The repo must have a .intent/ directory (produced by "
            "`core-admin project new` or `core-admin project init`). When omitted, "
            "the audit runs "
            "against the repo found by walking up from the current directory."
        ),
    ),
    output_format: str = typer.Option(
        "text",
        "--format",
        help=(
            "Output format. `text` (default) is the human-readable "
            "output. `json` prints the full audit result on stdout. "
            "`github-annotations` prints GitHub Actions workflow commands "
            "so findings show inline in a pull request's diff. "
            "`codeclimate` prints CodeClimate JSON for GitLab merge request "
            "quality reports (`artifacts: reports: codequality:`). "
            "Non-text formats require --offline; the "
            "daemon-driven path has a different result shape."
        ),
    ),
    base: str | None = typer.Option(
        None,
        "--base",
        help=(
            "Also list the rules this version of .intent/ loosens compared "
            "with a branch, tag or commit: a rule removed or lowered, an "
            "exclusion added, a scope narrowed, a check changed. Information "
            "only: the verdict and the exit code stay the same. Requires "
            "--offline."
        ),
    ),
) -> None:
    """Audit the code against the rules in .intent/.

    With --offline: runs locally, no services needed (use this in CI).
    Without it: asks a running core-api to run the audit.
    """
    min_severity = parse_min_severity(severity)

    if output_format not in {"text", "json", "github-annotations", "codeclimate"}:
        console.print(
            f"[bold red]--format must be one of "
            f"text|json|github-annotations|codeclimate[/bold red] (got {output_format!r})"
        )
        raise typer.Exit(EXIT_CONFIG_ERROR)

    if output_format not in {"text"} and not offline:
        console.print(
            f"[bold red]--format={output_format} currently requires "
            f"--offline[/bold red] (daemon-driven path has a different "
            "result shape; see #535)"
        )
        raise typer.Exit(EXIT_CONFIG_ERROR)

    if target is not None and not offline:
        console.print(
            "[bold red]--target requires --offline[/bold red] "
            "(the daemon-driven path cannot be directed at an external repo)"
        )
        raise typer.Exit(EXIT_CONFIG_ERROR)

    if base is not None and not offline:
        console.print("[bold red]--base requires --offline[/bold red]")
        raise typer.Exit(EXIT_CONFIG_ERROR)

    if offline:
        await _run_offline_audit(
            files=list(files),
            min_severity_str=severity,
            output_format=output_format,
            target=target,
            verbose=verbose,
            base=base,
        )
        return

    client = CoreApiClient()
    result = await client.audit(
        rule_ids=list(rule),
        policy_ids=list(policy),
        files=list(files),
        force_llm=force_llm,
        source="manual",
    )

    raw_stats = result.get("stats", {}) or {}
    audit_stats = AuditStats(
        total_rules=raw_stats.get("total_executable_rules", 0),
        executed_rules=raw_stats.get("executed_dynamic_rules", 0),
        coverage_percent=raw_stats.get("coverage_percent", 0),
        total_declared_rules=raw_stats.get("total_declared_rules", 0),
        crashed_rules=raw_stats.get("crashed_rules", 0),
        unmapped_rules=raw_stats.get("unmapped_rules", 0),
        effective_coverage_percent=raw_stats.get("effective_coverage_percent", 0),
        # ADR-076 D4
        context_level_rules=raw_stats.get("context_level_rules", 0),
        per_file_rules=raw_stats.get("per_file_rules", 0),
    )

    all_findings = [to_audit_finding(f) for f in result.get("findings", [])]
    filtered_findings = [f for f in all_findings if f.severity >= min_severity]

    render_overview(
        console,
        all_findings,
        audit_stats,
        result.get("duration_sec", 0.0),
        result["passed"],
        verdict_str=result["verdict"],
    )

    # ADR-067 D5: append Constitutional Coherence advisory. Advisory only —
    # any CCC DB failure is logged and the line silently skipped so audit
    # semantics are not affected.
    try:
        async with get_session() as session:
            await _print_coherence_advisory(console, CoherenceService(session))
    except Exception as exc:
        logger.warning("CCC advisory line skipped: %s", exc)

    # ADR-070 D6: append Representation Coherence advisory. Advisory only —
    # any inventory load or DB failure is logged and the line silently
    # skipped so audit semantics are not affected.
    try:
        async with get_session() as session:
            await _print_representation_coherence_advisory(
                console, RepresentationCoherenceService(session)
            )
    except Exception as exc:
        logger.warning("Representation Coherence advisory line skipped: %s", exc)

    if filtered_findings:
        if verbose:
            print_verbose_findings(filtered_findings)
        else:
            print_summary_findings(filtered_findings)
    print_hidden_findings_hint(all_findings, filtered_findings, min_severity)

    if classify:
        print_context_build_hints(all_findings)

    if not result["passed"]:
        print_context_build_hints(all_findings)
        raise typer.Exit(EXIT_FINDINGS)


# ID: aca519c8-5fe1-4f11-ac45-fbaa937c981b
async def _run_offline_audit(
    *,
    files: list[str],
    min_severity_str: str,
    output_format: str,
    target: str | None = None,
    verbose: bool = False,
    base: str | None = None,
) -> None:
    """F-10.1b / F-10.2 — execute the stateless audit + render per format.

    Routes to mind.governance.stateless_audit (F-10.1a). Exit code matrix:

    - EXIT_OK (0)             : verdict PASS, at any --severity (#1315:
                                --severity only chooses which findings
                                are listed, never the exit code)
    - EXIT_FINDINGS (1)       : verdict FAIL (a blocking finding); merge-block.
                                Also the exit for verdict DEGRADED (#907):
                                a blocking rule was skipped / not
                                evaluated, so compliance is unknown. This
                                reuses the existing non-success exit the
                                online path already applies to DEGRADED
                                (`if not result["passed"]`) -- no private
                                exit code for "unknown".
    - EXIT_CONFIG_ERROR (2)   : .intent/ unreachable, IntentRepository fails,
                                or governance collapse (ADR-108 D4 — rules
                                declared but none map to an enforceable engine)
    - EXIT_INTERNAL_ERROR (64): caught here as the top-level guard

    Per ADR-085 §D5, exit code 1 vs 64 is constitutionally meaningful for
    the merge-block path: 1 = "your code has violations" (developer action);
    64 = "the gate itself crashed" (operator action). External CI branch
    protection rules should treat them differently.

    output_format dispatches the rendering: ``text`` -> Rich console
    (default for humans); ``json`` -> F-10.1a payload verbatim (CLI
    integrations); ``github-annotations`` -> GH workflow-command lines
    (F-10.3 Action, F-10.5 pre-commit hook).

    target: when set, audits the given directory instead of the cwd-derived
    repo (#688). Must be a path containing a .intent/ tree.

    base: when set, the rules loosened since that commit are listed under
    ``loosened_rules`` in every format (#1640), whatever the verdict. The
    list is added to the finished result and never read by the exit code.
    """
    try:
        if target is not None:
            from pathlib import Path as _Path

            target_path = _Path(target).resolve()
            repo_path = get_repo_root(start_dir=target_path)
            intent_repo = IntentRepository(strict=True, root=repo_path / ".intent")
            intent_repo.initialize()
        else:
            intent_repo = get_intent_repository()
            repo_path = get_repo_root()
    except Exception as exc:
        loosened = (
            not_compared(base, "the audit could not start")
            if base is not None
            else None
        )
        _emit_error(output_format, "configuration error", exc, loosened)
        raise typer.Exit(EXIT_CONFIG_ERROR) from exc

    min_severity = parse_min_severity(min_severity_str)
    loosened = loosened_rules(repo_path, base) if base is not None else None

    try:
        result = await run_stateless_audit(
            intent_repo=intent_repo,
            repo_path=repo_path,
            files=files or None,
        )
    except Exception as exc:
        logger.exception("Stateless audit crashed")
        _emit_error(output_format, "internal error", exc, loosened)
        raise typer.Exit(EXIT_INTERNAL_ERROR) from exc
    if loosened is not None:
        result["loosened_rules"] = loosened

    # ADR-108 D4: governance collapse fails closed with a distinct ERROR
    # verdict (the gate could enforce nothing). This is operator action
    # (exit 2), not developer action (exit 1) — the constitution declared
    # rules but none mapped to an engine.
    if result.get("verdict") == "ERROR":
        msg = result.get("error", "audit could not enforce any declared rule")
        if output_format == "json":
            sys.stdout.write(json.dumps(result, indent=2, default=str) + "\n")
        elif output_format == "github-annotations":
            safe = str(msg).replace("%", "%25").replace("\n", "%0A")
            sys.stdout.write(f"::error title=CORE audit governance error::{safe}\n")
            sys.stdout.write(github_loosened(result))
        elif output_format == "codeclimate":
            # Emit a synthetic CodeClimate issue so the MR quality tab shows the error.
            error_issue = [
                {
                    "type": "issue",
                    "check_name": "core.audit.governance_error",
                    "description": f"[blocking] CORE audit governance error: {msg}",
                    "categories": ["Bug Risk"],
                    "location": {"path": ".", "lines": {"begin": 1}},
                    "severity": "blocker",
                    "fingerprint": "core-audit-governance-error",
                }
            ]
            error_issue += codeclimate_loosened(result)
            sys.stdout.write(json.dumps(error_issue, indent=2) + "\n")
        else:
            console.print(f"[bold red]Governance error:[/bold red] {msg}")
            _print_loosened(result)
        raise typer.Exit(EXIT_CONFIG_ERROR)

    if output_format == "json":
        # ADR-177 D8: the plug-ins (and their fingerprints) this run used.
        from body.services.plugin_check import plugin_summaries

        result.setdefault("plugins", plugin_summaries())
        sys.stdout.write(json.dumps(result, indent=2, default=str) + "\n")
    elif output_format == "github-annotations":
        sys.stdout.write(format_github_payload(result))
    elif output_format == "codeclimate":
        sys.stdout.write(format_codeclimate_payload(result))
    else:
        _render_text_summary(result, min_severity, verbose=verbose)

    # The exit follows the verdict alone (#1315): --severity only chooses
    # which findings are listed. #907 / ADR-005 S3: DEGRADED is never PASS --
    # a skipped BLOCKING rule is "not evaluated", so the gate exits non-success
    # even when every executed rule is clean.
    raise typer.Exit(EXIT_OK if result.get("verdict") == "PASS" else EXIT_FINDINGS)


# ID: 4d8287ab-678e-4fb9-bcf5-05eab155ace1
def _emit_error(
    output_format: str, kind: str, exc: Exception, loosened: dict | None = None
) -> None:
    """Emit an error payload in the active format (CI parsers vs humans)."""
    payload: dict = {
        "verdict": "ERROR",
        "passed": False,
        "error": f"{kind}: {exc!s}",
        "mode": "stateless",
    }
    if loosened is not None:
        payload["loosened_rules"] = loosened
    if output_format == "json":
        sys.stdout.write(json.dumps(payload) + "\n")
    elif output_format == "github-annotations":
        msg = f"{kind}: {exc!s}".replace("%", "%25").replace("\n", "%0A")
        sys.stdout.write(f"::error title=CORE audit {kind}::{msg}\n")
        sys.stdout.write(github_loosened(payload))
    elif output_format == "codeclimate":
        error_issue = [
            {
                "type": "issue",
                "check_name": f"core.audit.{kind.replace(' ', '_')}",
                "description": f"[blocking] CORE audit {kind}: {exc!s}",
                "categories": ["Bug Risk"],
                "location": {"path": ".", "lines": {"begin": 1}},
                "severity": "blocker",
                "fingerprint": f"core-audit-{kind.replace(' ', '-')}",
            }
        ]
        error_issue += codeclimate_loosened(payload)
        sys.stdout.write(json.dumps(error_issue, indent=2) + "\n")
    else:
        console.print(f"[bold red]{kind.capitalize()}:[/bold red] {exc}")
        _print_loosened(payload)


def _print_loosened(result: dict) -> None:
    """The loosened rules as plain lines (#1640); nothing without ``--base``.

    Unwrapped and without markup: a pattern such as ``src/[ab]/*.py`` must
    show exactly as the rule has it."""
    lines = loosened_lines(result)
    if lines:
        console.print()
        for line in lines:
            console.print(line, markup=False, highlight=False, soft_wrap=True)


# ID: c70adf31-b238-466d-9e78-f1461e437f67
def _render_text_summary(
    result: dict, min_severity: AuditSeverity, *, verbose: bool = False
) -> None:
    """Human-readable Rich rendering for the offline path."""
    all_findings = [to_audit_finding(f) for f in result["findings"]]
    stats = result.get("stats", {})
    # The stateless audit measures rules declared/executed/failed only; the
    # mapping-coverage and dispatch figures are online-only, so they are
    # None and left out of the panel, not a false 0 (cold room 2026-10-09,
    # #1189).
    audit_stats = AuditStats(
        total_rules=stats.get("total_rules", 0),
        executed_rules=stats.get("executed_rules", stats.get("runnable_rules", 0)),
        coverage_percent=None,
        total_declared_rules=stats.get("total_rules", 0),
        crashed_rules=stats.get("failed_rules"),
        unmapped_rules=None,
        effective_coverage_percent=None,
        context_level_rules=None,
        per_file_rules=None,
    )
    render_overview(
        console,
        all_findings,
        audit_stats,
        result.get("duration_sec", 0.0),
        result["passed"],
        verdict_str=result["verdict"],
    )
    skipped = result.get("skipped_rules", [])
    # #907: skipped BLOCKING rules are named next to the verdict, not as a
    # dim footnote -- they are why the verdict is DEGRADED rather than PASS.
    # "Not evaluated" is never presented as "passed".
    skipped_blocking = [e for e in skipped if e.get("enforcement") == "blocking"]
    if skipped_blocking:
        console.print(
            f"[bold yellow]{len(skipped_blocking)} blocking rule(s) NOT "
            f"evaluated (verdict DEGRADED, not PASS):[/bold yellow]"
        )
        for entry in skipped_blocking:
            console.print(
                f"  [yellow]{entry.get('rule_id')}[/yellow] "
                f"[dim]({entry.get('engine')}) — {entry.get('reason')}[/dim]"
            )
    # #1027: law drift is why a verdict is DEGRADED; its findings are MEDIUM
    # and fall below the default --severity, so name it next to the verdict.
    law = result.get("law_state") or {}
    if law.get("relationship") in {"DRIFT", "UNKNOWN"}:
        reason = law.get("reason") or (
            f"{len(law.get('drift_paths') or [])} file(s) under .intent/ differ "
            "from the last commit; commit or revert them"
        )
        # #1045: with a blocking violation the verdict is FAIL anyway.
        effect = (
            "the violations above stand"
            if result.get("verdict") == "FAIL"
            else "verdict DEGRADED, not PASS"
        )
        console.print(
            f"[bold yellow]Law not committed ({effect}):"
            f"[/bold yellow] {reason}, then audit again."
        )
    if skipped:
        console.print(
            f"[dim]Skipped {len(skipped)} rule(s) "
            f"({len(skipped_blocking)} blocking, "
            f"{len(skipped) - len(skipped_blocking)} reporting/advisory); pass "
            f"--format=json to see structured reasons.[/dim]"
        )
    filtered = [f for f in all_findings if f.severity >= min_severity]
    if filtered:
        # --verbose was accepted but ignored on the offline path (2026-10-09).
        if verbose:
            print_verbose_findings(filtered)
        else:
            print_summary_findings(filtered)
    print_hidden_findings_hint(all_findings, filtered, min_severity)
    _print_loosened(result)


async def _print_coherence_advisory(
    console: Console, coherence_service: CoherenceService
) -> None:
    """ADR-067 D5: print one Constitutional Coherence advisory line.

    Three cases:
      - no runs:    Constitutional Coherence: no runs recorded — run
                    `core-admin coherence check --full`
      - open runs:  Constitutional Coherence: {N} open run(s) ·
                    {M} candidate(s) unreviewed
      - all closed: Constitutional Coherence: clean (last run {YYYY-MM-DD})
    """
    summary = await coherence_service.get_unreviewed_summary()
    latest = await coherence_service.get_latest_run()

    if latest is None:
        console.print(
            "Constitutional Coherence: no runs recorded — run "
            "`core-admin coherence check --full`"
        )
        return

    if summary["open_runs"] > 0:
        console.print(
            f"Constitutional Coherence: {summary['open_runs']} open run(s) "
            f"· {summary['unreviewed']} candidate(s) unreviewed"
        )
        return

    run_date = latest["run_at"].date().isoformat()
    console.print(f"Constitutional Coherence: clean (last run {run_date})")


async def _print_representation_coherence_advisory(
    console: Console, service: RepresentationCoherenceService
) -> None:
    """ADR-070 D6: print one Representation Coherence advisory line.

    Four cases:
      - inventory missing: Representation Coherence: no inventory file
                           — see .intent/governance/projections.yaml
      - empty inventory:   Representation Coherence: no pairs declared
                           — see .intent/governance/projections.yaml
      - all in-lease:      Representation Coherence: clean
                           ({N} pair(s) · last check {YYYY-MM-DD HH:MM:SSZ})
      - mixed state:       Representation Coherence:
                           {A} in-lease · {B} drifted · {C} sensor-stale
    """
    summary = await service.get_summary()

    if not summary["inventory_loaded"]:
        console.print(
            "Representation Coherence: no inventory file "
            "— see .intent/governance/projections.yaml"
        )
        return

    if summary["pairs_declared"] == 0:
        console.print(
            "Representation Coherence: no pairs declared "
            "— see .intent/governance/projections.yaml"
        )
        return

    if summary["drifted"] == 0 and summary["sensor_stale"] == 0:
        last_check = summary["last_check_at"]
        if last_check is not None:
            ts = last_check.strftime("%Y-%m-%d %H:%M:%SZ")
            console.print(
                f"Representation Coherence: clean "
                f"({summary['pairs_declared']} pair(s) · last check {ts})"
            )
        else:
            console.print(
                f"Representation Coherence: clean ({summary['pairs_declared']} pair(s))"
            )
        return

    console.print(
        f"Representation Coherence: {summary['in_lease']} in-lease "
        f"· {summary['drifted']} drifted "
        f"· {summary['sensor_stale']} sensor-stale"
    )
