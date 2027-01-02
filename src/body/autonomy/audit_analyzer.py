# src/body/autonomy/audit_analyzer.py
"""
Audit Analyzer - Identifies auto-fixable violations from audit findings.

Bridges audit detection and autonomous remediation by reading the
constitutional remediation map from .intent/ and matching audit findings
against it.

Constitutional alignment:
- Remediation mappings live in .intent/enforcement/mappings/remediation/
- No action mappings are hardcoded in this file
- Adding/removing a mapping is a constitutional act (.intent/ edit only)
- No mutations - pure analysis only

V2.7 FIX:
- Removed hardcoded REMEDIATION_MAP_PATH constant.
- Removed hardcoded MIN_CONFIDENCE constant.
- Both are now loaded via PathResolver from:
    .intent/enforcement/config/governance_paths.yaml
"""

from __future__ import annotations

from typing import Any

import yaml

from shared.logger import getLogger
from shared.path_resolver import PathResolver


logger = getLogger(__name__)

# Fallback used only when governance_paths.yaml cannot be loaded.
# This constant must NOT be used in logic — it is a last-resort default only.
_FALLBACK_MIN_CONFIDENCE: float = 0.80
# Actions CORE no longer has; drop this at 4.0.
_REMOVED_ACTIONS = frozenset({"remediate.cognitive_role"})
_ROUTING_STATUSES = frozenset({"ACTIVE", "DELEGATE", "PENDING"})


# ID: 67cbf053-dc90-430d-9963-2fc312084417
def _load_governance_config(path_resolver: PathResolver) -> dict[str, Any]:
    """
    Load governance paths & thresholds from .intent/enforcement/config/governance_paths.yaml.

    Returns empty dict on failure so callers can apply fallbacks gracefully.
    """
    config_path = path_resolver.governance_config_path
    if not config_path.exists():
        logger.warning(
            "Governance config not found at %s — using fallback defaults. "
            "Create .intent/enforcement/config/governance_paths.yaml to configure.",
            config_path,
        )
        return {}
    try:
        text = config_path.read_text(encoding="utf-8")
        if not isinstance(text, str):
            # yaml.safe_load treats a non-str as a stream and reads until EOF;
            # an object that never signals EOF loops without bound (this hung
            # the test suite until the host ran out of memory).
            logger.error(
                "Governance config at %s did not read as text (%s) -- using fallback defaults.",
                config_path,
                type(text).__name__,
            )
            return {}
        raw = yaml.safe_load(text)
        return raw if isinstance(raw, dict) else {}
    except Exception as e:
        logger.error("Failed to load governance config from %s: %s", config_path, e)
        return {}


# ID: dc64f3c1-b122-4032-ac7c-acf00f43f6d6
def _load_remediation_map(path_resolver: PathResolver) -> dict[str, dict[str, Any]]:
    """
    Load the remediation map via PathResolver.

    Path is resolved from PathResolver.remediation_map_path — never hardcoded.
    Each entry must declare exactly one of 'action' (AtomicAction id) or
    'flow' (Flow id). The validated dict carries both 'ref_id' and 'ref_kind'
    so callers can construct the appropriate ProposalAction without
    re-discriminating.
    Returns a dict of
      {check_id: {action, flow, ref_id, ref_kind, confidence, description, status}}.
    Fails gracefully — returns empty dict if file missing or malformed.

    Note (#582): the per-entry `risk:` field in auto_remediation.yaml was
    removed; the authoritative source for action risk is
    .intent/enforcement/config/action_risk.yaml (impact_level), consumed by
    ActionRegistry and used by Proposal.compute_risk(). Prior versions of
    this loader read `risk:` and attached it as `fix_risk` to findings —
    grep confirmed nothing downstream consumed that field.
    """
    map_path = path_resolver.remediation_map_path

    if not map_path.exists():
        logger.warning(
            "Remediation map not found: %s — no autonomous proposals will be generated. "
            "Populate .intent/enforcement/remediation/auto_remediation.yaml to enable.",
            map_path,
        )
        return {}

    try:
        raw = yaml.safe_load(map_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("Failed to load remediation map from %s: %s", map_path, e)
        return {}

    mappings = raw.get("mappings", {})
    if not isinstance(mappings, dict):
        logger.error(
            "Remediation map has unexpected format (expected dict under 'mappings')"
        )
        return {}

    # autonomy.remediation.min_confidence_floor (#964): runtime backstop for
    # the static check over auto_remediation.yaml. An entry that can produce
    # a proposal (ACTIVE) below the governed floor is never dispatched.
    floor = float(
        (_load_governance_config(path_resolver).get("remediation") or {}).get(
            "min_confidence", _FALLBACK_MIN_CONFIDENCE
        )
    )

    validated: dict[str, dict[str, Any]] = {}
    for check_id, entry in mappings.items():
        if not isinstance(entry, dict):
            logger.warning(
                "Remediation map: skipping malformed entry for '%s'", check_id
            )
            continue

        if entry.get("action") in _REMOVED_ACTIONS:
            # A project's own map may still name it until 4.0. Without the
            # entry its findings take the path of a rule that has no fixer.
            logger.debug(
                "Remediation map: '%s' names removed action '%s'; entry not used",
                check_id,
                entry["action"],
            )
            continue

        status = entry.get("status")
        if status not in _ROUTING_STATUSES:
            # No implicit ACTIVE: a missing or misspelled status must not
            # turn an entry into a proposal source.
            logger.warning(
                "Remediation map: skipping '%s' -- status %r is not one of %s",
                check_id,
                status,
                sorted(_ROUTING_STATUSES),
            )
            continue
        confidence = float(entry.get("confidence", 0.0))
        if status == "ACTIVE" and confidence < floor:
            logger.warning(
                "Remediation map: skipping ACTIVE '%s' -- confidence %.2f is below "
                "the governed floor %.2f (autonomy.remediation.min_confidence_floor)",
                check_id,
                confidence,
                floor,
            )
            continue

        has_action = entry.get("action") is not None
        has_flow = entry.get("flow") is not None
        # A DELEGATE entry routes findings to the governor and never builds a
        # proposal, so it needs no action. Dropping it here would make its
        # findings "unmapped": released back to open by the remediator and
        # claimed by ViolationExecutorWorker's LLM ceremony (proposal 0006
        # left purity.no_dead_code with no action).
        if not has_action and not has_flow and status == "DELEGATE":
            validated[check_id] = {
                "action": None,
                "flow": None,
                "ref_id": None,
                "ref_kind": None,
                "confidence": confidence,
                "description": entry.get("description", ""),
                "status": "DELEGATE",
            }
            continue
        if has_action and has_flow:
            logger.warning(
                "Remediation map: entry '%s' declares both 'action' and 'flow' — "
                "skipped (must declare exactly one)",
                check_id,
            )
            continue
        if not has_action and not has_flow:
            logger.warning(
                "Remediation map: entry '%s' missing both 'action' and 'flow' — "
                "skipped (must declare exactly one)",
                check_id,
            )
            continue
        # Skip PENDING entries explicitly (status field in auto_remediation.yaml)
        if status == "PENDING":
            logger.debug("Remediation map: skipping PENDING entry '%s'", check_id)
            continue

        ref_id = entry["action"] if has_action else entry["flow"]
        ref_kind = "action" if has_action else "flow"

        validated[check_id] = {
            "action": entry.get("action"),
            "flow": entry.get("flow"),
            "ref_id": ref_id,
            "ref_kind": ref_kind,
            "confidence": confidence,
            "description": entry.get("description", ""),
            "status": status,
        }

    logger.debug(
        "Remediation map loaded: %d active mappings from %s", len(validated), map_path
    )
    return validated
