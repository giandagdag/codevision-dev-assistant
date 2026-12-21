"""Lock every action button while a request waits on the AI (B2 S5), and say why a button is off.

One walk over the drawn page, so no screen needs its own rule. The stop buttons stay usable:
a person must always be able to cancel a build or a test.
"""

import dash_mantine_components as dmc
from dash import html

from agents.da_disabled_reasons import (
    SEND_TO_SENIOR_END,
    SEND_TO_SENIOR_START,
    STEP_BUTTON_LABELS,
)
from agents.da_question_popup import HELP_CHOICE

CHOICE_BUTTON_TYPE = "da-choice"  # same value as CHOICE_TYPE in the page layout (it imports us)
ALLOWED_LABELS = ("Cancel build", "Cancel test")  # Home is a link, not a button
OFF_CLASS = "da-off-hint"  # marks a hint already added, so a second walk skips it


def lock_buttons(component) -> None:
    """Set disabled=True on every dmc.Button under `component`, except the stop buttons."""
    if component is None or isinstance(component, (str, int, float)):
        return
    if isinstance(component, (list, tuple)):
        for part in component:
            lock_buttons(part)
        return
    if isinstance(component, dmc.Button) and component.children not in ALLOWED_LABELS:
        component.disabled = True
    lock_buttons(getattr(component, "children", None))


# Fix G29 R-4: every kind of component that lets a person press, type or pick something.
VIEWER_CONTROL_TYPES = frozenset(
    {
        "Button", "ActionIcon", "Textarea", "TextInput", "PasswordInput", "Input", "NumberInput",
        "Select", "NativeSelect", "MultiSelect", "Checkbox", "CheckboxGroup", "Radio",
        "RadioGroup", "Switch", "SegmentedControl", "Chip", "ChipGroup", "Upload", "FileInput",
    }
)  # fmt: skip
# What stays on for a viewer: the PDF download buttons and the "See findings" jump (both only read).
VIEWER_KEEP_IDS = ("da-tests-report-download", "da-tester-see-findings")


def _is_kept_for_viewer(component) -> bool:
    component_id = getattr(component, "id", None)
    name = component_id.get("type") if isinstance(component_id, dict) else component_id
    return name in VIEWER_KEEP_IDS or str(getattr(component, "children", "")).startswith("Download")


def lock_for_viewer(component) -> None:
    """Fix G29 R-4: someone else's request. Disable every control under `component` with no
    exception but the PDF downloads and the view jumps. Tabs, links and text are not controls, so
    they stay as they are. `lock_buttons` is untouched: it is the busy lock of the owner's page."""
    if component is None or isinstance(component, (str, int, float)):
        return
    if isinstance(component, (list, tuple)):
        for part in component:
            lock_for_viewer(part)
        return
    kind = type(component).__name__
    if kind in VIEWER_CONTROL_TYPES and "disabled" in getattr(component, "_prop_names", ()):
        if not _is_kept_for_viewer(component):
            component.disabled = True
    lock_for_viewer(getattr(component, "children", None))


def is_step_button(button) -> bool:
    """G16 C9: a button that moves the request on (Confirm, Build, Dispute, Send ... my senior,
    Accept test plan). Show details, downloads, copy and the tabs are not on the list."""
    text = str(button.children)
    button_id = getattr(button, "id", None)
    # G16 fix (#144 B): every choice in the chat composer bar moves the step, except the help one
    # and the stop buttons (a person must always be able to cancel a build or a test)
    if isinstance(button_id, dict) and button_id.get("type") == CHOICE_BUTTON_TYPE:
        return text != HELP_CHOICE and text not in ALLOWED_LABELS
    return text in STEP_BUTTON_LABELS or (
        text.startswith(SEND_TO_SENIOR_START) and text.endswith(SEND_TO_SENIOR_END)
    )


def block_step_buttons(component, reason: str) -> None:
    """G16 C9: turn off the step buttons under `component` and say why on hover and Tab. Touches
    only those buttons, so reading and copying stay on (unlike `lock_buttons`)."""
    _switch_off_steps(component)
    explain_disabled(component, lambda button: reason if is_step_button(button) else "")


def _switch_off_steps(component) -> None:
    if component is None or isinstance(component, (str, int, float)):
        return
    if isinstance(component, (list, tuple)):
        for part in component:
            _switch_off_steps(part)
        return
    if isinstance(component, dmc.Button) and is_step_button(component):
        component.disabled = True
    _switch_off_steps(getattr(component, "children", None))


def off_hint(button, reason: str):
    """G13 U1: a disabled button inside a hover and focus hint with the reason. A button that is
    on, or a reason that is empty, comes back unchanged. The span takes the hover and the Tab key,
    because a disabled button takes neither."""
    if not reason or not getattr(button, "disabled", False):
        return button
    return dmc.Tooltip(
        html.Span(button, tabIndex=0, className=OFF_CLASS),
        label=reason, multiline=True, w=320, withinPortal=True,
        events={"hover": True, "focus": True, "touch": True},
    )  # fmt: skip


def explain_disabled(component, reason_for) -> None:
    """Wrap every disabled button under `component` that `reason_for(button)` can explain (it
    returns "" for the buttons that are not on the list)."""
    if isinstance(component, list):
        component[:] = [_explained(part, reason_for) for part in component]
        return
    children = getattr(component, "children", None)
    if isinstance(children, list):
        component.children = [_explained(part, reason_for) for part in children]
    elif children is not None and not isinstance(children, (str, int, float)):
        component.children = _explained(children, reason_for)


def _explained(part, reason_for):
    if isinstance(part, dmc.Tooltip):
        inner = getattr(part, "children", None)
        if getattr(inner, "className", "") == OFF_CLASS:
            return part  # already explained
    if isinstance(part, dmc.Button):
        # a Button built with no `disabled` argument has no such attribute at all
        return off_hint(part, reason_for(part)) if getattr(part, "disabled", False) else part
    explain_disabled(part, reason_for)
    return part
