# Fix G22 plan: two folder buttons, not three

Spec: `specs/fix-g-22.md`. Branch `phase-g-fix-22`, cut from `origin/auto/phases-7-10` at dd02380
(G21 merged; G17 "Use /<folder>" is in this code). Plan review round 1 found the first draft was
written against an old base (G16); this version is checked against dd02380.

## Cause
`_buttons_for` (src/agents/da_workspace_flow.py:713) at `start` with a linked folder returns
"Choose workspace folder" plus "Change folder". The layout (`_workspace_buttons`,
src/layouts/da_developer_assistant_page.py:1138) adds a hidden `Use remembered folder` button in
front; `USE_BODY` (src/callbacks/screen_callbacks/da_workspace_callbacks.py:94) shows it as
"Use /<name>" and makes it `filled` when the browser remembers a folder. So three buttons show.
The filled style of "Use /<folder>" (C1) therefore already exists (G17 B2): no layout change.

## Decisions
- At linked start the flow offers only `change_folder` ("Pick a different folder", light). The
  `USE_BODY` 4th output (variant of the Choose button) points at a button that is then absent at
  linked start. Dash already tolerates this at `ws_ready`, where Choose is absent too.
- "Use /<folder>" is the G17 browser-memory button: it appears when this browser remembers a folder,
  not per request. G22-2 is read as "the server offers only Choose at an unlinked start"; if the
  browser remembers a folder, G17 still shows Use there. Not changed (outside this fix); named in
  the PR body.

- Plan review round 2: APPROVED (0 Must fix). Added from its Should fix items: the P26 chat line
  `different_folder_text` (da_workspace_flow.py:328, "Use Change to link it") names
  `CHANGE_FOLDER_LABEL` in step 1, with its test (test_da_workspace_flow_check.py:190); the P26
  same-name check is now reachable from the picker only at `ws_blocked` ("Choose another folder"),
  since linked start no longer offers Choose (spec intent; goes in the PR body with the two
  browser-memory cases: nothing remembered = one light button, another folder remembered = Use
  shows that name); precedent for the absent Choose button is `ws_blocked` (Use absent), with
  `suppress_callback_exceptions=True`; rename the test at line 203.

## Steps

0. **Current phase** in CLAUDE.md: set to Fix G22 (spec, plan, branch), keep G21 as merged, drop the
   oldest merged line, stay under 6,000 bytes. Commit "G22 step 0".

1. **Labels and button lists** (`da_workspace_flow.py`).
   - `CHANGE_FOLDER_LABEL = "Pick a different folder"` (key `change_folder` stays).
   - `_buttons_for` at `start`: linked -> `[(CHANGE_FOLDER_KEY, CHANGE_FOLDER_LABEL)]`; not linked ->
     `[(CHOOSE_KEY, CHOOSE_LABEL)]`. Update its docstring and the `ws_ready` wrong-step sentence.
   - Tests in `tests/test_da_workspace_flow_check.py` (lines 210, 288, 291; rename the test at 287
     to `..._pick_a_different_folder`): linked start = ["Pick a different folder"]; unlinked start =
     ["Choose workspace folder"]; ws_ready = ["Pick a different folder"].
   - Proof: `pytest tests/test_da_workspace_flow_check.py`.

2. **Layout, docs, old tests, new tests.**
   - Fix comments saying "Change folder" in `da_developer_assistant_page.py` (1130, 1160) and
     `da_workspace_panel.py:107`; README.md:527 and docs/workspace-work-test.md:99.
   - Update `tests/test_da_g13_popup_shape.py:45,51` and `tests/test_da_workspace_screen.py:120` to the
     new label. `tests/test_da_build_screen.py:121` only checks absence: untouched.
   - New `tests/test_da_g22_folder_buttons.py`:
     - G22-1: layout of a linked start: button ids in order = Use (id `use_remembered`), then
       `change_folder`; Use is drawn hidden, `change_folder` is light; `USE_BODY` sets the text
       `'Use /' + chip.name` and `'filled'`; no Choose button.
     - G22-2: unlinked start: only the Choose button is a folder-picker button (Use stays hidden).
     - G22-4: the flow constants, `WORKSPACE_NOTES`, wrong-step messages and every `.py` under `src/`
       contain no "Change folder".
   - G22-3: existing P26 browser test (`test_da_workspace_browser.py:364`, key unchanged) must pass;
     run it (it may skip if no browser is installed; say so).
   - Proof: the files above plus `tests/test_da_workspace_browser.py`.

3. **Full checks**: the 5 batches (Z1 to Z5), `ruff check .`, smoke check. Then code review.

## Open questions
None.
