# Fix G47 plan: the CodeVision icon on the browser tab

Spec: `specs/fix-g-47.md` (v1.0, approved 28 Dec 2026). Branch `phase-g-fix-47`, cut from `origin/main` at dbf3b23 (the merge of G46, PR #243).
Commit subjects "G47 step N". The PR goes into `main`; the chief merges. No new library, no change in `ops/` or `.claude/`.

## Checks at branch start

**Green before the start (Z1).** The last merged PR is #243 (`phase-g-fix-46`). `ops/ci_failures.py phase-g-fix-46` at 5925bb1: pull_request run 52280625809 success, push run 52265782120 success, no failure lines. No laptop baseline is needed.

**Section 3 of the spec against the code.** Every listed item exists:

| Item | Where it is now |
|---|---|
| Tab icon, Dash pages | Dash fills `{%favicon%}` in the page head with its own `/_favicon.ico?v=...` (`dash.py`, `index()`), and passes it to `interpolate_index(favicon=...)` |
| Tab icon, sign-in pages | none: `_page()` in `da_sign_in_pages.py:55` names no icon. All four sign-in pages are made by `_page()` |
| Tab title | `title=` in `create_app` (`da_home_web_server.py:108`) and `<title>` in `_page()`. Not touched |
| `/favicon.ico` | open in `da_sign_in.py:29`, no route, so Dash's catch-all address answers with the HTML page |
| Sign-in rules, `OPEN_PATHS`, `/assets` | `da_sign_in.py`. Not touched |

Not listed, so it stays: the charter map file (`da_charter_map_route.py`), which is shown inside a frame and has no tab of its own.

## Design

`src/web/da_brand.py`:
- `TAB_ICON = "favicon.ico"`, `ICO_START = b"\x00\x00\x01\x00"`.
- The reading code of `logo_image()` moves to `_read(name, kind, start, wrong_start)`, which returns the bytes or `None`. `logo_image()` calls it with "logo" and the PNG start, and makes the inline text as today. `tab_icon()` calls it with "icon" and the ICO start.
- The log line becomes "The %s file %s is not used: %s.", so a logo gives the same text as today ("The logo file uob-logo.png is not used: ..."), and the icon gives "The icon file favicon.ico is not used: ...". That holds the words "favicon.ico is not used" of spec section 8.

`src/web/da_tab_icon.py` (new):
- `icon_line()`: the `<link rel='icon' ...>` line with `/favicon.ico?v=` and the first 8 characters of the SHA-256 of the file, or an empty text without a usable file.
- `add_tab_icon(app)`: the route `GET /favicon.ico` (P2 to P5), and in step 2 the wrapper around `app.interpolate_index` (P6) that replaces only the `favicon` part, and only when `icon_line()` is not empty.
- `Cache-Control: no-cache` also goes on the 204 answer. Without it a browser may keep "no icon" after the file is copied in.

`create_app` calls `add_tab_icon(app)` with and without the sign-in: the tab icon has nothing to do with who is signed in.

With a file that cannot be used, each page load and each icon request gives one log line, the same as a bad logo gives one line per page load.

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| `logo_image` (same arguments, same answer, same log text) | `da_sign_in_pages.py:57`, `da_home_web_server.py:235`; `test_da_g34_brand.py`, `test_da_g34_logos.py` | no |
| `_not_used` | only in `da_brand.py` | yes, step 1 |
| `BRAND_DIR`, `MAX_BYTES`, `PNG_START` | `tests/conftest.py:75`, `tests/da_brand_files.py`, `test_da_g34_brand.py` | no: names and values stay |
| `_page` | the four page functions in `da_sign_in_pages.py:89,104,120,128` | no: same arguments |
| `app.interpolate_index` | only called by Dash in `index()`; nothing in `src/` or `tests/` uses it | no |
| `app.index_string` | `da_part_boundary.py:25`, `da_search_check.py:20`, `da_session_watch.py:11` change only `{%scripts%}` | no |
| `create_app` | `da_home_web_server.py:304`, and the tests that start the app | no: same arguments. The new route has a fixed address, which goes before Dash's catch-all |
| `/favicon.ico` in tests | `test_da_g32_sign_in_guard.py:18,32`, `test_da_g34_logos.py:126`, `test_da_g29_sign_in_pages.py:60` | no: the first and third use their own small app without this route, the second compares `OPEN_PATHS` |
| `APP_VERSION` | `da_scorecard_job.py:19,156`, `test_da_g41_set.py:215`, `test_da_g41_job.py:87` | no: they read the constant |

## Tests

`tests/test_da_g47_tab_icon.py`, on the app from `create_app()`, with the sign-in on. Made-up bytes only: the four ICO start bytes plus some text.

| Test | How |
|---|---|
| G47-1 | Signed out and signed in: status 200, `image/x-icon`, the same bytes, `Cache-Control: no-cache` |
| G47-2 | The four sign-in pages, fetched the way a person gets there, and `/`, `/admin`, `/inbox`, `/dev-assistant/capability-map` as an Admin: every `<link>` with `rel` icon is collected, and there is exactly one, with the hash of the file |
| G47-3 | No file: 204 with an empty body; Dash pages have one icon link, to `/_favicon.ico`; sign-in pages have none; no log record from `web.da_brand` |
| G47-4 | The five bad files: the same as G47-3, plus the log line with the reason |
| G47-5 | One running app: no file, then a file, then another file. The next page load of `/login` and of `/` names the right hash each time |
| G47-6 | Signed out: `/assets/x.css` and `/_favicon.ico` go to `/login`; `/favicon.ico/x` does not give the bytes (signed out and signed in); `OPEN_PATHS` has its four values |
| G47-7 | Signed in: no `Set-Cookie`, with and without the file |
| G47-8 | The form token of `/request-account` and `/login` still works after an icon request, with and without the file |
| G47-9 | `git check-ignore` |

**Red first.** The tests of a step are run before its code, and the failing result is pasted under Results. Tests of step 2 are written in step 2, so GitHub stays green after step 1. G47-6, G47-8 and G47-9 prove that something stays the same, so they pass from the start.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | this plan, `CLAUDE.md`, `src/agents/da_app_version.py`, `src/web/da_brand.py`, `src/web/da_tab_icon.py` (new), `src/web/da_home_web_server.py`, `tests/test_da_g47_tab_icon.py` (new) |
| 2 | this plan, `src/web/da_tab_icon.py`, `src/web/da_sign_in_pages.py`, `tests/test_da_g47_tab_icon.py` |
| 3 | this plan, `README.md`, `docs/build-work-test.md`, findings of the review |

**Not in any commit:** `docs/*.png` that browser tests rewrite, `ops/work_queue.json`, the stray `specs/parked-items.md.add`.

## Steps

1. **Current phase, P1 to P4 and the route header of P5.** The Current phase lines of `CLAUDE.md` (G47 in progress, G46 PR #243 and G45 PR #242 merged, no older lines) and `APP_VERSION` "G47" go here and not in step 3: the house rules want Current phase first, and `test_da_g41_set.py:215` wants the two to agree. Then the reading code, `tab_icon()` and the route. Proof: G47-1, the route part of G47-3 and G47-4, G47-6 to G47-9; `test_da_g34_brand.py`, `test_da_g34_logos.py`, `test_da_g32_sign_in_guard.py`, `test_da_g29_*`, `test_da_g40_access.py`, `test_da_home_web_server.py`, `test_da_g41_set.py`, `tests/ops/test_ops_status.py`.
2. **P5 to P7.** The icon line on Dash pages and on the sign-in pages. Proof: G47-2, G47-5, the page part of G47-3 and G47-4; the same callers, and the browser tests `test_da_g34_logos_browser.py` and `test_da_g40_access_browser.py`.
3. **P8, checks, code review, PR.** The README and `docs/build-work-test.md`. The 5 test batches (run 1), ruff, smoke check, green GitHub run, `git diff --stat origin/main...HEAD`, code review (max 3 rounds), run 2 if source or tests changed, the PR with the honest limit of spec section 7.

After steps 1 and 2: the tests of the step, `ruff check .`, the smoke check, commit, push.

## Results

**Plan review round 1 (28 Dec):** APPROVE, 0 Must fix, 0 Should fix, 4 FYI, all taken over:
- Step 3 checks the two docs point by point: exact name, a real ICO file, at most 1 MB, a renamed PNG does not work, a tab can keep the old icon.
- `docs/build-work-test.md` tells people to look for "The logo file ... is not used". It gets the log line of the icon too.
- The page part of G47-3 passes before the code, because it proves that something stays the same.
- The made-up icon is written with the existing helper `put_logo(name, data)` (`tests/da_brand_files.py:20`).

**Step 1 (28 Dec, laptop).**
- Red first, `pytest tests/test_da_g47_tab_icon.py` before the code (only the two new names in `da_brand.py` were there): **10 failed, 4 passed**. G47-1: `assert (200, 'text/h...dy>\n</html>') == (200, 'image/...made-up icon')`. G47-3 and G47-4: `200 != 204`. G47-7 failed with and without the file, which shows F3: the old answer did send the session cookie. The four that passed are G47-6, G47-8 (2) and G47-9, which prove that something stays the same.
- After the code, the new file and the 11 test files of the callers: 273 passed.
- `ruff check .`: one line was too long, in the opening text of `da_tab_icon.py`; shortened, then all checks passed. Smoke check: "Smoke check passed."

**Step 2 (28 Dec, laptop).**
- Red first, the new page tests before the code: **2 failed, 3 passed**. G47-2: `assert [[], [], [], ...=3.4.0'], ...] == [['/favicon.i...a1fef2'], ...]`. G47-5: `assert [] == ['/favicon.ico?v=d5a1fef2']`. The three that passed are the pages without a usable file, which stay as they were.
- After the red run, the test of those pages was widened: it now covers no file and all five bad files, and it also checks the log line.
- After the code, the new file and 10 test files of the callers, the two browser files included: 119 passed. No existing test changed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 3, the docs (28 Dec, laptop).** `README.md` and `docs/build-work-test.md` each name the folder, the exact name, a real ICO file, at most 1 MB, that a renamed PNG does not work, and that a tab can keep the old icon. The second one also has the log line of the icon.

**Full run 1 (28 Dec, laptop, commit 6211fe6 plus the docs of step 3).** GitHub runs 6211fe6: push run 52290645146 success. The large batches were split so that each stays under the time limit. `tests/test_db*.py` are the only files that the last patterns of batch 5 match.

| Batch | Passed | Failed | Skipped |
|---|---|---|---|
| `tests/ops` | 774 | 0 | 0 |
| `test_da_a*` | 931 | 0 | 1 |
| `test_da_[b-f]*` | 1070 | 0 | 0 |
| `test_da_g[1-2]*` | 827 | 0 | 0 |
| `test_da_g3*` | 965 | 0 | 71 |
| `test_da_g[4-9]*`, `test_da_g[_a-z]*`, `test_da_[h-q]*` | 1688 | 0 | 0 |
| `test_da_[r-s]*` | 1109 | 0 | 0 |
| `test_da_[t-z]*` | 621 | 0 | 0 |
| `test_db*` | 120 | 0 | 0 |
| Total | 8105 | 0 | 72 |

That is the last run of G45 (8083 passed, 72 skipped) plus the 22 new tests of this fix. `ruff check .`: all checks passed.

**Code review round 1 (28 Dec, a314984):** PASS, 0 Must fix, 0 Should fix, 2 FYI. The review is closed.
- FYI, no change: a space is missing after `=` in `tests/test_da_g47_tab_icon.py:27`. It is looks only and ruff accepts it. A change to a test file would ask for a second full run.
- FYI: the changed pictures in `docs/`, `ops/work_queue.json` and `specs/parked-items.md.add` in the working folder stay out of the commits. They do.

There is no full run 2: nothing in `src/` or `tests/` changed after run 1.

