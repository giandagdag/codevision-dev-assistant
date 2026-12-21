"""Build and test tab: limits, model per role, triggers, zones, protected files."""

import dash_mantine_components as dmc

from agents.da_admin_forms import (
    ADVANCED_LIMIT_FIELDS,
    AGENT_SWITCH,
    CORE_BUILD_FIELDS,
    LOCK_CHAT_SWITCH,
    field_bounds,
)
from agents.da_admin_labels import label as field_label
from agents.da_admin_overview import THINKING_LABEL
from layouts.da_admin_card import admin_card, card_grid
from layouts.da_admin_common import (
    TAB_BUILD,
    TEXT_COLUMN,
    _draft,
    _text_rows,
    list_table,
    version_pill,
    word_chips,
)
from pydantic_classes.da_rulebook_models import Policy, RulebookVersion
from styles import da_styles

TRIGGER_LABELS = {
    "cap_hit_twice": "Cap hit twice in a row",
    "out_of_scope": "Out of scope",
    "dispute": "Dispute",
    "tester_unable_twice": "Tester unable twice",
    "get_help": "Get help",
    "escalation_lock_chat": "Lock the developer's chat during an escalation",  # Phase 10
}

ZONE_COLUMNS = ("name", "description", "examples", "path_patterns")


# --- Build and test ---


def build_view(
    version: RulebookVersion,
    editable: bool = False,
    draft: dict | None = None,
    active: bool = True,
    server: list[tuple[str, str]] | None = None,
):
    policy = version.rulebook.policy
    # Fix G4 T9: one read-only line from the server settings (the .env value, never editable here)
    thinking = dict(server or []).get(THINKING_LABEL)
    limits = dmc.Stack(
        [
            _number_fields(policy, CORE_BUILD_FIELDS, editable, draft),
            dmc.Accordion(
                [
                    dmc.AccordionItem(
                        [
                            dmc.AccordionControl("Advanced limits"),
                            dmc.AccordionPanel(
                                _number_fields(policy, ADVANCED_LIMIT_FIELDS, editable, draft)
                            ),
                        ],
                        value="advanced",
                    )
                ],
                value=None,
            ),
        ],
        gap="xs",
    )
    main = [
        admin_card("Limits", limits, "🔢", actions=version_pill(version, active)),
        admin_card(
            "Model per role",
            dmc.Stack(
                [
                    _model_field(policy, "generator_model", "Generator model", editable, draft),
                    _model_field(policy, "tester_model", "Tester model", editable, draft),
                    _model_field(policy, "tagger_model", "Program tagger", editable, draft),
                    *([dmc.Text(f"AI thinking: {thinking}", size="xs", c="dimmed")] if thinking
                      else []),
                ],
                gap=2,
            ),
            "🤖",
        ),
        admin_card("Escalation triggers", _triggers(policy, editable, draft), "🚨"),
        admin_card(
            "Flag-for-review zones",
            list_table(
                TAB_BUILD,
                "zones",
                ZONE_COLUMNS,
                _draft(draft, "zones", [z.model_dump() for z in policy.flag_review_zones]),
                True,
            )
            if editable
            else _zone_cards(policy.flag_review_zones),
            "🚩",
        ),
        admin_card("Agent standard", _agent_card(policy, editable, draft), "🧩"),
        admin_card(
            "Protected files",
            list_table(  # edit keeps the table; the read view is chips, as in the demo
                TAB_BUILD,
                "protected_files",
                (TEXT_COLUMN,),
                _text_rows(_draft(draft, "protected_files", policy.protected_files)),
                True,
            )
            if editable
            else word_chips(policy.protected_files, variant="outline"),
            "🔒",
        ),
    ]
    side = [
        admin_card("Tests", _tests_card(), "✅"),
        admin_card("Can a request be handed off?", _severity_table(), "📤"),
    ]
    return card_grid(main, side)


# Fix G30: plain labels for the Agent standard card (no field names on screen). List fields take
# one item per line.
AGENT_TEXT_LABELS = {
    "agent_list_section": "Agents section",
    "agent_state_class": "State class",
    "agent_build_method": "Build method",
    "agent_run_method": "Run method",
    "agent_synthesizer": "Synthesizer agent",
    "agent_list_file": "Agent list file",
    "agent_module_field": "Module field",
    "agent_class_field": "Class field",
    "agent_prereq_field": "Prerequisites field",
    "agent_enabled_field": "Enabled field",
    "agent_llm_call": "LLM call to fake in tests",
}
AGENT_LIST_LABELS = {
    "agent_workflow_files": "Workflow files",
    "agent_step_files": "Step files",
    "agent_result_keys": "Per-agent result keys",
    "agent_reserved_keys": "Reserved state keys",
    "agent_required_fields": "Required agent fields",
}
AGENT_REMINDER = "Also add the agent folders to Allowed folders."


def _agent_card(policy: Policy, editable: bool, draft: dict | None):
    switches = _draft(draft, "triggers", {})
    on = bool(switches.get(AGENT_SWITCH, policy.agent_standard_on))
    rows = [
        dmc.Switch(
            label="Agent standard on",
            checked=on,
            disabled=not editable,
            id={"type": "adm-switch", "tab": TAB_BUILD, "name": AGENT_SWITCH},
        )
    ]
    for name, label in AGENT_LIST_LABELS.items():
        value = _draft(draft, name, getattr(policy, name))
        text = value if isinstance(value, str) else "\n".join(value)
        rows.append(_agent_box(name, label, text, editable, multiline=True))
    for name, label in AGENT_TEXT_LABELS.items():
        value = str(_draft(draft, name, getattr(policy, name)))
        rows.append(_agent_box(name, label, value, editable))
    rows.append(dmc.Text(AGENT_REMINDER, size="xs", c="dimmed"))
    return dmc.Stack(rows, gap=4)


def _agent_box(name: str, label: str, value: str, editable: bool, multiline: bool = False):
    if not editable:
        # The values are code names (paths, class names), so they sit in outline chips.
        words = value.splitlines() if multiline else [value]
        shown = word_chips([w for w in words if w], variant="outline")
        return dmc.Stack([dmc.Text(f"{label}:", size="sm"), shown], gap=2)
    box = dmc.Textarea if multiline else dmc.TextInput
    extra = {"autosize": True, "minRows": 1, "description": "one per line"} if multiline else {}
    return box(
        label=label, value=value, id={"type": "adm-field", "tab": TAB_BUILD, "name": name},
        size="xs", **extra,
    )


def _zone_cards(zones):
    """Read view: one card per zone, the name as a pill, then description, examples, patterns."""
    if not zones:
        return dmc.Text("Nothing here yet.", style=da_styles.EMPTY_TEXT)
    return dmc.Stack(
        [
            dmc.Paper(
                [
                    dmc.Badge(z.name, variant="light", tt="none"),
                    dmc.Text(z.description, size="sm", mt=4),
                    word_chips(list(z.examples), variant="outline"),
                    word_chips(list(z.path_patterns), variant="outline"),
                ],
                withBorder=True,
                p="xs",
            )
            for z in zones
        ],
        gap="xs",
    )


# Read only: how the build and test loop works (fixed in code, not set by an Admin).
TEST_FACTS = (
    "Requirement tests from the criteria, frozen before the code",
    "Code tests after the build, for branches and edge cases",
    "Tests run only in the server sandbox, never in the developer's folder",
    "A test with no result counts as Not proven and blocks the pass",
    "Every build saves a test report: input, expected, actual, pass or fail",
)
SEVERITY_HANDOFF = (
    ("Must fix", "No"),
    ("Should fix", "Yes, listed in the PR summary"),
    ("FYI", "Yes"),
)


def _tests_card():
    return dmc.Stack([dmc.Text(f"✅ {fact}", size="sm") for fact in TEST_FACTS], gap=2)


def _severity_table():
    head = dmc.TableThead(dmc.TableTr([dmc.TableTh("Severity"), dmc.TableTh("Can hand off?")]))
    body = dmc.TableTbody(
        [dmc.TableTr([dmc.TableTd(s), dmc.TableTd(answer)]) for s, answer in SEVERITY_HANDOFF]
    )
    return dmc.Table([head, body], withTableBorder=True)


# Plain names for the three core limits (spec section 8, "Shown as").
# Advanced limits keep their field names.
NUMBER_LABELS = {
    "build_max_rounds": "Max fix rounds",
    "build_test_timeout_seconds": "Test time limit (seconds)",
    "max_files": "Max files per request",
    "max_material_decisions": "Decision limit",
    "advice_suggest_times": "Suggest a design advice rule after this many times",
    "advice_suggest_requests": "...in at least this many different requests",
    "workspace_max_file_kb": "Largest file the scan reads (KB)",
}


def _number_fields(policy: Policy, names: tuple[str, ...], editable: bool, draft: dict | None):
    return dmc.Stack([_number_field(policy, n, editable, draft) for n in names], gap=2)


def _number_field(
    policy: Policy, name: str, editable: bool, draft: dict | None, tab: str = TAB_BUILD
):
    value = str(_draft(draft, name, getattr(policy, name)))
    hint = field_bounds(name)
    label = NUMBER_LABELS.get(name) or field_label(name)
    if not editable:
        return dmc.Text(f"{label}: {value}" + (f"   (allowed: {hint})" if hint else ""), size="sm")
    # A number box with − / + buttons; the server still checks the bounds on save.
    return dmc.NumberInput(
        label=label,
        description=f"allowed: {hint}" if hint else None,
        value=int(value) if value.lstrip("-").isdigit() else value,
        id={"type": "adm-field", "tab": tab, "name": name},
        size="xs",
    )


def _model_field(policy: Policy, name: str, label: str, editable: bool, draft: dict | None):
    value = _draft(draft, name, getattr(policy, name))
    if not editable:
        return dmc.Text(f"{label}: {value or '(use .env)'}", size="sm")
    return dmc.TextInput(
        label=label,
        description="empty = use the model from .env",
        value=value,
        id={"type": "adm-field", "tab": TAB_BUILD, "name": name},
        size="xs",
    )


def _triggers(policy: Policy, editable: bool, draft: dict | None):
    chosen = _draft(
        draft,
        "triggers",
        {t.name: t.on for t in policy.escalation_triggers}
        | {LOCK_CHAT_SWITCH: policy.escalation_lock_chat},  # Phase 10: the sixth switch
    )
    return dmc.Stack(
        [
            dmc.Switch(
                label=TRIGGER_LABELS.get(name, name),
                checked=bool(on),
                disabled=not editable,
                id={"type": "adm-switch", "tab": TAB_BUILD, "name": name},
            )
            for name, on in chosen.items()
            if name != AGENT_SWITCH  # drawn in the Agent standard card
        ],
        gap=4,
    )
