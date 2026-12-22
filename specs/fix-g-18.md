# Fix G18: the capability map test is red (find the cause, then fix it)

Version 1.0 APPROVED, 13 Dec 2026 18:37 SGT (Gian: "Make sure that the finding on the architecture
map is queued as well"). Source: G17 issue #147 (Z1 baseline red before any G17 code).

Branch `phase-g-fix-18`, cut from the newest `origin/auto/phases-7-10` **after G17 is merged**.
Builder: commit this spec as `specs/fix-g-18.md` first. Normal build: plan with `## Steps`, plan
review, small steps with tests, code review (max 3 rounds, results in the plan), full pytest, ruff,
smoke check. Commit subjects "G18 step N". PR into `auto/phases-7-10`; the chief merges.
**G13 Part 0 (Z1 to Z5) applies word for word**, with this one test as the known red it fixes.

## What is red

`tests/test_da_admin_screens_browser.py::test_g1_8_capability_map_pictures` (Playwright, Admin
capability map). After a tap on the first bubble and a click on **Open** (`#da-map-open`), the
breadcrumb `#da-map-crumb` never shows " > " within 15 s (around line 159). It fails in its batch
and alone on the home laptop (Windows), so it is not a flake. Found 13 Dec on a branch cut from
`auto/phases-7-10` after G16 (PR #146).

## Suspect (not proven)

**Upgrade I** (PR #142, merged before G16) changed code next to the map: `I step 4: charter map
route (CSP, no-store), sandboxed iframe card...` (7ce2731, 10 Dec) and `I review 1: sandbox CSP...
UTF-16 map refusal...` (4f3ec65, 11 Dec). A stricter Content Security Policy or a changed callback
could stop the map's Open click or the breadcrumb update. Other possibilities: a Dash callback
change from G16, or a test that only fails on Windows.

## Steps the plan must have

| # | Piece |
|---|---|
| R1 | **Find the cause first, change nothing yet.** Run the test alone on the laptop with the browser console and network log captured. Check the same test on CI (Linux) for the last green and first red run. Use `git bisect` between the last commit where it passed and the merge of #146 if needed (read-only; no history rewrite). Write the cause in plain words in the plan, with the commit that introduced it |
| R2 | **Decide: product bug or test bug.** If the map's Open really no longer goes down a level for a person (try it by hand in the app: Admin > capability map > tap a bubble > Open), it is a **product bug**: fix the product, keep the test as it is. If the product works and only the test is wrong (timing, a changed id, Windows only), fix the test and say why in the plan. Do not loosen the test just to make it green |
| R3 | **No other change.** Touch only the files the cause needs. If the cause is in Upgrade I's charter map security settings, keep its protections (sandbox, CSP); adjust only what the map screen needs to work |
| R4 | **Proof.** The test passes alone and in its batch on the laptop, and on CI. Full pytest, ruff and smoke check green |

## Acceptance

| ID | Given / When / Then |
|---|---|
| G18-1 | The plan names the cause and the commit that brought it in |
| G18-2 | `test_g1_8_capability_map_pictures` passes alone and in its batch (laptop) and on CI, with no console errors (the test's own `errors == []`) |
| G18-3 | By hand: Admin capability map, tap a bubble, Open: the breadcrumb shows "... > ..." and the next level draws |
| G18-4 | Upgrade I's charter map tests still pass; its sandbox and CSP are not weakened unless the plan explains why each change is needed |
| G18-5 | Full pytest, ruff and the smoke check are green |

## Out of scope

Any other map feature, the charter map design, and anything in G17.
