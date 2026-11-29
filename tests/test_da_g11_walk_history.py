"""G11 step 5 (W4, G11-4, G11-5): the walk trail, Back, Top and the breadcrumb steps."""

from callbacks.screen_callbacks.da_capability_map_callbacks import next_state
from layouts.da_capability_map_view import (
    CRUMB_STEP_TYPE,
    MAP_BACK_ID,
    MAP_TOP_BUTTON_ID,
    START_STATE,
    after_tap,
    crumb_steps,
    crumb_text,
    go_back,
)


def _walk(*modules):
    state = after_tap(START_STATE, {"id": "Markdown", "kind": "capability"})
    for name in modules:
        state = after_tap(state, {"id": name, "kind": "module"})
    return state


def test_walk_back_back_top():
    state = _walk("md_writer", "md_utils")
    assert crumb_text(state) == "All capabilities > Markdown > md_writer > md_utils"
    state = go_back(state)
    assert state["module"] == "md_writer" and "trail" not in state
    state = go_back(state)
    assert state == {"cap": "Markdown", "module": ""}
    assert next_state(MAP_TOP_BUTTON_ID, _walk("a", "b"), None, None) == START_STATE


def test_eight_steps_show_six_with_dots():
    state = _walk(*[f"m{i}" for i in range(7)])  # All, cap, 6 trail steps... plus current = 9
    steps = crumb_steps(state)
    assert len(steps) == 7 and steps[0][0] == "..."
    assert steps[-1] == ("m6", None)


def test_click_on_a_step_cuts_the_trail():
    state = _walk("m0", "m1", "m2")
    # steps: All, Markdown, m0, m1, m2 (current)
    new = next_state(CRUMB_STEP_TYPE, state, None, 3)
    assert new["module"] == "m1" and new["trail"] == [{"cap": "Markdown", "module": "m0"}]
    assert next_state(CRUMB_STEP_TYPE, state, None, 0) == START_STATE
    assert next_state(MAP_BACK_ID, new, None, None)["module"] == "m0"


def test_jump_to_module_opens_level_3_pushes_the_trail_and_back_returns():
    from layouts.da_capability_map_view import MAP_JUMP_ID, module_names

    graph = {"files": {"a.py": {"module": "zeta"}, "b.py": {"module": "alpha"}}}
    assert module_names(graph) == ["alpha", "zeta"] and module_names(None) == []
    state = next_state(MAP_JUMP_ID, _walk("m0"), None, "zeta")
    assert state["module"] == "zeta" and state["trail"] == [{"cap": "Markdown", "module": "m0"}]
    assert next_state(MAP_BACK_ID, state, None, None)["module"] == "m0"
    assert next_state(MAP_JUMP_ID, START_STATE, None, "zeta")["module"] == "zeta"


def test_search_hit_pushes_the_trail_and_old_state_without_trail_reads():
    state = _walk("m0")
    new = next_state("da-map-hit", state, None, "m9")
    assert new["module"] == "m9" and new["trail"][0]["module"] == "m0"
    assert go_back({"cap": "X", "module": "y"}) == {"cap": "X", "module": ""}
