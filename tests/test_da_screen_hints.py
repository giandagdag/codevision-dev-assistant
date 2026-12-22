"""Fix G9 step 15: hint lines under Re-scan and Ready for handoff, the Missing backup chip at the
right end (S1, S3, G9-19, G9-20). The pixel positions are checked by the browser test."""

from agents.da_handoff_flow import HANDOFF_HINT
from agents.da_handoff_screen import READY_KEY, HandoffBox
from agents.da_refine_flow import RESCAN_KEY
from agents.da_refine_screen import RESCAN_HINT
from layouts.da_admin_catalog_tab import MISSING_CHIP_LABEL, catalog_view
from layouts.da_developer_assistant_page import button_hints
from tests.da_tree import all_text, by_id


def _texts(blocks) -> list[str]:
    return [all_text(block) for block in blocks]


def test_the_hint_constants_say_what_the_spec_says():
    assert RESCAN_HINT == "Reads your own edits so the Tester checks them."
    # G17 C-S2: the Handoff hint replaces the old Check my folder hint.
    assert HANDOFF_HINT == (
        "Last step: checks your folder still matches the tested version, then hands off."
    )


def test_g9_20_each_button_shows_its_hint_only_when_the_button_is_there():
    rescan = [(RESCAN_KEY, "Re-scan")]
    ready = HandoffBox(
        offered=True, browser_buttons=[(READY_KEY, "Ready for handoff")], hint=HANDOFF_HINT
    )

    assert _texts(button_hints(rescan, None)) == [RESCAN_HINT]
    assert _texts(button_hints([], ready)) == [HANDOFF_HINT]
    assert _texts(button_hints(rescan, ready)) == [RESCAN_HINT, HANDOFF_HINT]
    assert button_hints([], HandoffBox()) == []


def test_g9_19_the_missing_backup_chip_is_labelled_and_sits_at_the_right_end(published_rulebook):
    chip = by_id(catalog_view(published_rulebook), "adm-cat-missing")

    assert chip.children == MISSING_CHIP_LABEL == "Show: Missing backup"
