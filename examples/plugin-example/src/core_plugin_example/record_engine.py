"""An example record engine: checks a warehouse order.

It judges one JSON record in its own format (``warehouse-order/1``) instead of
files, and brings the record catalog that uses it (ADR-173, ADR-177). It
imports only from ``mind.engine_api``.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from mind.engine_api import (
    CONTENT_NOT_EVALUATED,
    BaseEngine,
    EngineResult,
    EvidenceClass,
    RecordFinding,
    RulePart,
)


class OrderGate(BaseEngine):
    """Fails an order that ships more of an article than was ordered."""

    engine_id = "example_order_gate"
    evidence_class = EvidenceClass.PROVEN
    supports_records = True

    @classmethod
    def record_catalogs(cls) -> dict[str, Path]:
        here = Path(__file__).resolve().parent
        return {
            "example_order_rules": here
            / "record_catalogs"
            / "example_order_rules"
            / "catalog.yaml"
        }

    async def verify(self, file_path: Path, params: dict[str, Any]) -> EngineResult:
        reason = "example_order_gate judges records only"
        return EngineResult(
            ok=True,
            message=reason,
            violations=[],
            engine_id=self.engine_id,
            extra={CONTENT_NOT_EVALUATED: reason},
        )

    async def evaluate_record(
        self, record: Mapping[str, Any], rule: str, params: dict[str, Any]
    ) -> RulePart:
        lines = record.get("lines")
        if not isinstance(lines, list) or not lines:
            # Nothing to judge is never a pass.
            findings = [RecordFinding(rule, "the order has no lines", blocking=True)]
        else:
            findings = [
                RecordFinding(
                    rule,
                    f"shipped {line['shipped']}, ordered {line['ordered']}",
                    blocking=True,
                    item=str(line["article"]),
                )
                for line in lines
                if line["shipped"] > line["ordered"]
            ]
        return RulePart(
            rule_id=rule,
            engine_id=self.engine_id,
            evidence_class=self.evidence_class,
            result="fail" if findings else "pass",
            findings=tuple(findings),
        )
