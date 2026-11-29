"""G11-19 (AF-2): the new G11 screen words hold no raw field or setting names (DA_..., etc.).

The words come from constants, so the scan reads the constants and the lines built from them."""

from agents import da_find_related as find
from agents import da_placed_by as placed
from agents.da_admin_labels import raw_names_in
from layouts import da_capability_map_view as view
from layouts.da_admin_catalog_panels import HOW_PLACED_HEAD
from layouts.da_admin_catalog_tab import AI_SAYS_LABEL, EVIDENCE_LABEL, FIND_BUTTON
from tests.test_da_admin_label_scan import CODE_NAMES


def test_g11_19_the_new_screen_words_show_no_raw_names():
    lines = [
        find.NO_SEEDS,
        find.result_line("Markdown", 3, 1),
        placed.FOLDER_PATTERN,
        placed.AI_TAG,
        placed.CODE_LINKS,
        placed.FIND_RELATED,
        placed.ADDED_BY_ADMIN,
        placed.WAITING,
        placed.NOT_PLACED,
        view.JUMP_LABEL,
        view.TOP_LABEL,
        view.TWO_STEPS_LABEL,
        view.HOVER_MODULE_CLICK,
        view.HOVER_CAPABILITY_CLICK,
        find.NO_INDEX,
        FIND_BUTTON,
        EVIDENCE_LABEL,
        AI_SAYS_LABEL,
        HOW_PLACED_HEAD,
        *[words for _role, _colour, words in view.ROLE_LEGEND],
    ]

    assert all(lines)
    assert not [line for line in lines if raw_names_in(line, CODE_NAMES)]
