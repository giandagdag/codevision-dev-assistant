# Upgrade I plan: architecture map in the charter, layer rules, conformance report, layer flags

Spec: `specs/upgrade-i.md` v1.0 (approved 8 Dec 2026). Branch `upgrade-i`, cut from `auto/phases-7-10`.
Commit subjects "I step N". Runs of at most 3 steps; each step has tests, a commit and a push
(`git push origin upgrade-i:upgrade-i`, never a bare push). Plan review first, code review after the last
step (max 3 rounds, results written at the end of this file).

Rules of the spec that hold in every step:
- The real architecture never enters the repo (spec section 0): only the made-up Harbour Loans demo
  (section 6) and a small demo SVG drawn from those words. No bank names in tests, fixtures, screenshots.
- G13 Part 0 (Z1 to Z5): no working function may break. Step 1 adds characterisation tests first
  (charter layout, edit mode, one version per save, Upgrade H impact report, Publish, rule undo, G12
  whole-version undo, Layer A findings) and they must stay green in every later step.
- No new library (XML by `xml.etree`, PDF by the existing standard library writer). No AI in Parts 1 to 3.
- Old data keeps reading: new Charter fields default to empty, so older versions open with "Not set".
- Labels and buttons come from constants (AF-2 label scan). Colours and fonts from `styles/`.
- No rules set means builds behave exactly as before (B5, UI-9).
- Never touch `main`, `.env`, STATUS.md, `ops/work_queue.json`.

Base (plan review Must fix 1): the branch was first cut at an old commit, so on 10 Dec the newest
`origin/auto/phases-7-10` (G12 to G14 merged, `specs/fix-g-13.md` present) was merged into `upgrade-i`.
The spec says "after G15"; no G15 commit is on origin yet. Open question 1 below asks Gian.

## Open questions for Gian (nothing below is guessed)
1. G15 is not merged. Build now on the G14 base, or wait for G15? (Spec line 9 says after G15.)
2. R5 and Upgrade H: the Charter tab saves at once; only UI and Coding make drafts. Should architecture
   rules (a) save at once with the charter (R5 then only lists them in the version summary), or (b) get a
   draft and Publish path with an impact report? Until answered, steps 3 and 4 save the map only and
   `arch_rules` stays out of the form save; step 5 waits for the answer.
3. Map route: which `<version>` does a developer see, the active charter or the version the request is
   pinned to? Proposed: the active charter version, and the route is open to anyone who can open
   CodeVision (same as the charter page, which developers read).
4. Old charter version without a map: show the M5 text (proposed), since "Not set" is for the rules table.

## Steps
0. CLAUDE.md "Current phase" names Upgrade I in build (done in the first run)
1. Characterisation tests (Z2) for the areas this upgrade touches; they pass on today's code
2. Data: `ArchRules` and map fields on `Charter` (default empty), SVG checks (M1), label reader, R3 check,
   R4 text, rules problems check (R1, R2, R3, R4, UI-4, UI-5)
3. Saving: charter form reads the map upload and the rules tables, one version per save, change summary
   "Architecture map replaced", restore brings the map back (M1, M4, UI-2, UI-3)
4. Map route and charter screen: sandboxed iframe, CSP route, Open full screen, updated line, "No map
   yet" text, demo SVG file (M2, M3, M5, UI-1, UI-11)
5. Rules editor on the charter page (layers, components, allowed calls, gateway rules), the R3 warning
   shown on save, rule changes in the Upgrade H impact report (R1, R2, R3, R5). Waits for open question 2
6. Placement and the break scan (no AI): module to component, AST import scan, break list (A1)
7. Architecture report job: right-hand job panel, saved run with rules version, "N fewer breaks", PDF,
   buttons on the charter page and the catalog (A2, A3, A4, UI-6)
8. Approach: "Where this goes" per planned file, dropdown, saved choice, enhance starts from placement,
   B5 line (B1, UI-7)
9. Builder prompt carries only the chosen layer's text (B2)
10. Layer A architecture warnings, no repair round, Ready with warnings, Tester report heading, Handoff
    PR summary lines (B3, B4, UI-8, UI-9)
11. AF-2 denylist check (`logs/arch_denylist.txt`, git-ignored, skipped when missing) (UI-10)
12. Finish: `docs/build-work-test.md` section (spec 7), smoke check addition, screenshots at 1366 and 1920,
    CLAUDE.md Current phase, full pytest, ruff, smoke check, code review, PR with `--body-file`

## Step 1: characterisation tests (Z2)
New `tests/test_da_upgrade_i_characterisation.py`. They record today's behaviour, no code change:
- `charter_view` has Purpose, the two pairs and Glossary in that order, editable and read only.
- Saving the charter through `save_from_form` makes exactly one new version.
- Upgrade H: Check impact output shape and Publish makes one version. Rule undo as it exists after G12
  (G12 W4-4 removed per-change Undo: the test pins what is there now, read from the merged code).
- G12 whole-version restore returns the old rulebook in full.
- Approach tab "Where this goes" absent, builder prompt text, Tester report label and Handoff PR summary
  with no rules set (so UI-9 is proven against untouched code).
- Layer A findings of `da_build_loop` for a known bad file stay the same (kinds, lines).
Reuse the fixtures the existing tests for those areas use. Check: the new file passes on the untouched code.

## Step 2: data and pure checks
- `da_rulebook_models.py`: `Layer`, `Component`, `AllowedCall`, `GatewayRule`, `ArchRules` (all default
  empty) and on `Charter`: `arch_rules: ArchRules`, `arch_map: str = ""` (SVG text, kept byte for byte),
  `arch_map_by`, `arch_map_at`. Charter size meter does not count them.
- Files are `src/pydantic_classes/da_rulebook_models.py` and `src/agents/da_arch_map.py`.
- Byte for byte (review Should fix): the upload (base64 data URL from `dcc.Upload`) is decoded to bytes;
  a file that is not UTF-8 is refused with a plain message, so `arch_map` text re-encoded equals the
  upload. A test shows bytes in equal bytes out (BOM kept).
- New `agents/da_arch_map.py`: `check_svg(raw_bytes)` checks in this order: size (5 MB), then
  `<!DOCTYPE` on the raw bytes, then UTF-8, then XML parse, then root `svg` (so no entity expansion can
  happen; a test fixes the order). Ends-in-.svg is checked by the caller. Plain messages, `map_labels(svg)` (every `<text>`), `compare_labels(svg,
  rules)` for R3, `rules_text(rules)` for R4, `find_arch_problems(rules)` (unknown layer ids, duplicate
  names, allowed call to an unknown layer).
- New `agents/da_arch_demo.py` holds the Harbour Loans demo rules (section 6) for tests and the demo.
- Tests: each refusal message; the 6 MB refusal; a good SVG passes and is untouched; R3 lists one extra
  label; R4 under 600 tokens (words x 1.4) and names every allowed call; old charter JSON loads.

## Step 3: saving and restoring
- `da_admin_forms._charter_from_form` reads `arch_map` (upload content) only; `arch_rules` is not read
  here until open question 2 is answered. Unchanged keys keep today's values.
- `da_admin_diff.flatten_rulebook` shows `charter.arch_map` as one line "Architecture map replaced",
  with no line diff over up to 5 MB (review Should fix); a test covers it.
- A bad SVG is refused with its message and nothing is saved.
- Remove saves an empty map with the change line "Architecture map removed"; `arch_map_by` and
  `arch_map_at` are stamped on upload from the signed-in Admin and the clock (SGT helper), cleared on
  Remove; a test each (plan review round 2 Should fix).
- Dash upload size: a 5 MB file is about 6.7 MB as base64; check `dcc.Upload max_size` and the server
  body limit allow it, with a test that a 5 MB file reaches `check_svg`. Record database growth (each
  version and each draft copies the map) next to the load-time measurement. One test that no prompt
  contains `<svg`.
- Measure rulebook load time with a 5 MB map and note it in the plan (review FYI).
- Restore already copies the whole rulebook (G12), so the map comes back; a test proves it.
- Tests: UI-2 (three refusals save nothing), UI-3 (one version; restore removes the map).

## Step 4: route and screen
- Review Must fix 2: `da_home_web_server.py` is home only and never copied to work, so the route lives
  in a new `src/web/da_charter_map_route.py` with `register_charter_map_route(server)`; the home server
  only calls it. Route `/da/charter/map/<version>.svg` with `Content-Type image/svg+xml`,
  `Cache-Control: no-store`, CSP `default-src 'none'; script-src 'unsafe-inline'; style-src
  'unsafe-inline'; img-src data:`; 404 when no map. Admin and developers may read it.
- `charter_view`: map card below Purpose, full width, `html.Iframe(sandbox="allow-scripts")`, 80vh, Open
  full screen link, updated date and Admin, M5 text, upload / Replace / Remove in edit mode.
- Demo SVG `src/data/da_arch_demo/harbour_loans.svg` (4 boxes, 3 arrows, one moving dot, one click card).
- Tests: header values, 404, iframe attributes with no `allow-same-origin`; Playwright UI-1 and UI-11
  through `tests/da_browser.py`, each with its own skip text "NOT proven: ..." when no browser exists.

## Steps 5 to 12
Detailed (tests and check per step) when each run starts and sent to `plan-reviewer` before building.
Step 12 `docs/build-work-test.md` says CodeVision's app must call `register_charter_map_route(app.server)`
at work, and the smoke check gets a line for the route. Key choices now:
- Placement and break scan are plain functions in `agents/da_arch_scan.py`; the report job reuses the
  index job machinery of Phase 11 fix 3 and the PDF writer of Upgrade H.
- Layer A warning is a new finding kind "architecture" that never counts as a repair round.
- Where this goes is stored on the request next to the plan; old requests show the "before Upgrade I" text.

## Review results
(plan review and code review results are written here)
