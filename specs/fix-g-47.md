# Fix G47: the CodeVision icon on the browser tab

Version 1.0 **APPROVED to build: Gian's ask of 28 Dec 2026 SGT.** This is Part B of his G46 ask, which he wanted "as
its own small fix" if it needed more than a screen change. Detailed ask, so no Assumptions questions. Points marked
**(chat)** are technical choices Claude chat added after trying it in a cloud copy, and told Gian the same day.

**Lane: full, small (3 steps).** It adds an address, a file check and logic for each page, and it touches more than 3
files. `CLAUDE.md` keeps the short lane for screen-only work.
**Branch `phase-g-fix-47`, cut from the newest `origin/main` after G46 is merged** (both change
`da_sign_in_pages.py` and `da_home_web_server.py`). Builder: commit this spec as `specs/fix-g-47.md` first. Plan with
`## Steps`, plan review, small steps, code review (max 3 rounds, results in the plan), ruff, smoke check. Commit
subjects "G47 step N". PR into `main`; the chief merges.
Z2, Z3 and Z5 of G13 Part 0 apply. Tests run as in `builder.md`, "Full test run in batches" (twice per fix).

**Protected folders:** no step changes `ops/` or `.claude/`. **No new library.**
**Public repo rule:** the real icon is never in git, a test, a PR picture or an issue. Tests use made-up bytes.

## 0. Goal

The browser tab shows `assets/brand/favicon.ico` on every page, also on the four sign-in pages. No file: the icon of
today.

## 1. Facts (read and tried 28 Dec at 2db88d5)

| # | Fact |
|---|---|
| F1 | Dash pages name `/_favicon.ico?v=3.4.0`, Dash's own icon. The sign-in pages name no icon |
| F2 | `/favicon.ico` is in `OPEN_PATHS` but has no route of its own. Signed out and signed in, it returns the app's HTML page (status 200, about 200 KB) |
| F3 | **(chat)** Signed in, that answer also sends the session cookie again. With an icon named on every page this happens more often, and a late icon answer could put an old cookie back after a sign-out or password change (the problem G40 T5 fixed for Dash calls) |
| F4 | **(chat)** `app.index_string` is fixed at start-up, so an icon named there would need a restart. `app.interpolate_index` runs at each page load |
| F5 | `logo_image()` in `src/web/da_brand.py` accepts PNG only |
| F6 | `/assets` and `/_favicon.ico` need a session. That stays |
| F7 | `/assets/brand/` is already in `.gitignore`, and `tests/conftest.py` already points `BRAND_DIR` at a temp folder |

## 2. Pieces

| # | Piece |
|---|---|
| P1 | `da_brand.py`: the name `favicon.ico` and `tab_icon()`, which returns the bytes or `None`. Same rules as the logos: at most 1 MB, read at each call, a missing file is normal (no log line), and a file that cannot be used gives `None` and a log line with the reason. Its own check: the first 4 bytes are `00 00 01 00`, the start of every ICO file. A PNG renamed to `.ico` is refused. Share the reading code with `logo_image()`; what `logo_image()` returns and logs does not change |
| P2 | A new small module, `src/web/da_tab_icon.py`, with the route `GET /favicon.ico`. It sends only this one file, type `image/x-icon`. It takes no file name from the address. `OPEN_PATHS` does not change |
| P3 | **(chat)** No usable file: the route answers **204** (empty, no error) instead of today's HTML page |
| P4 | **(chat)** The route sends no session cookie: `g.da_keep_cookie = True`, as G40 does (F3) |
| P5 | Every page names the icon in its head: `/favicon.ico?v=<short hash of the file>`. **(chat)** The hash makes a browser load a changed icon after F5; browsers keep tab icons for a long time. Route header: `Cache-Control: no-cache` |
| P6 | Dash pages: through `app.interpolate_index`, only when there is a usable file (F4). No file: Dash's own line stays as it is |
| P7 | Sign-in pages: one line in `_page()`. No file: no icon line, as today |
| P8 | README, "Logos (G34)", and `docs/build-work-test.md`, the part after G34: add `favicon.ico` to the files to copy (exact name, a real ICO file, at most 1 MB). Say that a renamed PNG does not work, and that a tab can keep the old icon until it is closed and opened again |

## 3. Screens and flows this touches

**Browser tab, every page (Dash pages and the four sign-in pages)**

| Item | Mark |
|---|---|
| Tab icon, Dash pages | changes: `favicon.ico`; Dash's icon stays without a file |
| Tab icon, sign-in pages | new; without a file nothing is named, as today |
| Tab title | stays |
| Everything inside the pages: texts, logos, fields, buttons, form token | stays |
| What `/favicon.ico` answers | changes: the icon or 204, not the app's HTML page |
| Sign-in rules, `OPEN_PATHS`, `/assets` closed to people not signed in | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not
listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## 4. Saved data from older versions: what still reads it

Not touched. No table, file format, setting or cookie content changes. People who are signed in stay signed in.

## 5. Tests (red first, `tests/test_da_g47_tab_icon.py`, on the app from `create_app()`)

- **G47-1** Given a made-up icon file, when `/favicon.ico` is fetched signed out and signed in, then both get 200,
  `image/x-icon` and exactly the bytes of the file.
- **G47-2** Given the file, then the four sign-in pages, Home, Admin, Inbox and the capability map each name
  `/favicon.ico?v=...` once, and no other icon.
- **G47-3** Given no file, then `/favicon.ico` gives 204, Dash pages name Dash's icon, the sign-in pages name none, and
  nothing is logged.
- **G47-4** Given an empty file, a text file, a PNG named `favicon.ico`, a file over 1 MB or a folder with that name,
  then the result is the same as G47-3, plus a log line with the reason.
- **G47-5** Given a running app, when the file is copied in or changed, then the next page load names the new icon,
  without a restart.
- **G47-6** Given someone not signed in, then `/assets/...` and `/_favicon.ico` still go to the sign-in page,
  `/favicon.ico/x` gives no file, and `OPEN_PATHS` is unchanged.
- **G47-7** Given a signed-in person, then the icon answer has no `Set-Cookie`.
- **G47-8** The G32 test (an icon request never clears the sign-in form) passes unchanged, and also passes on the app
  from `create_app()`, with and without the file. The G32 test app has no icon route, so on its own it does not prove
  this.
- **G47-9** `git check-ignore` accepts `assets/brand/favicon.ico` (skipped without a `.git` folder, as in G34 T7).

No existing test changes, except where one compares the app version or the "Current phase" lines.

## 6. Steps (suggested)

1. P1 to P4 with tests.
2. P5 to P7 with tests.
3. P8. `APP_VERSION` to "G47". "Current phase" in `CLAUDE.md`: G47 in progress, G46 and G45 merged, one short line each,
   and no older lines (G46 left this to this fix). Checks, code review, PR.

## 7. Acceptance

- G47-1 to G47-9 pass on the laptop and on GitHub. Full tests green, ruff clean, smoke check passes.
- The PR text says: tests prove what the browser is sent, not that the tab draws it. Gian checks that at work.

## 8. Check by Gian (after the merge)

1. Copy `favicon.ico` into `assets\brand`, next to the two logos.
2. Open the sign-in page in a new tab, then sign in. The CodeVision icon is on the tab both times.
3. Old icon still there? Close the tab and open a new one. Then look in the app's window for "favicon.ico is not
   used", which gives the reason.

## 9. Not in this fix

Icons for phones or bookmarks, other file types, and the logo sizes (G46).
