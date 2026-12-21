"""G29 step 14: catalog seniors are Admins (A-8, A-9, G29-16)."""

import pytest

from agents import da_escalation_routing as routing
from agents.da_escalation_routing import route_for
from layouts import da_admin_catalog_tab as tab
from pydantic_classes.da_escalation_models import ADMIN_LABEL, UNASSIGNED
from pydantic_classes.da_rulebook_models import Capability
from tests.da_tree import all_text, components

ADMINS = (("ADM001", "Dee Tan"), ("ADM002", "Lee Ong"))


def cap(named, backup=""):
    return Capability(
        name="Limits", description="d", named_senior=named, backup_senior=backup,
        path_patterns=["*limits*"],
    )  # fmt: skip


@pytest.fixture
def configured(make_settings, monkeypatch):
    """Routing knows the settings (as the app does at start); the Admin list is DA_ADMIN_IDS."""
    settings = make_settings(admin_ids=("ADM001", "ADM002"))
    monkeypatch.setattr(routing, "_settings", settings)
    return settings


def test_route_skips_a_named_senior_who_is_not_an_admin(configured):
    route = route_for([cap("adm001", "ADM002")], "Limits", [])
    assert route.senior_label == "adm001"  # on the list (capitals ignored)

    route = route_for([cap("old-lead", "ADM002")], "Limits", [])
    assert route.senior_label == "ADM002" and route.backup_label == ""

    route = route_for([cap("ADM001", "old-deputy")], "Limits", [])
    assert route.senior_label == "ADM001" and route.backup_label == ""


def test_route_with_no_admin_senior_goes_to_all_admins(configured):
    route = route_for([cap("old-lead", "old-deputy")], "Limits", [])
    assert route.senior_label == UNASSIGNED
    assert routing.with_admin_fallback(route).senior_label == ADMIN_LABEL


def test_route_is_unchanged_when_routing_is_not_configured(monkeypatch):
    monkeypatch.setattr(routing, "_settings", None)
    assert route_for([cap("old-lead", "old-deputy")], "Limits", []).senior_label == "old-lead"


def test_the_read_table_shows_a_not_an_admin_pill(published_rulebook):
    caps = [cap("ADM001", "old-deputy")]
    text = all_text(tab.catalog_list(caps, [], admins=ADMINS))
    assert text.count("Not an Admin") == 1


def test_the_editor_senior_cells_are_admin_dropdowns(published_rulebook):
    caps = [cap("ADM001", "old-deputy")]
    version = published_rulebook.model_copy(deep=True)
    version.rulebook.policy.capabilities = caps
    view = tab.catalog_view(version, editable=True, admins=ADMINS)
    selects = {
        c.id["col"]: c for c in components(view, "Select")
        if isinstance(c.id, dict) and c.id.get("table") == tab.CATALOG_TABLE
    }  # fmt: skip
    named, backup = selects["named_senior"], selects["backup_senior"]
    assert named.clearable and backup.clearable  # empty allowed
    assert {"value": "ADM001", "label": "Dee Tan (ADM001)"} in named.data
    assert named.value == "ADM001"
    # a saved person who left the list stays selectable, marked, so Save does not drop it
    assert {"value": "old-deputy", "label": "old-deputy (Not an Admin)"} in backup.data
    assert backup.value == "old-deputy"


def test_the_create_capability_dialog_uses_the_admin_dropdown(published_rulebook):
    sug = type("Sug", (), {"name": "N", "description": "D", "modules": ["a.py"], "title": "T",
                           "confidence": "High", "counts": "", "from_links": False})()  # fmt: skip
    dialog = tab._suggestion_dialog(sug, admins=ADMINS)
    named = [c for c in components(dialog, "Select") if str(c.id["uid"]).endswith("|named")]
    assert named and {"value": "ADM002", "label": "Lee Ong (ADM002)"} in named[0].data
