"""Upgrade I: the made-up Harbour Loans demo architecture (spec section 6), the only one here."""

from pydantic_classes.da_rulebook_models import (
    ArchAllowedCall,
    ArchComponent,
    ArchGatewayRule,
    ArchLayer,
    ArchRules,
)

DEMO_RULES = ArchRules(
    layers=[
        ArchLayer(layer_id="L0", name="Screens", owns="Screens only, no business logic"),
        ArchLayer(layer_id="L1", name="Services", owns="Business rules"),
        ArchLayer(layer_id="L2", name="Data access", owns="Only layer that touches the database"),
        ArchLayer(layer_id="L3", name="External links", owns="Only layer that calls outside"),
    ],
    components=[
        ArchComponent(name="Loan screen", layer_id="L0", path_patterns=["screens/*"]),
        ArchComponent(name="Loan service", layer_id="L1", path_patterns=["services/*"]),
        ArchComponent(name="Loan store", layer_id="L2", path_patterns=["data/*"]),
        ArchComponent(name="Partner link", layer_id="L3", path_patterns=["links/*"]),
    ],
    allowed_calls=[
        ArchAllowedCall(from_layer="L0", to_layer="L1"),
        ArchAllowedCall(from_layer="L1", to_layer="L2"),
        ArchAllowedCall(from_layer="L1", to_layer="L3"),
    ],
    gateway_rules=[ArchGatewayRule(external="requests", component="Partner link")],
)

DEMO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="200">'
    '<text x="10" y="20">Loan screen</text><text x="10" y="70">Loan service</text>'
    '<text x="10" y="120">Loan store</text><text x="200" y="120">Partner link</text>'
    "</svg>"
)
