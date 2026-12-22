# Fix G33: read AI replies that think out loud before the JSON

Version 1.0 APPROVED, 21 Dec 2026 SGT. From Gian's work test on 21 Dec (finding 4, written up as a
detailed findings list, so no Assumptions questions). Lane: **full**. Gian chose to build this
**before G32** (weekly usage was 89%; this blocks every AI step at work with no workaround).

**Queued right after Phase A fix 16.** Branch `phase-g-fix-33`, cut from the newest
`origin/auto/phases-7-10`. Builder: commit this spec as `specs/fix-g-33.md` first. Normal build:
plan with `## Steps`, plan review, small steps with tests, code review (max 3 rounds, results in the
plan), full pytest, ruff, smoke check. Commit subjects "G33 step N". PR into `auto/phases-7-10`; the
chief merges. **G13 Part 0 (Z1 to Z5) applies word for word**: no working function may break. Add
characterisation tests first for every reader in section 1 on today's fixtures (plain JSON, fenced
JSON, `<think>` block, closing tag with no opening tag, cut-off reply).

## 0. What Gian saw (21 Dec, work laptop)

- Understand submit on CVDA-2026-0029: "I couldn't process that answer".
  `logs/da_rejected_replies.log` shows 2 tries, each "1 problem (json)".
- The on-prem alias `reasoning-vlm` now answers with **GLM-5.3-flash** (on 8 Dec it was
  Qwen3.6-35B-A3B). GLM writes **plain reasoning text with no tags** before the JSON. The replies
  are complete, not cut off.
- `strip_think_block` only removes `<think>` blocks, so the JSON parse fails. The parser has not
  changed since 26 Nov (G9). Discover, Approach, the Tester and Build will hit the same problem.

## 1. Code facts (read 21 Dec at a16d955)

| Reader | Where | Today |
|---|---|---|
| Understand | `agents/da_understand_agent.py::parse_reply`, `_load_json` | whole reply (whole-reply fence removed), then `strip_think_block`, then `json.loads` |
| Understand assumptions | `agents/da_understand_assume.py` line 48 | `_load(text) or _load(strip_think_block(text))` |
| Approach (also the Tester) | `agents/da_approach_agent.py::load_json` (the Tester imports it in `da_tester_agent.py::_parse_plan` and the case reader) | candidates `(text, strip_think_block(text))`, fence removed, `json.loads` |
| Discover | `agents/da_discover_agent.py::parse_reply` | `strip_think_block`, fence, `json.loads` |
| Shared forgiving reader (G5 R1) | `agents/da_reply_reader.py::read_json_object`, used by the advisor, rule check, safety check, gap answer, advice reword, capability suggest, rule impact AI and Admin tagger | removes `<think>` blocks, then returns the **first** balanced `{...}` that parses |
| Build Generator code replies | `agents/da_build_checks.py::clean_code_reply` | `strip_think_block`, then removes a **whole-reply** code fence only. Edit blocks (`parse_edit_blocks`) are found anywhere in the text |

- `strip_think_block` and the regexes `_THINK_BLOCK`, `_THINK_TAIL`, `_FENCED_REPLY` live in
  `da_understand_agent.py`. `_balanced_end` (braces inside strings skipped) lives in
  `da_reply_reader.py`.
- `DA_ONPREM_THINKING` already exists (`configs/da_config.py`, sent as
  `chat_template_kwargs.enable_thinking` in `da_llm_client.py`). Empty means the server default.

## 2. Pieces

| # | Piece |
|---|---|
| R1 | **One shared candidate list.** New `reply_candidates(text) -> list[str]` in `agents/da_reply_reader.py`, in this order, duplicates dropped: (1) the whole reply, a whole-reply fence removed (today's first try); (2) after `strip_think_block`, fence removed (today's second try); (3) **new:** the **last** complete top-level JSON object in the text (balanced braces, strings respected, reuse `_balanced_end`); (4) the other complete top-level objects, last to first. "Top-level" = not inside another object. A JSON value that is not an object (a list, a number) is never a candidate from steps 3 and 4 |
| R2 | **Strict readers use it.** Understand `parse_reply`, Understand assumptions, Approach `load_json` (so the Tester too) and Discover `parse_reply` try the candidates in order and take the **first one that parses and passes the shape check** (`model_validate`). The app checks (`find_*_problems`) run on that one only. If none passes: the problems reported are the shape problems of candidate 3 when it exists (the likely answer), else today's "The reply was not valid JSON. Reply with JSON only." So a reply that is really wrong still fails with a useful message, and the retry note sent to the model stays as today |
| R3 | **Forgiving reader.** `read_json_object` tries candidates 1 and 2 first, then the objects from **last to first** (today: first to last), and returns the first that parses as a dict. Reasoning text that holds a small example object before the real answer then gives the real answer. If a characterisation test shows a caller relies on the first object, stop and write it in the plan |
| R4 | **Build code replies.** In `clean_code_reply`, after today's steps: if text sits before (or after) a fenced code block, the reply is the **last** fenced block's content. A reply with no fence and no think tags is used as today. Edit-block replies are unchanged |
| R5 | **Say what happened.** When a strict reader uses candidate 3 or 4, write one app log line (`get_logger`, never the audit): step name, request ID, "read the JSON after N characters of other text". No reply text in the log (today's rule) |
| R6 | **No prompt change and no new setting.** `DA_ONPREM_THINKING` already exists. The work-test lines below tell Gian to try `off`. Prompts and fake scripts stay byte-identical |

## 3. Tests (fake AI)

| # | Test |
|---|---|
| T1 | A made-up GLM-style reply (four lines of plain reasoning, then the JSON) parses for Understand, Understand assumptions, Discover, Approach and the Tester plan. Made-up content only (public repo) |
| T2 | Reasoning text that contains a small valid object (for example `{"note": "x"}`) before the real reply: the real reply is used (R2 by shape, R3 by last-first) |
| T3 | Every characterisation fixture from the build note above still gives the same result as before G33 |
| T4 | A cut-off reply (no complete object) fails with today's message, for each strict reader |
| T5 | A reply with JSON first and a trailing sentence with no braces still parses (today's behaviour) |
| T6 | Build: reasoning text, then a fenced Python block: `clean_code_reply` returns only the code. A reply that is only code is unchanged. Edit blocks with text before them still parse |
| T7 | R5 writes one log line with the step name and request ID and no reply text |

## Screens and flows this touches

None. No screen, button or saved value changes. Error messages stay word for word.

## Saved data from older versions: what still reads it

Nothing saved changes. Old requests stuck on "I couldn't process that answer" are retried with the
normal Try again button after the merge. `logs/da_rejected_replies.log` keeps its format.

## Protected folders

No step changes `ops/` or `.claude/`. If the plan finds one needed, stop: Gian or Claude chat makes
that change.

## Acceptance criteria (Given / When / Then)

- G33-1 Given a GLM-style reply (reasoning, then valid JSON), when Understand reads it, then the
  answer is accepted on the first attempt.
- G33-2 The same for Discover, Approach and the Tester plan.
- G33-3 Given today's `<think>` and fenced replies, then the results equal the pre-G33 results.
- G33-4 Given a cut-off reply, then the error and retry note are today's.
- G33-5 Given reasoning that holds a small example object before the real JSON, then the real JSON
  is used.
- G33-6 Given a Build reply with reasoning and one fenced code block, then only the code is written.
- G33-7 Full pytest green, G12 safety net green, smoke check passes.

## Work-test lines for Gian (after merge)

1. Download the new `auto/phases-7-10` ZIP as usual.
2. Open CVDA-2026-0029 and press Try again on Understand. It should pass.
3. Run one request through Discover, Approach and Build.
4. Optional: set `DA_ONPREM_THINKING=off` in `.env` and restart. If GLM honours it, replies get
   shorter and faster. If the server refuses the switch, the app says so (G4), so remove the line.
