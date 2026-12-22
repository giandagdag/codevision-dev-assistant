# Fix G34: CodeVision and UOB logos in the header and on the sign-in pages

Version 1.0 APPROVED, 22 Dec 2026 SGT. From Gian's branding request of 22 Dec (detailed list, so no
Assumptions questions). Three choices made by Claude chat are marked **(chat)**; Gian can change
them before the build starts.

**Lane: full.** Gian asked for "quick fix", but `CLAUDE.md` limits that lane to screen-only work, no
logic, at most 3 files. This one goes past it twice:

1. **Logic:** the app must read files from disk and fall back to text when they are missing.
2. **More than 3 files:** one new module, the header, the sign-in pages, `.gitignore`, plus tests
   and docs.

It stays a small full fix: 3 steps.

**Queued after Fix G32.** Branch `phase-g-fix-34`, cut from the newest `origin/main`
**after G32 is merged** (G32 also touches the sign-in flow). Builder: commit this spec as
`specs/fix-g-34.md` first. Normal build: plan with `## Steps`, plan review, small steps with tests,
code review (max 3 rounds, results in the plan), full pytest, ruff, smoke check, screenshots. Commit
subjects "G34 step N". PR into `main`; the chief merges. **G13 Part 0 (Z1 to Z5) applies
word for word**: no working function may break.

## 0. Goal

The app looks like the existing CodeVision site: CodeVision logo on the left, UOB logo on the far
right, and the same logos on the sign-in pages.

**Public repo rule:** no real logo in git, in a test, in a PR screenshot or in an issue. Never draw
or imitate the real logos. Tests and screenshots use a made-up PNG (for example a plain grey block).

## 1. Code facts (read 22 Dec at 73b6991, before G32)

- `src/web/da_home_web_server.py::_header(user)`: a `dmc.Group` with the text "CODEVISION" (navy,
  bold), the text "Developer Assistant", and `_user_block(user)` on the right. Header height is 60.
  `app.layout` is a function, so the header is drawn again at each page load.
- `_user_block(user)`: name, LAN ID and role, initials circle, menu (Change password, Sign out).
  With `user=None` (tests only) it is the plain developer ID text.
- `src/web/da_sign_in_pages.py::_page(title, body)` draws all four pages: Sign in, Request an
  account, Request sent, Set a new password. They are plain Flask pages with a white card on a
  **navy** background. The "Interim sign-in..." line is in `login_page` only.
- `tests/test_da_g29_sign_in_pages.py` line 91 asserts that the interim line **is** there.
- `src/web/da_sign_in.py::guard` blocks every address without a session, except `OPEN_PATHS`. So a
  logo served from its own address would not load on the sign-in page.
- `configs/da_config.py::PROJECT_ROOT` is the repo's top folder. There is no `assets` folder today.

## 2. Pieces

### Part A. Read the logo files

| # | Piece |
|---|---|
| A1 | New `src/web/da_brand.py` with `BRAND_DIR = PROJECT_ROOT / "assets" / "brand"`, the names `codevision-logo.png` and `uob-logo.png`, and one function that returns a logo as an inline image (`data:image/png;base64,...`) or `None` |
| A2 | **Inline, not a web address (chat).** The picture travels inside the page. So `guard()` and `OPEN_PATHS` do not change, and nothing new is open to people who are not signed in |
| A3 | Returns `None`, never an error, when the folder or file is missing, cannot be read, is not a real PNG (check the first 8 bytes) or is over 1 MB. For a file that exists but cannot be used, write one app log line with the file name and the reason. A missing file is normal: no log line |
| A4 | Read at each page draw, so a copied file shows after F5, without a restart |
| A5 | `.gitignore`: add `/assets/brand/` with a one-line comment. The folder must not be under `src/web/assets/`, because Dash serves that folder by itself |

### Part B. Header, every page (`_header`)

| # | Piece |
|---|---|
| B1 | **Left:** CodeVision logo (32 px high, own proportions, alt text "CodeVision"), then "Developer Assistant" as today. No logo file: the text "CODEVISION", styled as today |
| B2 | **Right, in this order:** the profile block as today, a thin vertical divider, the UOB logo (28 px high, alt text "UOB") at the far right |
| B3 | No UOB file: no logo **and no divider**, so the header ends with the profile block as today |
| B4 | Header height stays 60 px. At 1366 px everything stays on one line with no overlap |

### Part C. Sign-in pages (`_page`, so all four)

| # | Piece |
|---|---|
| C1 | CodeVision logo centered at the top of the white card (40 px high, never wider than the card), "Developer Assistant" centered under it, then the page's own heading ("Sign in" and so on) as today. No logo file: the text "CODEVISION" in its place |
| C2 | "Modernizing Legacy Code" is not shown anywhere |
| C3 | UOB logo at the top right of the page, same size as the header. **It sits on a white bar across the top (60 px), like the header (chat)**, because the page background is navy and a dark blue logo would not be readable on it. No UOB file: no bar, the page looks as today |
| C4 | The card stays centered. On a short or narrow window the bar never covers the card: the page scrolls |
| C5 | Remove the line "Interim sign-in. Bank single sign-on (SSO) will replace it." |

### Part D. Docs

| # | Piece |
|---|---|
| D1 | README sign-in/setup part and `docs/build-work-test.md`: create `assets\brand` in the code folder, copy the two PNG files in with the exact names, press F5. Say that each new ZIP folder needs the copy again, the same as `.env` |

## 3. Steps (suggested)

1. A1 to A5 with tests.
2. Part B and Part C with tests. Change the old interim-line assertion to "not there".
3. Part D, screenshots with made-up logos, full checks, code review, PR.

## 4. Tests

| # | Test |
|---|---|
| T1 | Header with both files (made-up PNGs in a temp folder): both images are there, in the order profile block, divider, UOB logo; the text "CODEVISION" is not |
| T2 | Header with no files: "CODEVISION" text, no image, no divider. Also with only one of the two files, each way |
| T3 | All four sign-in pages with and without the files: status 200, right logo or text, "Developer Assistant" under it |
| T4 | The interim line is on none of the four pages |
| T5 | Bad files (empty, a text file renamed to .png, over 1 MB, a folder with that name): same result as missing, one log line, no error |
| T6 | Signed out, `GET /login` shows the logos with no second request, and `OPEN_PATHS` is what G32 left |
| T7 | No logo committed: `git ls-files assets/brand` is empty and `git check-ignore` accepts both file names. Skipped when there is no `.git` folder (Gian's ZIP at work) |
| T8 | Browser test at 1366 px and 1920 px: header on one line, nothing overlaps, the profile menu opens and shows Change password and Sign out |

Tests set the folder to a temp folder. They must give the same result on a machine that has the real
files in `assets/brand`.

## Screens and flows this touches

**Header (every page)**

| Item | Mark |
|---|---|
| "CODEVISION" text | changes: CodeVision logo; the text stays as the fallback (B1) |
| "Developer Assistant" text | stays |
| Profile block: name, LAN ID and role, initials circle | stays |
| Profile menu: Change password, Sign out | stays |
| Divider and UOB logo | new (B2, B3) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Sign-in pages (Sign in, Request an account, Request sent, Set a new password)**

| Item | Mark |
|---|---|
| CodeVision logo (or text) and "Developer Assistant" above the heading | new (C1) |
| White top bar with the UOB logo | new (C3) |
| "Interim sign-in. Bank single sign-on (SSO) will replace it." | goes (C5) |
| Page headings, every field, Show/Hide, button, link, message and hidden form token | stays |
| "New to the Developer Assistant?" and "Forgot your password?" lines | stays |
| Sign out button on Set a new password | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

Nothing saved changes: no database, session, cookie or setting. People who are signed in stay signed
in.

## Protected folders

No step changes `ops/` or `.claude/`. If the plan finds one needed, stop: Gian or Claude chat makes
that change.

## Out of scope

- The left menu, page colours, fonts and the browser tab icon.
- Bank SSO itself. Only the line about it goes.
- A setting for the logo folder.

## Acceptance criteria (Given / When / Then)

- G34-1 Given both logo files, when any page opens, then the header shows the CodeVision logo and
  "Developer Assistant" on the left, and the profile block, divider and UOB logo on the right.
- G34-2 Given no logo files, when any page opens, then the header shows "CODEVISION", no UOB logo, no
  divider and no error.
- G34-3 Given both logo files, when each of the four sign-in pages opens, then the CodeVision logo is
  centered above the form with "Developer Assistant" under it, and the UOB logo is at the top right.
- G34-4 Given no logo files, then the four sign-in pages show "CODEVISION" and no bar, and signing in,
  requesting an account and changing the password work as before.
- G34-5 The interim line is on no page.
- G34-6 Given logo files in `assets/brand`, when `git status` runs, then they are not listed, and no
  logo is in the PR or its screenshots.
- G34-7 Full pytest green, G12 safety net green, smoke check passes.

## Work-test lines for Gian (after merge)

1. Download the new `main` ZIP.
2. In the code folder, create `assets\brand`. Copy in `codevision-logo.png` and `uob-logo.png` (exact
   names, PNG, under 1 MB each).
3. Open the sign-in page, then sign in: check both logos, the divider and the profile menu.
4. Optional: rename one file and press F5. The text shows, with no error.
