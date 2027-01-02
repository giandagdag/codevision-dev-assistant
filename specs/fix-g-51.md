# Fix G51: no wrong "Switch" offer, and no outdated "Phase" texts

Version 1.0, 2 Jan 2027. Handoff note and spec for another thread. Gian picked these two items from the findings in
`claude/user-guide-requirements.md` (items 2 and 4). Points marked **(chat)** were added by Claude chat after reading the
code and trying the fix in a cloud copy. Gian can change them before the build.

**Lane: full, small (3 steps).** Not the quick fix lane: it changes logic and about 11 files.
**Branch `phase-g-fix-51`, cut from the newest `origin/main`** (checked at d4e664b, G50 is merged there).
Commit this spec as `specs/fix-g-51.md` first. Commit subjects "G51 step N". PR into `main`.
Z2, Z3 and Z5 of G13 Part 0 apply. **Protected folders:** no step changes `ops/` or `.claude/`.
**No new library. Public repo rule:** made-up data only.

## Gian's home laptop is off: build in the cloud

| Topic | How |
|---|---|
| Where | This thread builds in its own cloud workspace. Get the repo `giandagdag/codevision-dev-assistant` with **push** access. If that is refused, tell Gian the exact reason and stop |
| Setup | `CLAUDE_CODE_REMOTE=true bash scripts/da_cloud_setup.sh`. Then `.venv/bin/python -m pytest`, `.venv/bin/python -m ruff check .`, `.venv/bin/python src/da_smoke_check.py` |
| Roles | The chief and its workers run on the laptop, so they are not there. This thread is the builder. Gian allows the two reviewers as subagents: `plan-reviewer` and `code-reviewer` (instructions in `.claude/agents/`), limits as in `CLAUDE.md` |
| Full tests | The GitHub run on the push is the full run. Locally run the tests of the step and its callers |
| Questions | Ask Gian in the thread, not through a needs-gian issue. Nobody on the laptop reads them now |
| Merge | `CLAUDE.md` lets only the chief merge. With the laptop off, **Gian merges the green PR himself** on github.com. Do not merge for him unless he says so in that thread |
| Laptop back on | Do not add G51 to the laptop's queue. If the PR is still open then, tell Gian: the chief may pick it up |

## Part 0. Do this first: tests that broke on 1 January 2027

Added 2 Jan 2027, after the full test run. Three tests have the year 2026 typed in, and new requests are now called
`CVDA-2027-...`. They fail on **unchanged** `main` too, so GitHub is red for every PR until this is fixed:

- `tests/test_da_smoke_check.py::test_fake_provider_prints_the_first_four_items`
- `tests/test_da_smoke_check.py::test_fake_provider_prints_the_four_rulebook_items`
- `tests/test_da_smoke_check.py::test_fake_provider_prints_the_four_understand_items`

| # | Piece |
|---|---|
| Y1 | These tests take the year from the clock, the same way the app makes the ID. Never type 2027 |
| Y2 | The browser and e2e tests were not run with this check. Look at the first GitHub run for more tests of this kind, and fix them the same way. Only tests change, never `src/` |

This is step 1, in its own commit, so it can be merged on its own if the rest waits.

## Part 1. The wrong offer

**What happens.** Home, "Change an existing program", confirm a program, fill in the form, Submit. The chat then says
"This sounds like a change to `...`, which already exists. Switch to Enhance or fix?", with two buttons. The request
already **is** such a change.

**Cause.** `agents/da_understand_flow.py::submit_form` (line 448) calls `maybe_offer_switch` for every request. It is meant
for card 1 ("Start a change request") only.

**What the buttons do (tried).**
- "Switch to Enhance or fix": the red line "Find round 1 is already saved." Nothing is lost.
- "No, this is new" (read in the code, not tried): the chat says "Understood: this stays a new program.", which is untrue.

| # | Piece |
|---|---|
| P1 | `agents/da_enhance_flow.py::maybe_offer_switch` returns None when the request already has an Enhance state (`read_enhance_state`) |
| P2 | `has_open_offer` is False for such a request, so an offer saved before this fix no longer shows its buttons |
| P3 | **(chat)** The guard lives in `da_enhance_flow.py`, in one small helper, not in `submit_form`. Then every caller is safe |

Card 1 keeps its offer, once, exactly as today.

## Part 2. Outdated texts

| # | File (line at d4e664b) | Today | New |
|---|---|---|---|
| T1 | `da_approach_flow.py` 727, `da_build_flow.py` 353, `da_enhance_help.py` 29, `da_refine_help.py` 38, `da_workspace_flow.py` 466 | "A senior developer will pick this up. (The escalations inbox comes in Phase 10.)" | "A senior developer will pick this up." (the text `da_handoff_flow.py` already uses) |
| T2 | `da_discover_flow.py` 235 | the same with "Phase 8" | the same as T1 |
| T3 | `da_approach_checks.py` 308 | "...It will be checked against your workspace in Phase 5." | "...It will be checked against your workspace folder before the build." |
| T4 | `layouts/da_developer_assistant_page.py` 253 | "Start a new change, or get your own code reviewed." | "Start a new change, or change an existing program." |
| T5 **(chat)** | `da_approach_flow.py` 1014, `da_understand_flow.py` 1447 | "...at any time. (A senior escalation inbox comes in a later phase.)" | "...at any time." |
| T6 **(chat)** | `da_approach_checks.py` 51 | "...has to change first (a later phase)." | "...has to change first." |
| T7 **(chat)** | `da_workspace_flow.py` 692 | "will be checked when the build runs (Phase 6 onwards)." | "will be checked when the build runs." |
| T8 **(chat)** | `da_build_flow.py` 1081 | "Changing it again is a later phase (Refine)." | "To change it, type what you need in the chat." |
| T9 **(chat)** | `da_admin_metrics.py` 301 | "N from before Phase 10" | "N from before the Inbox" |
| T10 **(chat)** | `da_workspace_flow.py` 107 | `BUILD_LABEL = "Build (coming in Phase 6)"` | remove it if nothing uses it (the search found no use) |

All files are in `src/agents/` unless a folder is named.

**Stays:** the "Review my code" card with "Coming in a later phase" (it is not built yet), and the "Comes in ..." fallback
in `da_admin_page.py`.

## Screens and flows this touches

**Request page, "Change an existing program", after the form**

| Item | Mark |
|---|---|
| Line "This sounds like a change to ..." | goes, on this kind of request only |
| Buttons "Switch to Enhance or fix" and "No, this is new" | go, on this kind of request only |
| Question card, functions-in-scope list, all other buttons, Summary tab | stays |

**Request page, "Start a change request", after the form**

| Item | Mark |
|---|---|
| The offer line and its two buttons | stays |

**Chat lines and red lines on the request page:** T1, T2, T3, T5, T6, T7, T8: changes (value only).
**Home:** the line under the title: changes (value only). Cards, search and list: stays.
**Admin, Overview, Health numbers:** Escalations line: changes (value only, T9). Everything else: stays.

Builder, plan step 1: check these lists against the code at the start of the branch. An item on that panel that is not
listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

No table or saved value changes. Chat lines already saved keep their old words. Plan warnings saved with the old T3 text
also keep it. A saved open offer on a "change a program" request no longer shows its buttons (P2). Its audit line stays.

## Tests (red first)

- **G51-1** Given a "Change an existing program" request at the form, when the form is submitted, then no `switch_offered`
  event is saved, `has_open_offer` is False, and the offer line is not in the chat. Red today.
- **G51-2** Given such a request with a `switch_offered` event from before the fix, then the page shows neither button.
- **G51-3** Given a card 1 request that names an existing program, then the offer comes once, and both buttons work
  (the tests in `test_da_enhance_switch_screen.py` and `test_da_enhance_flow_find.py` stay green, unchanged).
- **G51-4** Given `src/`, then no text a person can read says "Phase" and a number. Use `ast`: string constants, without
  docstrings. Allow nothing else without a reason next to it.

**Existing tests that change on purpose, and no others found in the trial:**
- `test_da_approach_checks.py::test_4_9_modify_of_a_path_no_hit_has_is_a_warning` (T3)
- `test_da_workspace_flow_rescan.py::test_5_17_an_edited_planned_file_is_changed_by_you_and_saved_as_scanned` (T7)
- `test_da_phase_10_admin.py::test_10_49_an_old_escalation_without_a_row_is_counted_as_get_help_from_the_audit` (T9)
- `HOME_SUBTITLE` in `test_da_request_header_browser.py` (T4). It stays green with the old text but proves nothing then.
- A test that compares the app version or the "Current phase" lines.

## Trial in a cloud copy (2 Jan, d4e664b)

P1, P2 and T1 to T9 were tried with all tests except the files named `*browser*` and `*e2e*`: 7,333 passed, 13 failed.
- **3** because of the new texts: the first three in the list above.
- **10 fail the same way without the change.** Three are the year tests of Part 0. Six want a browser without console
  errors or need something that the cloud workspace blocks (the icon website): `test_da_g37_packages.py` (2),
  `test_da_g39_admin_line.py`, `test_da_g39_build_tab.py::test_t7`, `test_da_g41_tab.py`, `test_da_g42_tab.py`. One is
  `test_da_g39_build_tab.py::test_c6_an_ordinary_memory_error_says_the_same`; its cause was not looked into.
- `test_da_enhance_e2e.py::test_9_50...` also fails with and without the change, because of the icon website.

Do not "fix" the seven others (or test_9_50) in the cloud. Look at the GitHub run: that is the one that counts.
The trial was not pushed. G51-1 to G51-4 are not written yet.

## Steps

1. Part 0, in its own commit.
2. Part 1 with G51-1 to G51-3.
3. Part 2 with G51-4 and the changed tests. `APP_VERSION` to "G51" and "Current phase" in `CLAUDE.md`. Checks, code
   review, PR.

## Acceptance

G51-1 to G51-4 pass. The GitHub run is green, ruff is clean, the smoke check passes. The PR has screenshots of Home and of
a "Change an existing program" request after the form.

## Check by Gian

1. Home says "Start a new change, or change an existing program."
2. "Change an existing program", confirm a program, fill in the form, Submit: no "Switch" line and no "Switch" button.
3. "Start a change request" that names an existing program: the offer still comes.
4. Press Get help: the chat does not mention a phase.

## Not in this fix

- The step bar never lights "5 Your review" (item 3 of the findings).
- The freshness check is not connected to the real Bitbucket (item 1).
- After the merge, tell the user guide thread: Home and Get help pictures can be taken again.
