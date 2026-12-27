from __future__ import annotations

from shared.infrastructure.intent.architecture_bridges import BridgeDeclaration


# ID: d98023ff-6625-4064-86e3-20bc16b48e85
def test_BridgeDeclaration():
    raw = {
        "id": "bridge-001",
        "title": "Order to Payment Bridge",
        "description": "  Bridges orders to payments.  ",
        "bridge_class": "event",
        "bridge_layer": "application",
        "source": {
            "layer": "domain",
            "context": "  ordering  ",
            "consuming_types": ["Order", "OrderLine"],
        },
        "sink": {
            "target": "PaymentService",
            "layer": "infrastructure",
            "via": "event_bus",
        },
        "attribution": {
            "mechanism": "header",
            "field": "x-correlation-id",
            "note": "  Propagated via message headers.  ",
        },
        "authority_adrs": ["ADR-001", "ADR-133"],
    }

    decl = BridgeDeclaration.from_dict(raw)

    assert isinstance(decl, BridgeDeclaration)
    assert decl.id == "bridge-001"
    assert decl.title == "Order to Payment Bridge"
    assert decl.description == "Bridges orders to payments."
    assert decl.bridge_class == "event"
    assert decl.bridge_layer == "application"
    assert decl.source_layer == "domain"
    assert decl.source_context == "ordering"
    assert decl.consuming_types == ["Order", "OrderLine"]
    assert decl.sink_target == "PaymentService"
    assert decl.sink_layer == "infrastructure"
    assert decl.sink_via == "event_bus"
    assert decl.attribution_mechanism == "header"
    assert decl.attribution_field == "x-correlation-id"
    assert decl.attribution_note == "Propagated via message headers."
    assert decl.authority_adrs == ["ADR-001", "ADR-133"]
