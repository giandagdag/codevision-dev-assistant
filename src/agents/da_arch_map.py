"""Upgrade I (M1, R3, R4): plain checks on the architecture map and rules. No AI, no screen code."""

import xml.etree.ElementTree as ET

from pydantic_classes.da_rulebook_models import ArchRules

MAX_MAP_BYTES = 5 * 1024 * 1024
MAX_RULES_TOKENS = 600
TOKENS_PER_WORD = 1.4  # the spec's rough count: words x 1.4

TOO_BIG = "The map is bigger than 5 MB, so it was not saved."
NOT_SVG_NAME = "The map must be a file that ends in .svg, so it was not saved."
HAS_DOCTYPE = "The map contains a DOCTYPE line, which is not allowed, so it was not saved."
NOT_UTF8 = "The map is not saved as UTF-8 text, so it was not saved."
NOT_XML = "The map is not valid SVG (XML) text, so it was not saved."
NOT_SVG_ROOT = "The map does not start with an svg element, so it was not saved."


def check_svg(raw: bytes, filename: str = "map.svg") -> str:
    """The plain-words refusal for an upload, or "" when it is fine.

    Order matters: size and DOCTYPE are checked on the raw bytes before any XML parsing, so a
    file that tries to expand entities is never parsed."""
    if not filename.lower().endswith(".svg"):
        return NOT_SVG_NAME
    if len(raw) > MAX_MAP_BYTES:
        return TOO_BIG
    if b"<!doctype" in raw.lower():
        return HAS_DOCTYPE
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return NOT_UTF8
    if b"\x00" in raw:  # UTF-16 text decodes as UTF-8 but hides a DOCTYPE from the raw byte check
        return NOT_UTF8
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return NOT_XML
    if root.tag.rsplit("}", 1)[-1] != "svg":
        return NOT_SVG_ROOT
    return ""


def map_labels(svg: str) -> list[str]:
    """Every <text> label in the map, trimmed, in order, repeats removed."""
    seen: dict[str, None] = {}
    for element in ET.fromstring(svg).iter():
        if element.tag.rsplit("}", 1)[-1] == "text":
            label = " ".join("".join(element.itertext()).split())
            if label:
                seen[label] = None
    return list(seen)


def compare_labels(svg: str, rules: ArchRules) -> tuple[list[str], list[str]]:
    """R3: (in the map but not in the rules, in the rules but not in the map). Case is ignored."""
    in_map = map_labels(svg)
    names = [component.name for component in rules.components]
    map_keys = {label.casefold() for label in in_map}
    rule_keys = {name.casefold() for name in names}
    return (
        [label for label in in_map if label.casefold() not in rule_keys],
        [name for name in names if name.casefold() not in map_keys],
    )


def map_rule_warnings(svg: str, rules: ArchRules) -> list[str]:
    """R3 as warning lines for the save notice. Nothing to compare without a map or components."""
    if not svg or not rules.components:
        return []
    try:
        extra, missing = compare_labels(svg, rules)
    except ET.ParseError:
        return []
    lines = []
    if extra:
        lines.append("In the map but not in the rules: " + ", ".join(extra))
    if missing:
        lines.append("In the rules but not in the map: " + ", ".join(missing))
    return lines


def rules_text(rules: ArchRules) -> str:
    """R4: the compact text of the rules for the AI. Only this is sent, never the map."""
    lines = [f"{layer.layer_id} {layer.name}: {layer.owns}".rstrip(": ") for layer in rules.layers]
    lines += [f"Allowed call: {call.from_layer} to {call.to_layer}" for call in rules.allowed_calls]
    lines += [
        f"Calls to {gate.external} only through {gate.component}" for gate in rules.gateway_rules
    ]
    return "\n".join(lines)


def layer_block(rules: ArchRules, component_name: str) -> str:
    """B2: the builder prompt text for ONE component: its layer's owns line, the layers it may call
    and the gateway rules. "" with no rules, an unknown component or a layer that is not in the
    rules (so a build with no rules is byte for byte as before). Never other layers or the map."""
    component = next((c for c in rules.components if c.name == component_name), None)
    layer = next((x for x in rules.layers if component and x.layer_id == component.layer_id), None)
    if component is None or layer is None:
        return ""
    calls = [c.to_layer for c in rules.allowed_calls if c.from_layer == layer.layer_id]
    lines = [
        "\n## Architecture: where this file goes\n",
        f"This file belongs to component {component.name}, in layer {layer.layer_id} {layer.name}.",
    ]
    if layer.owns:
        lines.append(f"This layer owns: {layer.owns}")
    lines.append(f"Layers it may call: {', '.join(calls) or 'none'}")
    for gate in rules.gateway_rules:
        if gate.component == component.name:
            lines.append(f"You are the only component that may call {gate.external}.")
        else:
            lines.append(f"Never call {gate.external} directly, go through {gate.component}.")
    return "\n".join(lines) + "\n"


def token_estimate(text: str) -> int:
    return int(len(text.split()) * TOKENS_PER_WORD)


def find_arch_problems(rules: ArchRules) -> list[str]:
    """Plain-words problems in the rules table: unknown layers, repeated names."""
    layer_ids = [layer.layer_id for layer in rules.layers]
    problems = [f"Layer {item} appears twice." for item in sorted(_repeats(layer_ids))]
    names = [component.name.casefold() for component in rules.components]
    problems += [f"Component {item} appears twice." for item in sorted(_repeats(names))]
    known = set(layer_ids)
    for component in rules.components:
        if component.layer_id not in known:
            problems.append(f"Component {component.name} is on unknown layer {component.layer_id}.")
    for call in rules.allowed_calls:
        for end in (call.from_layer, call.to_layer):
            if end not in known:
                pair = f"{call.from_layer} to {call.to_layer}"
                problems.append(f"Allowed call {pair}: no layer {end}.")
    component_names = set(names)
    for gate in rules.gateway_rules:
        if gate.component.casefold() not in component_names:
            problems.append(f"Gateway rule for {gate.external}: no component {gate.component}.")
    return problems


def _repeats(items: list[str]) -> set[str]:
    return {item for item in items if items.count(item) > 1}
