# Fix G48 plan: one refused file never ends a scorecard run

Spec: `specs/fix-g-48.md` (v1.0, approved 28 Dec 2026). Branch `phase-g-fix-48`, cut from `origin/main` at 5eb587a (the merge of G47, PR #244).
Commit subjects "G48 step N". The PR goes into `main`; the chief merges. No new library, no change in `ops/` or `.claude/`.

## Checks at branch start

**Green before the start (Z1).** The last merged PR is #244 (`phase-g-fix-47`). `ops/ci_failures.py phase-g-fix-47` at 4a6758d: pull_request run 52308398356 success, push run 52308382506 success, no failure lines. No laptop baseline is needed.

**Section 3 of the spec against the code.** Every listed item exists: the run buttons, Stop, the progress line, the results, the history, the PDF and the hand marks are in `da_admin_scorecard_tab.py` and `da_admin_scorecard_callbacks.py`. The end words come from `_work` and `_all_work` in `da_scorecard_job.py`. No screen file changes.

**Search for replaced files in `src/`.** `os.replace`, `.replace(` with a path, `.rename(` and `shutil.move` give 14 files: the 8 of Gian's list (`da_build_code_index.py` with two places, `da_admin_tag_store.py`, `da_admin_audit.py` with two places, `da_group_cards.py`, `da_index_rollback.py`, `da_rule_draft.py`, `da_scorecard_store.py`, `da_tag_versions.py`), the 5 of F5, and `da_sandbox_runner.py` (P2a). There is no new place.

## Question #245: answered, option A (28 Dec, 23:00 SGT)

Gian chose option A. It is section 10 of the spec (P6 to P8) and step 3 below. The question as it was asked:

The spec says the status file already survives an error, so it stays as it is. A trial with a made-up run shows the first two gaps below, both from a refused **read**:

1. `set_fields` (`da_admin_job.py:98`) reads the status, and a refused read counts as "no status". Then it writes the file back without the start time. When the run is older than 30 minutes and someone looks at the page, `running_since` clears the lock as dead, and the run ends as "interrupted" (trial: 16 of 60 tries).
2. `running_since` (`da_admin_rebuild.py:80`) answers "no job" when the lock is refused at one read. The page then shows a run that is still going as interrupted and stops refreshing. The run itself goes on, and its next save puts the word right.

3. (Found by the plan review.) At the end of `_work`, Windows can also refuse to delete the lock file itself (`da_scorecard_job.py:184`). The results are saved by then, but a new run is refused for up to 30 minutes, or until a restart. The spec names only the Stop file.

The spec says that the status file and the lock rules do not change, so this is Gian's choice. Option A (recommended): one extra step here, which tries those three again with the same waits. That step gets its own callers, tests and touch list, and a plan review, before any code. Option B: known gaps in the PR. Steps 1 to 3 do not depend on the answer.

## Design

`src/agents/da_safe_replace.py` (new):
- `WAITS = (0.05, 0.1, 0.2, 0.35, 0.5, 0.8)`, 2 seconds together. `_sleep = time.sleep` is the name that tests replace.
- `try_again(action)`: runs `action`, and on `PermissionError` waits and runs it again. After the last wait the error comes out as it is. Any other error comes out at once.
- `replace_file(side, target)`: `os.replace` through `try_again`. P5 (a) uses `try_again` for the read of the lock, so there is one set of waits.

`da_sandbox_runner.py`: `from time import sleep as _sleep` at the top, the same `WAITS`, and the small loop inside `_write`. A test compares the two sets of waits, because the runner cannot import the helper.

`da_scorecard_job.py`:
- `_all_work` calls a new `_save(folder, run)`: `save_run`, and for an `OSError` one warning with the kind of error and the number of tries.
- `_work`: `ignore_cleanup_errors=True`; the last clean-up asks `_is_mine(..., if_refused=False)`, and an `OSError` of `clear_stop` gives a warning before the lock is removed. The next start removes the Stop file (`job.begin` does that already).
- `_is_mine(folder, started, if_refused=True)`: a `PermissionError` that stays gives a warning and answers `if_refused`. A missing file (also an `OSError`, but no `PermissionError`), a damaged one or the lock of another run gives "not mine" at once, as today.
- `_let_developers_go_first`: an `OSError` of `shift_clock` gives a warning.

The last check in `_work` holds `_guard` while it waits, so a page can wait up to 2 seconds, and only when the lock file is refused. The check and the removal must stay together. In the same way `save_run` holds the guard of the store while a refused replace is tried again, so the scorecard page can wait up to 2 seconds there too.

`da_index_rollback.py` keeps `import os` with a `noqa` and a reason: the existing test `test_da_index_rollback.py:105` replaces `os.replace` through that name, and the spec says no existing test changes.

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| The 13 functions of P2 | the next table | no, for every one of them: the same arguments, answers, files and logs. Only a refused replace now takes up to 2 seconds before the same error comes out |
| `os` in `da_index_rollback` | `tests/test_da_index_rollback.py:105` | no: the name stays |
| `_write` in the runner | `da_sandbox_runner.py:42,115,213,215,244`; copied by `da_sandbox.py:164`; `test_da_g15_pinned.py:21`, `test_da_g15_record_error.py:7`, `test_da_sandbox_python.py:174` (standard library only) | no |
| `in_own_database` | `da_scorecard_try.py:118`, `da_scorecard_build.py:74` | no: same answer |
| `_is_mine` | `da_scorecard_job.py:182,213` | yes, line 182, in step 2 |
| `_let_developers_go_first`, `_all_work`, `_work` | only inside `da_scorecard_job.py` | no |
| `shift_clock`, `clear_stop`, `save_run` | not changed themselves | no |
| `APP_VERSION` | `da_scorecard_job.py:19,156`, `test_da_g41_set.py`, `test_da_g41_job.py:87` | no: they read the constant |

The callers of the 13 functions of P2 (none needs a change; `agents/` unless another folder is named). Their tests are in the proof of step 1.

| Function | Called at |
|---|---|
| `_save` (`da_build_code_index.py`) | `da_build_code_index.py:204`; through `build_index`: `da_build_code_index.py:181,255`, `da_admin_rebuild.py:123`, `da_smoke_check.py:374` |
| `save_store` (`da_admin_tag_store.py`) | `da_admin_tag_requeue.py:32`, `da_admin_tag_cards.py:96,159`, `da_admin_tagger.py:280`, `da_admin_suggestions.py:65`, `da_code_clusters.py:242`, `da_find_related.py:278`, `da_tag_versions.py:129` |
| `add_admin_event` (`da_admin_audit.py`) | `da_access_denied.py:16`, `da_accounts.py:79`, `da_advice_decisions.py:52,94`, `da_index_rollback.py:57`, `da_find_related.py:283`, `da_request_search.py:140`, `da_rule_draft.py:146`, `da_rule_impact_job.py:269,298`, `da_rule_publish.py:75`, `da_rule_publish_now.py:70`, `da_safety_release.py:101,114`, `da_tag_versions.py:132`, `callbacks/screen_callbacks/da_admin_page_callbacks.py:1358`, `web/da_sign_in_pages.py:205` |
| `_write` (`da_group_cards.py`) | `da_group_cards.py:89,115,131` |
| `roll_back` (`da_index_rollback.py`) | `callbacks/screen_callbacks/da_admin_builds_callbacks.py:33` |
| `_write_file` (`da_rule_draft.py`) | `da_rule_draft.py:79,111,121,137`; through `write_draft`: `da_admin_forms.py:246`, `da_smoke_check.py:325`; through `close_draft`: `da_rule_draft.py:145`, `da_rule_publish.py:73`; through `set_report_state`: `da_rule_impact_job.py:257,278,297,318` |
| `_write` (`da_scorecard_store.py`) | `da_scorecard_store.py:51`; through `save_run`: `da_scorecard_store.py:104`, `da_scorecard_job.py:94,143,177,226` |
| `_write` (`da_tag_versions.py`) | `da_tag_versions.py:53,54`; through `save_version`: `da_tag_versions.py:131`, `da_admin_tag_requeue.py:29,33`, `da_admin_tag_cards.py:150,160` |
| `remember_find_reject` (`da_find_related.py`) | `da_admin_tag_cards.py:240` |
| `remember_reject` (`da_code_clusters.py`) | `da_admin_tag_cards.py:238` |
| `save_graph` (`da_code_graph.py`) | `da_build_code_index.py:241` |
| `save_build` (`da_index_builds.py`) | `da_admin_rebuild.py:174` |
| `save_links` (`da_agent_links_store.py`) | `da_build_code_index.py:205` |

## Tests

`tests/test_da_g48_refused_files.py`. A refused file is played by a stand-in for `os.replace` (also behind `Path.replace`, so the tests are red on today's code), `Path.read_text`, `Path.unlink` or `shutil.rmtree`. The waits are counted, not waited, except in the sandbox process, where two short ones are real.

| Test | How |
|---|---|
| G48-1 | Refused twice: the new content is in place, and two waits were asked |
| G48-2 | Always refused: `PermissionError` after waits of 1.9 to 2.1 seconds together. A `FileNotFoundError` comes out with no wait |
| G48-3 | A run of 60, refused twice at the save of the fifth try: complete, 60 tries |
| G48-4 | Every replace refused during the save of one try: complete, 60 tries in the file, exactly one warning, which names the kind of error and the number of tries |
| G48-5 | Only the save with the end word is refused: the page shows "interrupted" with 60 tries, and the lock is free |
| G48-6 | The scripted AI with one round of 20 and folders that cannot be deleted: complete, and the same results as a run without trouble. An error of the work itself is still saved as "App error" |
| G48-7 | The lock refused at one read, and at all reads of one check: the run goes on (the second with a warning). Another run's lock, or none: interrupted. Refused at the end: the lock stays |
| G48-8 | `shift_clock` refused after a pause: complete. A Stop file that cannot be deleted: the run ends as stopped, and the lock is free |
| G48-9 | A reading of the code (`ast`) of all of `src/`, and of a made-up file for each way to replace one |
| G48-10 | The real sandbox: the test under it refuses `results.json` twice, breaks `time.sleep`, and looks in `sys.modules` for parts of the app. The two sets of waits are equal |

**Red first.** The tests of a step are written and run before its code. In step 1 they run without the helper file (the test file cannot load), and again when only the helper exists and nobody uses it. All results go under Results. G48-1, 2, 3, 5, 9 and 10 are in the commit of step 1 (5 passes before and after, because it proves that something stays the same); G48-4, 6, 7 and 8 are in the commit of step 2, so GitHub stays green after step 1.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | this plan, `CLAUDE.md`, `src/agents/da_app_version.py`, `src/agents/da_safe_replace.py` (new), `src/da_build_code_index.py`, and in `src/agents/`: `da_admin_tag_store.py`, `da_admin_audit.py`, `da_group_cards.py`, `da_index_rollback.py`, `da_rule_draft.py`, `da_scorecard_store.py`, `da_tag_versions.py`, `da_find_related.py`, `da_code_clusters.py`, `da_code_graph.py`, `da_index_builds.py`, `da_agent_links_store.py`, `da_sandbox_runner.py`; `tests/test_da_g48_refused_files.py` (new) |
| 2 | this plan, `src/agents/da_scorecard_job.py`, `src/agents/da_scorecard_try.py`, `tests/test_da_g48_refused_files.py` |
| 3 | `specs/fix-g-48.md` (section 10), this plan, `src/agents/da_admin_job.py`, `src/agents/da_admin_rebuild.py`, `src/agents/da_scorecard_job.py`, `tests/test_da_g48_refused_files.py` |
| Close-out | this plan, findings of the review |

**Not in any commit:** `docs/*.png` that browser tests rewrite, `ops/work_queue.json`, the stray `specs/parked-items.md.add`, the trials in `logs/`.

## Steps

1. **Current phase, P1, P2, P2a.** The Current phase lines of `CLAUDE.md` (G48 in progress, G47 PR #244 and G46 PR #243 merged, no older lines) and `APP_VERSION` "G48" go here and not in step 3, as in G47: the house rules want Current phase first, and `test_da_g41_set.py` wants the two to agree. Proof: G48-1, 2, 3, 5, 9, 10, and the test files of the callers: the scorecard (`test_da_g41_*`, `test_da_g42_*`), the index (`test_da_build_code_index.py`, `test_da_index_*.py`, `test_da_code_*.py`, `test_da_delta_rebuild.py`, `test_da_g31_*`), tags and cards (`test_da_tag_versions.py`, `test_da_admin_tag*.py`, `test_da_g6_*`, `test_da_g11_find_*`), drafts and audit (`test_da_rule_draft.py`, `test_da_g29_admin_audit_lan_id.py`), and the sandbox (`test_da_sandbox*.py`, `test_da_g15_*`, `test_da_g39_*`).
2. **P3 to P5.** Proof: G48-4, 6, 7, 8, and `test_da_g41_*`, `test_da_g42_*`.
3. **P6 to P8 (option A of #245).** Details in "Step 3 in detail". Proof: G48-11, 12, 13, `test_da_g41_*`, `test_da_g42_*`, and the test files that use the two shared functions: `test_da_admin_job.py`, `test_da_admin_rebuild.py`, `test_da_admin_tagger_job.py`, `test_da_arch_report.py`, `test_da_g11_find_actions.py`, `test_da_g14_*`, `test_da_g5_*`, `test_da_g6_cards.py`, `test_da_index_builds.py`, `test_da_index_rollback.py`, `test_da_tag_versions.py`, `test_da_rule_impact_job.py`.

Close-out, no build step: the 5 test batches (run 1), ruff, smoke check, green GitHub run, `git diff --stat origin/main...HEAD`, code review (max 3 rounds, with the question of Z5), run 2 if source or tests changed, the PR with the honest limit of spec section 7 and what P6 means for the other Admin jobs.

After steps 1 to 3: the tests of the step, `ruff check .`, the smoke check, commit, push.

## Step 3 in detail

**Code.**
- `read_status` (`da_admin_job.py`) and `running_since` (`da_admin_rebuild.py`): only the `read_text` goes through `try_again`. The `except` lines stay, so after 2 seconds the answer is the one of today (no status, no job). A missing file gives its answer at once, with no wait. That is the usual case on a page without a job.
- `set_fields`: `status = read_status(...)`, and nothing is written when it is empty, as `progress` does already.
- `_work`: the `unlink` of the lock goes through `try_again`.

Why in the two shared functions and not in a copy for the scorecard: the page asks `running_since`, which asks `last_heartbeat`, which asks `read_status`. A refusal at any of these reads can clear the lock of a live run. One place in the shared code covers them all.

**What the other Admin jobs notice (index, tags, impact report, architecture report).** Only when Windows refuses one of these two files: up to 2 seconds of waiting, and then mostly the right answer in place of "no job". Nothing else changes.

**Callers.** None needs a change: the same arguments and the same answers.

| Function | Called at (`agents/` unless another folder is named) |
|---|---|
| `read_status` | `da_admin_job.py:66,83,90,98,103,111,159`, `da_admin_rebuild.py:228`, `da_arch_report.py:162`, `da_rule_impact_job.py:294,316`, `da_scorecard_job.py:115`, `callbacks/screen_callbacks/da_admin_page_callbacks.py:748,1255,2077,2095,2188`, `layouts/da_admin_repo_tab.py:155`, `layouts/da_admin_job_bar.py:77`, `layouts/da_admin_catalog_tab.py:432` |
| `running_since` | `da_admin_rebuild.py:251,254`, `da_admin_recheck.py:86,114`, `da_arch_report.py:161`, `da_capability_suggest_job.py:112`, `da_index_rollback.py:27`, `da_rule_impact_job.py:315`, `da_scorecard_job.py:87,115,122`, `da_tag_versions.py:126`, `da_tagger_try.py:47`, `callbacks/screen_callbacks/da_admin_page_callbacks.py:1077,1203,1241,1253,2071,2077,2095,2207`, `layouts/da_admin_repo_tab.py:72`, `layouts/da_admin_job_bar.py:77`, `layouts/da_admin_catalog_tab.py:401,430` |
| `set_fields` | `da_scorecard_job.py:94,273`, both after `job.begin` wrote the status; `tests/test_da_g41_tab.py:133`, also after `begin` |

**Tests, red first.**

| Test | How |
|---|---|
| G48-11 | With the made-up clock, 2 minutes for each try, and the page looking at each try. The status is refused at the one read of `set_fields`, once and for longer than the waits, and at one read of the page. Complete, 60 tries |
| G48-12 | The lock refused at one read of the page: `running_status` is not empty and `all_runs` says "running" |
| G48-13 | The lock refused at one delete at the end: complete, the lock is free |

## Results

**Plan review round 1 (28 Dec):** 1 Must fix, 2 Should fix, 4 FYI. All taken over: the list of callers with file and line, the third gap in #245, option A only with a reviewed step of its own, the wait inside `save_run`. The stand-in for `shutil.rmtree` calls `onexc`, and the helper calls `os.replace` by its full name when it runs.

**Plan review round 2 (28 Dec):** APPROVE, 0 Must fix, 2 FYI. The 2 seconds are for each refused file, so a function that replaces several files can wait more than once.

**Step 1 (28 Dec, laptop).**
- Red first, without the helper file: `ImportError: cannot import name 'da_safe_replace' from 'agents'`, no test could run. With only the helper: **4 failed, 14 passed**. G48-3: `assert ('interrupted', 4) == ('complete', 60)`, with the same `PermissionError` out of `save_run` as at work. G48-9: the 13 app files replace by themselves. G48-10: the sandbox lost its results, and the runner had no waits. The 14 that passed are the tests of the helper (G48-1, G48-2), of the search itself, and G48-5, which proves that something stays the same.
- After the code: the new file and the test files of the callers, 878 passed. The sandbox files, `test_da_evidence.py` and `tests/ops/test_ops_status.py`, 428 passed and 70 skipped (attacks that only run on Linux, as before). No existing test changed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 2 (28 Dec, laptop).**
- Red first, the new tests before the code: **7 failed, 22 passed**. G48-4: the run ended early, with the `PermissionError` out of `save_run`. G48-6: the run ended as "error" although all tries were done (F3). G48-7: the lock refused at one read and at all reads of one check, and one read of another run's lock without a second look. G48-8: both. Passed from the start, because they prove that something stays the same: an error of the work itself, another run's lock, no lock, and a lock that cannot be read at the end.
- After the code: the new file, `test_da_g41_*` and `test_da_g42_*`, 497 passed. No existing test changed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Plan review of step 3, round 1 (28 Dec):** APPROVE, 0 Must fix, 1 Should fix, 4 FYI, all taken over:
- A lock that is still refused after the last wait gives one warning, and does not end the thread with an error. G48-13 has that case too.
- The 2 seconds are for each refused read. A page that looks at a job reads up to three times, so at the very worst about 6 seconds.
- One more test: without a job there is no wait at all, and a file that stays refused gives the answer of today.
- The refusal in G48-11 is aimed at the read inside `set_fields`, and for the page at try 20, after 40 made-up minutes.
- Known limit, goes into the PR: when a long job ends and a new one starts just while a page waits, the page could take the new lock for the old one. That is possible today too, and very unlikely.

**Step 3 (28 Dec, laptop).**
- Red first, the new tests before the code: **7 failed, 29 passed**. Failed: G48-11 (the run, once and for longer than the waits, and the page), G48-12, G48-13 (once, and for longer than the waits), and the waits of the two shared functions.
- After the code: the new file, 36 passed. The test files of the callers, 619 passed. No existing test changed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Full run 1 (28 and 29 Dec, laptop, commit ca0869c).** GitHub at ca0869c: push run 52324190668 success. The large batches were split so that each stays under the time limit. `tests/test_db*.py` are the only files that the last patterns of batch 5 match.

| Batch | Passed | Failed | Skipped |
|---|---|---|---|
| `tests/ops` | 774 | 0 | 0 |
| `test_da_a*` | 931 | 0 | 1 |
| `test_da_[b-f]*` | 1070 | 0 | 0 |
| `test_da_g[1-2]*` | 827 | 0 | 0 |
| `test_da_g3*` | 965 | 0 | 71 |
| `test_da_g[4-9]*`, `test_da_g[_a-z]*`, `test_da_[h-q]*` | 1724 | 0 | 0 |
| `test_da_[r-s]*` | 1109 | 0 | 0 |
| `test_da_[t-z]*` | 621 | 0 | 0 |
| `test_db*` | 120 | 0 | 0 |
| Total | 8141 | 0 | 72 |

That is the full run of G47 (8105 passed, 72 skipped) plus the 36 new tests of this fix.

**Code review round 1 (29 Dec, d3d0c15):** PASS, 0 Must fix, 0 Should fix, 3 FYI. Z5: no change in behaviour that the spec does not name. The review is closed. The three FYI are G48-a in `specs/parked-items.md` (not on the touch list; the house rules keep deferrals there).

There is no full run 2: nothing in `src/` or `tests/` changed after run 1.
