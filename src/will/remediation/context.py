# src/will/remediation/context.py
"""
Context building for RemediationCeremony (#1690).

Responsibility: show the repair AI what exists. The classes and functions the
file can use, read from the source, and per broken rule one piece of CORE's own
code that keeps to it. No LLM calls, no database, no file writes, no Blackboard
writes. Context that cannot be made is a WARNING, and the prompt says so too.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, Any

from shared.logger import getLogger

from ._host import HostBase
from .approved_example import find_example
from .available_code import describe_available_code


if TYPE_CHECKING:
    from pathlib import Path

logger = getLogger(__name__)

_NO_EXAMPLE = "(no example: this layer has no code that does this the approved way)"


# ID: eed1a493-baeb-4675-8f0c-6e63fc5d1e43
class ContextMixin(HostBase):
    """
    Mixin providing context-assembly methods for RemediationCeremony.

    Requires self._ctx to be set by the host class.
    """

    async def _build_context(
        self, file_path: str, source: str, findings: list[dict[str, Any]]
    ) -> str:
        """What the file can use, then the approved examples."""
        repo_root = self._ctx.git_service.repo_path
        try:
            available = describe_available_code(repo_root / "src", source)
        except Exception as exc:
            logger.warning(
                "RemediationCeremony: cannot tell what %s can use - %s", file_path, exc
            )
            available = f"(could not be read: {exc})"

        examples: dict[str, list[str]] = defaultdict(list)
        for rule_id, example in (
            await self._examples(repo_root, file_path, source, findings)
        ).items():
            examples[example].append(rule_id)
        return "\n\n".join(
            [
                "=== What this file can use from CORE ===",
                available or "(it imports nothing of CORE's)",
                "=== How CORE does it without breaking the rule ===",
                *(f"{', '.join(ids)}:\n{text}" for text, ids in examples.items()),
            ]
        )

    async def _examples(
        self,
        repo_root: Path,
        file_path: str,
        source: str,
        findings: list[dict[str, Any]],
    ) -> dict[str, str]:
        """One example per broken rule, or the reason why there is none."""
        payloads: dict[str, dict[str, Any]] = {}
        for finding in findings:
            payload = finding.get("payload") or {}
            if payload.get("rule"):
                payloads.setdefault(str(payload["rule"]), payload)

        examples: dict[str, str] = {}
        try:
            clean = await _clean_files(repo_root, file_path, sorted(payloads))
        except Exception as exc:
            logger.warning(
                "RemediationCeremony: no approved example for %s - %s", file_path, exc
            )
            return dict.fromkeys(payloads, f"(no example: the audit failed: {exc})")
        for rule_id, payload in payloads.items():
            files = clean.get(rule_id)
            if files is None:
                logger.warning(
                    "RemediationCeremony: no approved example of %s for %s - the "
                    "rule cannot be judged from the source alone",
                    rule_id,
                    file_path,
                )
                examples[rule_id] = (
                    "(no example: which files keep to this rule is not known here)"
                )
                continue
            try:
                found = find_example(
                    repo_root,
                    source,
                    payload.get("line_number"),
                    str(payload.get("message") or ""),
                    files,
                )
            except Exception as exc:
                logger.warning(
                    "RemediationCeremony: no approved example of %s for %s - %s",
                    rule_id,
                    file_path,
                    exc,
                )
                found = None
            examples[rule_id] = found or _NO_EXAMPLE
        return examples


async def _clean_files(
    repo_root: Path, file_path: str, rule_ids: list[str]
) -> dict[str, list[str]]:
    """Per rule, the files of *file_path*'s layer that the rule covers and has
    nothing against.

    A rule is left out when this audit, which has no database and no AI, does not
    find the violation in *file_path* itself: then "no finding" says nothing about
    the other files either.
    """
    from mind.governance.audit_context import AuditorContext
    from mind.governance.filtered_audit import run_filtered_audit
    from mind.governance.rule_extractor import extract_executable_rules

    if not rule_ids:
        return {}
    context = AuditorContext(repo_root)
    findings, _, _ = await run_filtered_audit(context, rule_ids=rule_ids)
    broken_in: dict[str, set[str]] = defaultdict(set)
    for finding in findings:
        broken_in[finding["check_id"]].add(finding.get("file_path") or "")

    layer = "/".join(file_path.split("/")[:2]) + "/"
    clean: dict[str, list[str]] = {}
    for rule in extract_executable_rules(context.policies, context.enforcement_loader):
        if file_path not in broken_in.get(rule.rule_id, ()):
            continue
        covered = context.get_files(include=rule.scope, exclude=rule.exclusions)
        clean[rule.rule_id] = [
            path
            for path in map(context.rel_path, covered)
            if path.startswith(layer) and path not in broken_in[rule.rule_id]
        ]
    return clean
