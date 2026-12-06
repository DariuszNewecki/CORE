# src/cli/commands/check/formatters.py
"""
Output formatters for audit results.

Handles Rich UI presentation of findings, summaries, and statistics.
All formatting logic lives here - keeps command code clean.
"""

from __future__ import annotations

import re
from collections import defaultdict

from rich.console import Console
from rich.markup import escape
from rich.padding import Padding
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from shared.logger import getLogger
from shared.models import AuditFinding, AuditSeverity, EvidenceClass
from shared.models.audit_rendering import is_not_evaluated


logger = getLogger(__name__)
console = Console()


# ADR-113: how a verdict was established, rendered for the gap report.
_EVIDENCE_STYLES = {
    EvidenceClass.PROVEN: "[green]proven[/green]",
    EvidenceClass.JUDGED: "[yellow]judged[/yellow]",
    EvidenceClass.ATTESTED: "[magenta]needs human[/magenta]",
}


# #956: a check that could not run established no verdict, so it has no
# evidence class to show and is not a violation of its severity.
_NOT_EVALUATED_SEVERITY = "[bold yellow]NOT EVALUATED[/bold yellow]"
_NOT_EVALUATED_EVIDENCE = "[yellow]unavailable[/yellow]"


# ID: 7b5e2a91-3c64-4d8f-9a1e-6f2b8c4d7e03
def _evidence_label(evidence_class: EvidenceClass) -> str:
    """Render a finding's evidence class (ADR-113) for the Rich tables."""
    return _EVIDENCE_STYLES.get(evidence_class, str(evidence_class))


def _row_labels(finding: AuditFinding, severity_styles: dict) -> tuple[str, str]:
    """Severity and evidence cells; a not-evaluated finding shows as such (#956)."""
    if is_not_evaluated(finding):
        return _NOT_EVALUATED_SEVERITY, _NOT_EVALUATED_EVIDENCE
    return (
        severity_styles.get(finding.severity, str(finding.severity)),
        _evidence_label(finding.evidence_class),
    )


# #1187: the rule id and file:line are what a reader acts on, so their
# columns are never cut; the Message column wraps instead, and when the
# table does not fit the console even then, each finding prints as a block.
_MESSAGE_MIN_WIDTH = 20


def _plain_width(cells: list[str]) -> int:
    """Widest cell, measured without its Rich markup."""
    return max((Text.from_markup(c).cell_len for c in cells), default=0)


def _findings_table(
    title: str, columns: list[tuple[str, str, list[str]]], message_after: int
) -> Table | None:
    """A findings table whose fixed columns are never cut, or None if it
    cannot fit the console with at least _MESSAGE_MIN_WIDTH for the message.

    ``columns`` are (header, style, cells) for the fixed columns; the
    wrapping Message column is inserted after the first ``message_after``.
    """
    widths = [max(len(h), _plain_width(cells)) for h, _, cells in columns]
    # Each column has one cell of padding per side and one border before
    # it, plus the closing border.
    needed = sum(widths) + _MESSAGE_MIN_WIDTH + 3 * (len(columns) + 1) + 1
    if needed > console.width:
        return None
    table = Table(title=title, show_header=True, header_style="bold magenta")
    for i, ((header, style, _), width) in enumerate(zip(columns, widths)):
        if i == message_after:
            table.add_column("Message", style="white", overflow="fold")
        table.add_column(
            header,
            style=style,
            no_wrap=True,
            min_width=width,
            justify="right" if header == "Occurrences" else "left",
        )
    if message_after >= len(columns):
        table.add_column("Message", style="white", overflow="fold")
    return table


def _print_finding_block(head: list[str], tail: str, message: str) -> None:
    """One finding per block: id and location on lines the console never cuts."""
    console.print(" · ".join(head), soft_wrap=True)
    if tail:
        console.print(f"  [yellow]{tail}[/yellow]", soft_wrap=True)
    console.print(Padding(message, (0, 0, 0, 2)))
    console.print()


# ID: b0dc9c82-dd40-4970-94e8-911fd3354930
def print_verbose_findings(findings: list[AuditFinding]) -> None:
    """Prints every single finding in a detailed table for verbose output."""
    severity_styles = {
        AuditSeverity.BLOCK: "[bold red]BLOCK[/bold red]",
        AuditSeverity.HIGH: "[bold yellow]HIGH[/bold yellow]",
        AuditSeverity.INFO: "[dim]INFO[/dim]",
    }
    rows = []
    for finding in findings:
        location = str(finding.file_path or "")
        if finding.line_number:
            location += f":{finding.line_number}"
        # ADR-098 D3: surface iceberg scale on quality-gate findings
        issue_count = finding.context.get("issue_count")
        if isinstance(issue_count, int) and issue_count > 1 and finding.file_path:
            location += f" (x{issue_count})"
        severity_cell, evidence_cell = _row_labels(finding, severity_styles)
        rows.append(
            (
                severity_cell,
                evidence_cell,
                escape(finding.check_id),
                escape(finding.message),
                escape(location),
            )
        )
    title = "[bold]Verbose Audit Findings[/bold]"
    table = _findings_table(
        title,
        [
            ("Severity", "cyan", [r[0] for r in rows]),
            ("Evidence", "green", [r[1] for r in rows]),  # ADR-113
            ("Check ID", "magenta", [r[2] for r in rows]),
            ("File:Line", "yellow", [r[4] for r in rows]),
        ],
        message_after=3,
    )
    if table is None:
        console.print(title)
        for sev, evidence, check_id, message, location in rows:
            _print_finding_block(
                [sev, evidence, f"[magenta]{check_id}[/magenta]"], location, message
            )
    else:
        for sev, evidence, check_id, message, location in rows:
            table.add_row(sev, evidence, check_id, message, location)
        console.print(table)
    _print_sample_issues(findings)


# ADR-098 D3: an aggregate quality-gate finding stores up to this many of its
# underlying issues in context.sample_issues (the emitters' _SAMPLE_CAP).
_SAMPLE_DISPLAY_CAP = 10


def _print_sample_issues(findings: list[AuditFinding]) -> None:
    """ADR-098 D3 detail: list the sample issues under each aggregate finding.

    A quality-gate finding stands for many tool issues in one file
    (context.issue_count). The row shows "(xN)"; this lists the stored
    samples so a reader sees which N, with a footer when truncated.
    """
    for finding in findings:
        samples = finding.context.get("sample_issues")
        if not isinstance(samples, list) or not samples:
            continue
        shown = [str(s) for s in samples[:_SAMPLE_DISPLAY_CAP]]
        issue_count = finding.context.get("issue_count")
        total = issue_count if isinstance(issue_count, int) else len(samples)
        console.print(
            f"\n[magenta]{escape(finding.check_id)}[/magenta] "
            f"[yellow]{escape(str(finding.file_path or ''))}[/yellow]"
        )
        for sample in shown:
            console.print(f"  • {escape(sample)}")
        if total > len(shown):
            tool = finding.context.get("tool") or "the tool"
            console.print(
                f"  [dim](showing {len(shown)} of {total}; "
                f"re-run {escape(str(tool))} for full output)[/dim]"
            )


# ID: cac19f77-d41c-4493-aeaa-7eb5af07cd90
def print_summary_findings(findings: list[AuditFinding]) -> None:
    """Groups findings by check ID only and prints a summary table."""
    grouped_findings: dict[tuple[str, AuditSeverity], list[AuditFinding]] = defaultdict(
        list
    )
    for f in findings:
        key = (f.check_id, f.severity)
        grouped_findings[key].append(f)
    severity_styles = {
        AuditSeverity.BLOCK: "[bold red]BLOCK[/bold red]",
        AuditSeverity.HIGH: "[bold yellow]HIGH[/bold yellow]",
        AuditSeverity.INFO: "[dim]INFO[/dim]",
    }
    sorted_items = sorted(
        grouped_findings.items(),
        key=lambda item: (item[0][1], item[0][0]),
        reverse=True,
    )
    rows = []
    for (check_id, severity), finding_list in sorted_items:
        severity_cell, evidence_cell = _row_labels(finding_list[0], severity_styles)
        rows.append(
            (
                severity_cell,
                evidence_cell,
                escape(check_id),
                escape(_summary_message(finding_list)),
                str(len(finding_list)),
            )
        )
    title = "[bold]Audit Findings Summary[/bold]"
    table = _findings_table(
        title,
        [
            ("Severity", "cyan", [r[0] for r in rows]),
            ("Evidence", "green", [r[1] for r in rows]),  # ADR-113
            ("Check ID", "magenta", [r[2] for r in rows]),
            ("Occurrences", "yellow", [r[4] for r in rows]),
        ],
        message_after=3,
    )
    if table is None:
        console.print(title)
        for sev, evidence, check_id, message, count in rows:
            _print_finding_block(
                [sev, evidence, f"[magenta]{check_id}[/magenta]", f"x{count}"],
                "",
                message,
            )
    else:
        for sev, evidence, check_id, message, count in rows:
            table.add_row(sev, evidence, check_id, message, count)
        console.print(table)
    console.print("\n[dim]Run with '--verbose' to see all individual locations.[/dim]")


_LINE_PREFIX = re.compile(r"^Line \d+:\s*")
_SUMMARY_KINDS_CAP = 3


def _summary_message(findings: list[AuditFinding]) -> str:
    """One row's message: the rule's message when all its findings say the
    same thing, else each distinct message with its count, most common
    first. A row used to show only the first finding's message, so 8
    findings of two kinds read as 8 of one (proof run 12, #1517 gap 6)."""
    counts: dict[str, int] = {}
    for f in findings:
        text = _LINE_PREFIX.sub("", f.message or "")
        counts[text] = counts.get(text, 0) + 1
    if len(counts) == 1:
        return next(iter(counts))
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    lines = [f"{n}x {text}" for text, n in ranked[:_SUMMARY_KINDS_CAP]]
    if len(ranked) > _SUMMARY_KINDS_CAP:
        lines.append(f"+{len(ranked) - _SUMMARY_KINDS_CAP} more kinds (--verbose)")
    return "\n".join(lines)


# ID: f3a8c1d5-6e29-4b7f-9c3a-1d8e5f2a9b04
def print_hidden_findings_hint(
    all_findings: list[AuditFinding],
    filtered_findings: list[AuditFinding],
    min_severity: AuditSeverity,
) -> None:
    """Tell the user how many findings the --severity floor is hiding.

    The Audit Overview severity table (rendered from ``all_findings``) counts
    every finding, including those below the floor — but neither
    ``print_summary_findings`` nor ``print_verbose_findings`` ever sees them,
    since callers pre-filter to ``filtered_findings`` before printing. Without
    this, a finding count like "INFO 92" appears in the overview with no
    itemization and no indication that lowering --severity would reveal it —
    the existing "Run with '--verbose'" hint is misleading here, since
    --verbose alone shows nothing for a severity already filtered out.
    """
    hidden = len(all_findings) - len(filtered_findings)
    if hidden <= 0 or min_severity <= AuditSeverity.INFO:
        return
    console.print(
        f"[dim]{hidden} additional finding(s) below --severity {min_severity} "
        "are not shown. Run with --severity info --verbose to see them.[/dim]"
    )


_CHECK_TO_TASK: dict[str, str] = {
    "test": "test_generation",
    "coverage": "test_generation",
    "docstring": "code_modification",
    "linkage": "code_modification",
    "architecture": "code_modification",
    "agent": "code_modification",
    "safety": "code_modification",
    "ai": "code_modification",
    "purity": "code_modification",
    "modularity": "code_modification",
    "logic": "code_modification",
    "workflow": "code_modification",
}
_SKIP_FILE_PREFIXES = ("DB", "none", "None", "System", "/")
_CALL_PATTERNS = {"make_request_async", "make_request", "invoke", "print", "logger"}


def _is_real_file_path(file_path: str) -> bool:
    """Return True only for real source file paths."""
    if not file_path:
        return False
    if any(file_path.startswith(p) for p in _SKIP_FILE_PREFIXES):
        return False
    if not file_path.endswith(".py"):
        return False
    return True


def _infer_task_type(check_id: str) -> str:
    """Map check_id prefix to the most appropriate context build task type."""
    check_lower = check_id.lower()
    for prefix, task in _CHECK_TO_TASK.items():
        if check_lower.startswith(prefix):
            return task
    return "code_modification"


def _extract_symbol(finding: AuditFinding) -> str | None:
    """
    Try to extract a symbol name from a finding.

    Priority:
    1. context["symbol_key"] / context["symbol_path"]
    2. context["name"] / context["symbol_name"]
    3. Parse message — only class/function names, not call patterns
    """
    ctx = finding.context or {}
    symbol_key = ctx.get("symbol_key") or ctx.get("symbol_path")
    if symbol_key:
        sym_name = str(symbol_key).split("::")[-1].strip()
        if sym_name and sym_name not in _CALL_PATTERNS:
            return sym_name
    name = ctx.get("name") or ctx.get("symbol_name")
    if name and str(name).strip() not in _CALL_PATTERNS:
        return str(name).strip()
    match = re.search("'([A-Za-z_][A-Za-z0-9_]*)'", finding.message or "")
    if match:
        candidate = match.group(1)
        if candidate not in _CALL_PATTERNS:
            return candidate
    return None


# ID: 91657aab-4dc3-478b-9563-ce344e823e15
def print_context_build_hints(findings: list[AuditFinding]) -> None:
    """
    Print exact context build commands for actionable findings.

    Bridges audit output directly to the AI workflow with zero manual translation.
    Only emits hints for ERROR/WARNING findings with real .py file paths,
    deduplicated by (file, symbol) pair.
    """
    actionable = [
        f
        for f in findings
        if _is_real_file_path(str(f.file_path or ""))
        and f.severity >= AuditSeverity.HIGH
    ]
    if not actionable:
        return
    seen: set[tuple[str, str | None]] = set()
    hints: list[tuple[AuditFinding, str | None]] = []
    for f in actionable:
        symbol = _extract_symbol(f)
        key = (str(f.file_path), symbol)
        if key not in seen:
            seen.add(key)
            hints.append((f, symbol))
    console.print()
    console.print(
        Panel(
            f"[dim]{len(hints)} actionable location(s). Run the command below for each, then paste the output to Claude.[/dim]",
            title="[bold cyan]💡 AI Workflow — Next Steps[/bold cyan]",
            expand=False,
        )
    )
    severity_icon = {
        AuditSeverity.BLOCK: "[bold red]❌ BLOCK[/bold red]",
        AuditSeverity.HIGH: "[bold yellow]⚠️  HIGH [/bold yellow]",
    }
    for finding, symbol in hints:
        file_path = str(finding.file_path)
        task = _infer_task_type(finding.check_id)
        icon = severity_icon.get(finding.severity, "")
        console.print(f"\n  {icon} [magenta]{escape(finding.check_id)}[/magenta]")
        console.print(f"  [dim]{escape(finding.message[:100])}[/dim]")
        if symbol:
            console.print(
                f"\n  [green]core-admin context build \\\n      --file {file_path} \\\n      --symbol {symbol} \\\n      --task {task} \\\n      --output var/context_for_claude.md[/green]"
            )
        else:
            console.print(
                f"\n  [green]core-admin context build \\\n      --file {file_path} \\\n      --task {task} \\\n      --output var/context_for_claude.md[/green]"
            )
    console.print()
