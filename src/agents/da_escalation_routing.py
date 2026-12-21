"""Who gets an escalation (Phase 10 spec section 8). Plain code: the AI never routes.

The catalog is the ACTIVE rulebook's (a senior who left should not keep getting escalations,
D-J), so callers pass `active.rulebook.policy.capabilities`, not the request's pinned copy.
"""

from agents.da_admin_access import is_admin
from agents.da_admin_list import is_on_admin_list, load_admin_list
from agents.da_enhance_checks import lookup_capability
from configs.da_config import Settings
from pydantic_classes.da_escalation_models import ADMIN_LABEL, NOBODY, UNASSIGNED, Route
from pydantic_classes.da_rulebook_models import Capability

NO_ADMIN_LINE = (
    "No Admin is known, so the request to install the package was not sent. "
    "Use an installed package or the standard library instead."
)
NOBODY_LINE = (
    "Nobody can answer this yet: name a senior for {capability} in Admin -> Capability catalog."
)

# G13 Q5: the escalation helper has no settings in hand, so the app hands them over once at start.
# Unset (as in most tests) keeps "Unassigned" as it was.
_settings: Settings | None = None


def configure_admins(settings: Settings | None) -> None:
    global _settings
    _settings = settings


def is_configured() -> bool:
    return _settings is not None


def admins_available() -> bool:
    # G29: the Admin list file first, DA_ADMIN_IDS only while the file is missing (same loader)
    return _settings is not None and bool(load_admin_list(_settings).lan_ids)


def is_admin_user(user_id: str) -> bool:
    return _settings is not None and is_admin(_settings, user_id)


def with_admin_fallback(route: Route) -> Route:
    """No senior or backup: every Admin user, else nobody (G13 Q5). Not configured: unchanged."""
    if route.senior_label != UNASSIGNED or _settings is None:
        return route
    return route.model_copy(
        update={"senior_label": ADMIN_LABEL if admins_available() else NOBODY}
    )


def admin_route() -> Route:
    """G13 K4: the Q5 route without the senior step. Not configured (most tests): Unassigned."""
    return with_admin_fallback(Route())


def route_for(
    capabilities: list[Capability], capability_name: str, planned_paths: list[str]
) -> Route:
    """Pick the capability, then its named senior, then the backup, else Unassigned.

    `capability_name` is the confirmed target's capability (enhancement). Without one, the
    catalog lookup on the planned files decides: the first planned file's capability is used and
    the others are listed on the row."""
    found = _by_name(capabilities, capability_name)
    others: list[str] = []
    if found is None:
        matches = [c for c in (lookup_capability(p, capabilities) for p in planned_paths) if c]
        if matches:
            found = matches[0]
            others = _unique_names(matches[1:], skip=found.name)
    if found is None:
        return Route()
    return _route_of(found, others)


def _by_name(capabilities: list[Capability], name: str) -> Capability | None:
    if not name:
        return None
    return next((c for c in capabilities if c.name == name), None)


def _unique_names(items: list[Capability], skip: str) -> list[str]:
    names: list[str] = []
    for item in items:
        if item.name != skip and item.name not in names:
            names.append(item.name)
    return names


def _admin_or_blank(name: str) -> str:
    """G29 A-9: a senior who is not on the Admin list counts as missing. Read now, because this
    runs when an escalation is made, not on a click. Routing not configured (tests): unchanged."""
    name = name.strip()
    if _settings is None or is_on_admin_list(_settings, name):
        return name
    return ""


def _route_of(capability: Capability, others: list[str]) -> Route:
    named = _admin_or_blank(capability.named_senior)
    backup = _admin_or_blank(capability.backup_senior)
    senior = named or backup or UNASSIGNED
    return Route(
        capability=capability.name,
        other_capabilities=others,
        senior_label=senior,
        backup_label=backup if senior != backup else "",
    )


def is_unassigned(senior_label: str) -> bool:
    return senior_label == UNASSIGNED


def matches_senior(senior_label: str, backup_label: str, user_id: str) -> bool:
    """Spec section 8 step 3: a row shows to a user whose ID matches either label. At home the
    label is the ID (D-G). Unassigned rows show to every senior."""
    who = user_id.strip()
    return is_unassigned(senior_label) or who in (senior_label, backup_label)
