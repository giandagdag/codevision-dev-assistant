"""Fix G14 step 9 (I9, G14-6b): the Find button is renamed and sits in an Actions cell."""

from db_table_functions.db_tbl_da_rulebook import get_active_version
from layouts import da_admin_catalog_tab as tab
from tests.test_da_admin_page import all_text

HINT = "Another catalog job is running: Re-checking programs."


def _walk(node):
    """Every component below `node` (a component holds a list, one child or text)."""
    kids = getattr(node, "children", None) or []
    for child in kids if isinstance(kids, list) else [kids]:
        if not isinstance(child, str):
            yield child
            yield from _walk(child)


def _caps(db_path):
    return get_active_version(db_path).rulebook.policy.capabilities


def test_the_button_has_the_new_label_and_the_table_an_actions_header(
    db_path, published_rulebook, monkeypatch
):
    monkeypatch.setattr(tab, "running_since", lambda: None)
    caps = _caps(db_path)

    text = all_text(tab.catalog_list(caps, []))

    assert tab.FIND_BUTTON == "Find unassigned related programs"
    assert text.count(tab.FIND_BUTTON) == len(caps) and "Actions" in text


def test_the_button_is_in_the_last_cell_of_the_row_not_the_name_cell(
    db_path, published_rulebook, monkeypatch
):
    monkeypatch.setattr(tab, "running_since", lambda: None)
    caps = _caps(db_path)

    rows = [n for n in _walk(tab.catalog_list(caps, [])) if type(n).__name__ == "TableTr"]

    body_rows = rows[1:]  # row 0 is the header
    assert len(body_rows) == len(caps)
    for row in body_rows:
        assert tab.FIND_BUTTON not in all_text(row.children[0])
        assert tab.FIND_BUTTON in all_text(row.children[-1])


def test_the_greyed_button_names_the_running_job_in_its_title(
    db_path, published_rulebook, monkeypatch
):
    monkeypatch.setattr(tab, "running_since", lambda: "now")
    monkeypatch.setattr(tab, "read_status", lambda: {"mode": "recheck"})
    caps = _caps(db_path)

    spans = [
        n for n in _walk(tab.catalog_list(caps, []))
        if isinstance(getattr(n, "id", None), dict) and n.id["type"] == tab.FIND_HINT_TYPE
    ]

    assert tab.find_job_text() == HINT
    assert len(spans) == len(caps) and {s.title for s in spans} == {HINT}
    monkeypatch.setattr(tab, "running_since", lambda: None)
    assert tab.find_job_text() == ""
