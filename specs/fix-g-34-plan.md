# Fix G34 plan: logos in the header and on the sign-in pages

Spec: `specs/fix-g-34.md`. Branch `phase-g-fix-34`, cut from `origin/main` at 69659d9 (G32 is merged,
PR #215, and the team works on `main` since PR #216). PR goes into `main`. Commit subjects
"G34 step N". Z1 to Z5 of G13 Part 0 apply.

## Checks at branch start

**Z1, green before the start** (untouched code, 22 Dec): `tests/ops` 735 passed; `test_da_a*` 928
passed, 1 skipped; `test_da_[b-f]*` 1039 passed, 2 xpassed; `test_da_[g-q]*` 1570 passed, 1 skipped
(the G12 safety net is in this batch); `test_da_[r-z]*` 1728 passed; `test_d[!a]*` 120 passed. Total
6120 passed, 0 failed. Batch 5 is run as two commands because two of its four patterns match no file
and pytest then refuses the whole command (the same as in G32).

**Panel check against the code.** Both lists in the spec match, and no listed item is missing.
- Header (`da_home_web_server.py:183-235`): the title text, "Developer Assistant", and the profile
  block with its menu. Nothing else is on it.
- Sign-in pages (`da_sign_in_pages.py:48-126`): the headings, the fields with Show/Hide, the buttons,
  links, messages, hidden token and the interim line (line 82). Not listed, so they stay: the
  "I'm on the Admin list" part with the setup code, "Back to sign in", and the password rules list.

**Z2, what already pins today's behaviour.** `test_da_g29_sign_in_pages.py`, `test_da_g29_session.py`,
`test_da_g32_sign_in_guard.py` (sign in, request, change password, sign out, guard),
`test_da_g29_server_wiring.py` (profile block and menu), `test_da_home_web_server.py` (shell) and
`test_da_g12_every_page_opens.py`. No extra characterisation test is needed.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md` (Current phase), new `src/web/da_brand.py`, `.gitignore`, `tests/conftest.py`, new `tests/da_brand_files.py`, new `tests/test_da_g34_brand.py` |
| 2 | `src/web/da_home_web_server.py`, `src/web/da_sign_in_pages.py`, `tests/test_da_g29_sign_in_pages.py` (line 91 only, spec C5), new `tests/test_da_g34_logos.py`, new `tests/test_da_g34_logos_browser.py` |
| 3 | `README.md`, `docs/build-work-test.md`, new `docs/g34-*.png` (made-up logos) |

No change to `ops/`, `.claude/`, the database, settings, `da_sign_in.py` or `OPEN_PATHS`.

## Steps

### Step 1: read the logo files (A1 to A5; T5, T7)
- `CLAUDE.md` Current phase: G34 in progress; G32 and G33 as the two most recent merged fixes; the
  G29 line goes.
- `da_brand.py`: `BRAND_DIR`, `CODEVISION_LOGO`, `UOB_LOGO`, and `logo_image(name) -> str | None`. It
  reads at most 1 MB plus one byte, so a huge file is never loaded whole. `FileNotFoundError` gives
  `None` with no log line. Any other `OSError` (a folder with that name, no permission), a file over
  1 MB, or one whose first 8 bytes are not the PNG signature gives `None` and one warning with the
  file name and the reason. Nothing is cached (A4).
- `.gitignore`: `/assets/brand/` with a one-line comment.
- `tests/conftest.py`: an autouse fixture points `BRAND_DIR` at an empty temp folder, so tests give the
  same result on a machine that has the real files. One exception: `tests/da_first_page_child.py` runs
  in its own process, where the fixture does not reach. It checks reply codes and library names only,
  so a real logo does not change its result.
- `tests/da_brand_files.py`: makes plain grey PNGs with the standard library (no new library).
- Callers: none yet, the module is new. `BRAND_DIR` is read inside the function, so the fixture works.
- Check: T5 (empty, renamed text file, over 1 MB, folder: `None` and exactly one log line; missing:
  `None` and no log line), exactly 1 MB is accepted, a file copied in later is found by the next call
  (A4), T7 (`git ls-files`, `git check-ignore`; skipped with no `.git`).

### Step 2: header and sign-in pages (B1 to B4, C1 to C5; T1 to T4, T6, T8)
Callers: `_header`: `da_home_web_server.py:143` only (no change). `_user_block`:
`da_home_web_server.py:231` only (it moves inside `_header`, the function is not changed). `_page`:
`da_sign_in_pages.py:73, 89, 105, 113` (signature the same, no change). `login_page`: lines 133, 140
and 143 (no change). Tests that read them: `test_da_g29_sign_in_pages.py:91` changes to "not there";
the others in the Z2 list need no change.
- Header left: the CodeVision picture (32 px high, alt "CodeVision") or today's text. Header right:
  the profile block; with a UOB file a group of profile block, vertical `dmc.Divider`, UOB picture
  (28 px high, alt "UOB"). With no UOB file the profile block is the direct child, exactly as today.
- Sign-in pages: `_page` puts the brand block (picture 40 px high, at most the card's width, or the
  text) and "Developer Assistant" above the page's own body. `object-fit: contain` keeps the picture's
  proportions when the width limit applies; the browser test checks this with a very wide PNG. With a UOB file it also draws a white
  60 px bar at the top of the page and gives the body a 60 px top padding (`box-sizing: border-box`),
  so the card is centered in the space under the bar and a short window scrolls. The bar scrolls with
  the page. With no UOB file neither the bar nor the padding is there.
- Remove the interim line.
- Check: T1 and T2 on the component tree; T3 and T4 on all four pages through the Flask test client,
  with both files, no files, and one file each way; T6 (the picture is inside the `/login` reply, no
  `src` points to an address, `OPEN_PATHS` equals the G32 value). T8 in a real browser with a signed-in
  person at 1366 and 1920 px: all header items inside the 60 px header and on one line, no two items
  overlap, UOB logo last, the menu opens with both entries. Also in the browser: `/login` in a short
  and in a narrow window, where the bar does not cover the card and the page scrolls to its end.

### Step 3: docs, screenshots and the finish (D1)
- README "Sign-in setup" and a new section in `docs/build-work-test.md`: folder, exact names, PNG
  under 1 MB, F5, copy again for each new ZIP folder, the same as `.env`.
- Screenshots with grey made-up logos: header at 1366 and 1920 px, sign-in page with and without files.
- Full pytest in the batches above (the G12 safety net included), ruff, smoke check, code review (max
  3 rounds, with the Z5 question), PR with `chief_tick.py pr`.

**Z4: after every step** the full batches run (they include the G12 safety net, R2 and R3), and the
counts go under Results. The next step starts only when they are green. They run again on the final
code after code review.

**Not in any commit:** `docs/g16-card-1366.png` and `docs/g16-card-1920.png` (the G16 browser test
writes them again at each run) and the stray `specs/parked-items.md.add`.

## Results
- Plan review: round 1 found 1 Must fix (full batches after every step), fixed. Round 2: approved, 0
  Must fix. Its FYI is taken: the browser test also checks that the divider has a height.
- Step 1 DONE (e8804ee). 8 new tests pass, ruff clean. Batches after the step, in the order of the Z1
  list: 735; 928 and 1 skipped; 1039 and 2 xpassed; 1578 and 1 skipped; 1728; 120. Total 6128 passed,
  0 failed.
- Step 2 DONE (7345c3c). 17 new tests pass, 6 of them in a real browser. Batches after the step: 735;
  928 and 1 skipped; 1039 and 2 xpassed; 1595 and 1 skipped; 1728; 120. Total 6145 passed, 0 failed.
- Step 3, docs and screenshots DONE: README, `docs/build-work-test.md`, `docs/g34-header-1366.png`,
  `docs/g34-header-1920.png`, `docs/g34-sign-in-1366.png` and `docs/g34-sign-in-no-logos-1366.png`. The
  logos in them are plain grey blocks and the person is made up. The batches of this step are the final
  ones, after code review.
- **Code review round 1 (22 Dec): PASS, 0 Must fix, 0 Should fix, 3 FYI.** Z5: no behaviour changes that
  the spec does not name. The FYIs, not changed: `ops/work_queue.json` has an edit in the working copy
  that is not from this fix (it is in no commit); the UOB logo has no width limit on the sign-in bar; and
  the header can wrap in a window much narrower than 1366 px. Check the last two with the real logos.
- **Final batches on ce91765 (all code and docs, G34-7):** `tests/ops` 735 passed; `test_da_a*` 928
  passed, 1 skipped; `test_da_[b-f]*` 1039 passed, 2 xpassed; `test_da_[g-q]*` 1595 passed, 1 skipped
  (the G12 safety net is in this one); `test_da_[r-z]*` 1728 passed; `test_d[!a]*` 120 passed. Total 6145
  passed, 2 skipped, 2 xpassed, 0 failed. Ruff clean, smoke check passed.
