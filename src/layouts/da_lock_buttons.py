"""Lock every action button while a request waits on the AI (B2 S5), and say why a button is off.

One walk over the drawn page, so no screen needs its own rule. The stop buttons stay usable:
a person must always be able to cancel a build or a test.
"""

import dash_mantine_components as dmc
from dash import html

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
