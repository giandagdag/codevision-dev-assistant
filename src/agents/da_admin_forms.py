"""Turn an Admin form into a new rulebook version (spec sections 3 and 8, decision D-C).

Plain code, no AI. Each tab has one function that builds the edited rulebook from the form values,
and one shared save function that maps every Phase 1 refusal to a plain result the screen can show.
Nothing is written until save_from_form runs, so Cancel is simply "do not call it".

Form values come from the screen as text, so numbers may arrive as "9". Pydantic turns them into
numbers, and a value that does not fit is reported as "field: message" (11-19).
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from agents.da_admin_tag_requeue import requeue_for_removed
from agents.da_approach_checks import library_name
from agents.da_arch_map import check_svg, find_arch_problems, map_rule_warnings
from agents.da_rule_draft import DraftExistsError, write_draft
from db_table_functions.db_tbl_da_rulebook import (
    RulebookError,
    StaleSaveError,
    check_before_save,
    get_version,
    next_rule_id,
    save_new_version,
)
from pydantic_classes.da_rulebook_models import (
    MAX_JUDGEMENT_RULES,
    AdviceRule,
    ArchRules,
    Charter,
    GoldenExample,
    Policy,
    Rule,
    Rulebook,
    find_rulebook_problems,
)

TAB_CHARTER = "charter"
TAB_BUILD = "build"
TAB_UI = "ui"
TAB_CODING = "coding"
TAB_CAPABILITY = "capability"
TAB_REPO = "repo"
# The rule table each rule tab edits (the kind is fixed by the tab).
KIND_OF_TAB = {TAB_UI: "ui_convention", TAB_CODING: "judgement"}
_RULE_TEXT_FIELDS = ("title", "why", "good_example", "bad_example", "source")
REGEX_PREFIX = "re:"  # a find pattern line starting with this is a regular expression

RESULT_SAVED = "saved"
RESULT_PROBLEMS = "problems"
RESULT_STALE = "stale"
RESULT_UNCHANGED = "unchanged"
RESULT_REFUSED_NOTE = "refused_note"
RESULT_DRAFTED = "drafted"  # Upgrade H: Check impact kept the change as a draft
RESULT_ASK_REPLACE = "ask_replace"  # an open draft exists; message is the question
DRAFT_TABS = (TAB_UI, TAB_CODING)  # D-D: only these two tabs make drafts

# Shown on the Build and test tab as plain fields, in this order.
CORE_BUILD_FIELDS: tuple[str, ...] = (
    "build_max_rounds",
    "build_test_timeout_seconds",
    "max_files",
    "max_material_decisions",
    "advice_suggest_times",  # Fix G10 R2
    "advice_suggest_requests",
)
# Collapsed under "Advanced limits": every other number on the policy (spec section 8).
ADVANCED_LIMIT_FIELDS: tuple[str, ...] = (
    "build_max_prompt_chars",
    "build_max_parallel",
    "tester_max_prompt_chars",
    "tester_max_attempts",
    "tester_quote_window",
    "refine_max_per_request",
    "refine_lane_max_attempts",
    "refine_repro_max_attempts",
    "refine_conflict_context_lines",
    "enhance_name_top_k",
    "enhance_meaning_top_k",
    "enhance_find_max_rounds",
    "enhance_max_keep_items",
    "safety_net_max_tests",
    "safety_net_max_attempts",
    "safety_net_max_corrections",
    "impact_max_callers",
    "max_design_choices",
    "admin_unassigned_stale_days",
    "handoff_summary_max_chars",  # Phase 10
)
# Phase 10: the sixth switch sits with the five triggers on the screen, but it is a plain Policy
# yes/no field, not a trigger (it is taken out of the trigger rows when the form is saved).
LOCK_CHAT_SWITCH = "escalation_lock_chat"
_MODEL_FIELDS = ("generator_model", "tester_model", "tagger_model")
# Fix G30: the Agent standard card. The on/off switch rides in the trigger switches like the lock
# switch above and is taken out of them on save. Lists are one item per line; the rest is text.
AGENT_SWITCH = "agent_standard_on"
AGENT_LIST_FORM_FIELDS = (
    "agent_workflow_files",
    "agent_step_files",
    "agent_result_keys",
    "agent_reserved_keys",
    "agent_required_fields",
)
AGENT_TEXT_FORM_FIELDS = (
    "agent_list_section",
    "agent_state_class",
    "agent_build_method",
    "agent_run_method",
    "agent_synthesizer",
    "agent_list_file",
    "agent_module_field",
    "agent_class_field",
    "agent_prereq_field",
    "agent_enabled_field",
    "agent_llm_call",
)
# Repository and index (Phase 11c): the four editable Policy fields (spec 11).
REPO_LIST_FIELDS = ("allowed_folders", "workspace_markers")
REPO_NUMBER_FIELD = "workspace_max_file_kb"
REPO_PATTERN_FIELD = "new_file_name_pattern"
_CHARTER_TEXT_LISTS = ("in_scope", "out_of_scope", "architecture_principles", "constraints")


@dataclass(frozen=True)
class SaveResult:
    """What happened on Save. kind is one of the RESULT_ words."""

    kind: str
    message: str = ""
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    version_number: int | None = None
    newest_version: int | None = None


def field_bounds(field_name: str) -> str:
    """A short hint such as "1 to 5", read from the model so the screen repeats no numbers."""
    info = Policy.model_fields[field_name]
    low = high = None
    for item in info.metadata:
        low = getattr(item, "ge", low)
        high = getattr(item, "le", high)
    if low is not None and high is not None:
        return f"{low} to {high}"
    if low is not None:
        return f"{low} or more"
    return ""


class FormError(ValueError):
    """A form value that cannot become a rulebook part. Carries every problem in plain words."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def rulebook_from_form(base: Rulebook, tab: str, form: dict) -> Rulebook:
    """The rulebook with this tab's form values applied.

    Raises ValidationError or FormError on bad values."""
    if tab == TAB_CHARTER:
        return base.model_copy(update={"charter": _charter_from_form(base.charter, form)})
    if tab == TAB_BUILD:
        return base.model_copy(update={"policy": _policy_from_build_form(base.policy, form)})
    if tab == TAB_UI:
        rules = _rules_from_form(base.rules, "ui_convention", form)
        brand = _brand_from_form(base.brand_constants, form)
        return base.model_copy(update={"rules": rules, "brand_constants": brand})
    if tab == TAB_CODING:
        return _coding_from_form(base, form)
    if tab == TAB_CAPABILITY:
        return base.model_copy(update={"policy": _policy_from_catalog_form(base.policy, form)})
    if tab == TAB_REPO:
        return base.model_copy(update={"policy": _policy_from_repo_form(base.policy, form)})
    raise ValueError(f"Unknown tab '{tab}'.")


def save_from_form(
    db_path: Path, tab: str, form: dict, base_version: int, user_id: str, note: str
) -> SaveResult:
    """Validate the form and save it as the next version. Never raises for an Admin mistake."""
    base, edited, refused = _edited_rulebook(db_path, tab, form, base_version)
    if refused:
        return refused
    try:
        saved = save_new_version(db_path, edited, base_version, user_id, note)
    except StaleSaveError as error:
        return SaveResult(RESULT_STALE, message=str(error), newest_version=_newest(error))
    except RulebookError as error:
        return _result_from_refusal(str(error))
    warnings = _warnings(edited)
    if tab == TAB_CHARTER:  # R3: a warning only, the save already happened
        warnings += map_rule_warnings(edited.charter.arch_map, edited.charter.arch_rules)
    if tab == TAB_CAPABILITY:
        warnings += pattern_warnings(edited.policy)
        # C4: programs approved into a removed capability return to the queue
        kept = {c.name.lower() for c in edited.policy.capabilities}
        removed = {c.name for c in base.rulebook.policy.capabilities if c.name.lower() not in kept}
        requeue_for_removed(removed, user_id)
    return SaveResult(RESULT_SAVED, version_number=saved.version_number, warnings=warnings)


def _edited_rulebook(db_path: Path, tab: str, form: dict, base_version: int):
    """(base version, edited rulebook, None), or (None, None, the refusing SaveResult)."""
    base = get_version(db_path, base_version)
    if base is None:
        problem = [f"Version v{base_version} does not exist."]
        return None, None, SaveResult(RESULT_PROBLEMS, problems=problem)
    try:
        edited = rulebook_from_form(base.rulebook, tab, form)
    except ValidationError as error:
        return None, None, SaveResult(RESULT_PROBLEMS, problems=_plain_errors(error))
    except FormError as error:
        return None, None, SaveResult(RESULT_PROBLEMS, problems=error.problems)
    tab_problems = _tab_problems(tab, edited)
    if tab_problems:
        # The whole list at once: this tab's checks plus the Phase 1 checks (spec 11-14).
        problems = [*tab_problems, *find_rulebook_problems(edited)]
        return None, None, SaveResult(RESULT_PROBLEMS, problems=problems)
    return base, edited, None


def check_impact_from_form(
    db_path: Path,
    tab: str,
    form: dict,
    base_version: int,
    user_id: str,
    note: str,
    replace: bool = False,
) -> SaveResult:
    """Upgrade H D1: the same checks as Save, then the edited rulebook is kept as the draft.

    Only the UI and Coding tabs make drafts (D-D). Nothing is added to the version table."""
    if tab not in DRAFT_TABS:
        return SaveResult(RESULT_PROBLEMS, problems=["This tab saves at once; it has no draft."])
    _, edited, refused = _edited_rulebook(db_path, tab, form, base_version)
    if refused:
        return refused
    try:
        edited = check_before_save(db_path, edited, base_version, user_id, note)
        draft = write_draft(db_path, edited, base_version, tab, note, user_id, replace=replace)
    except StaleSaveError as error:
        return SaveResult(RESULT_STALE, message=str(error), newest_version=_newest(error))
    except RulebookError as error:
        return _result_from_refusal(str(error))
    except DraftExistsError as error:
        return SaveResult(RESULT_ASK_REPLACE, message=str(error))
    return SaveResult(RESULT_DRAFTED, message=draft["draft_id"], warnings=_warnings(edited))


# --- Charter ---


def _charter_from_form(current: Charter, form: dict) -> Charter:
    data = current.model_dump()
    if "purpose" in form:
        data["purpose"] = str(form["purpose"]).strip()
    for name in _CHARTER_TEXT_LISTS:
        if name in form:
            data[name] = _clean_list(form[name])
    if "glossary" in form:
        data["glossary"] = _glossary_rows(form["glossary"])
    data.update(_arch_map_changes(current, form))
    if any(table in form for table in ARCH_TABLES):
        data["arch_rules"] = _arch_rules_from_form(current.arch_rules, form)
    return Charter.model_validate(data)


# Upgrade I R1, R2: form table name -> (ArchRules field, its columns). Option A (Gian, 10 Dec):
# the rules save at once with the charter, no draft.
ARCH_TABLES = {
    "arch_layers": ("layers", ("layer_id", "name", "owns")),
    "arch_components": (
        "components", ("name", "layer_id", "role", "path_patterns", "capabilities"),
    ),
    "arch_calls": ("allowed_calls", ("from_layer", "to_layer")),
    "arch_gateway": ("gateway_rules", ("external", "component")),
}
_ARCH_LIST_COLUMNS = ("path_patterns", "capabilities")


def _arch_rules_from_form(current: ArchRules, form: dict) -> ArchRules:
    """A table missing from the form keeps its saved rows; a row with nothing typed is dropped."""
    data = current.model_dump()
    for table, (name, columns) in ARCH_TABLES.items():
        if table not in form:
            continue
        rows = []
        for row in form[table]:
            cleaned = {
                col: _clean_list(row.get(col, [])) if col in _ARCH_LIST_COLUMNS
                else str(row.get(col, "")).strip()
                for col in columns
            }
            if any(cleaned.values()):
                rows.append(cleaned)
        data[name] = rows
    return ArchRules.model_validate(data)


def _arch_map_changes(current: Charter, form: dict) -> dict:
    """Upgrade I M1: "arch_map_upload" is the file as raw bytes, "arch_map_remove" clears the map.

    The text is stored exactly as uploaded. Who and when come from the screen's callback."""
    if form.get("arch_map_remove"):
        return {"arch_map": "", "arch_map_by": "", "arch_map_at": ""}
    upload = form.get("arch_map_upload")
    if upload is None:
        return {}
    message = check_svg(upload["data"], upload.get("filename", ""))
    if message:
        raise FormError([message])
    return {
        "arch_map": upload["data"].decode("utf-8"),
        "arch_map_by": str(form.get("arch_map_by", "")),
        "arch_map_at": str(form.get("arch_map_at", "")),
    }


def _glossary_rows(rows: list[dict]) -> list[dict]:
    # A completely empty row (Add row, nothing typed) is dropped; a half-filled one is an error.
    cleaned = [
        {"term": str(row.get("term", "")).strip(), "meaning": str(row.get("meaning", "")).strip()}
        for row in rows
    ]
    return [row for row in cleaned if row["term"] or row["meaning"]]


# --- Build and test ---


def _policy_from_build_form(current: Policy, form: dict) -> Policy:
    data = current.model_dump()
    for name in (*CORE_BUILD_FIELDS, *ADVANCED_LIMIT_FIELDS):
        if name in form:
            data[name] = _number(form[name])
    for name in _MODEL_FIELDS:
        if name in form:
            data[name] = str(form[name] or "").strip()
    if "triggers" in form:
        switches = dict(form["triggers"]) if isinstance(form["triggers"], dict) else {}
        if LOCK_CHAT_SWITCH in switches:
            data[LOCK_CHAT_SWITCH] = bool(switches.pop(LOCK_CHAT_SWITCH))
            form = {**form, "triggers": switches}
        if AGENT_SWITCH in switches:
            data[AGENT_SWITCH] = bool(switches.pop(AGENT_SWITCH))
            form = {**form, "triggers": switches}
        data["escalation_triggers"] = _trigger_rows(form["triggers"])
    for name in AGENT_LIST_FORM_FIELDS:
        if name in form:
            data[name] = _clean_list(form[name])
    for name in AGENT_TEXT_FORM_FIELDS:
        if name in form:
            data[name] = str(form[name] or "").strip()
    if "zones" in form:
        data["flag_review_zones"] = _zone_rows(form["zones"])
    if "protected_files" in form:
        data["protected_files"] = _clean_list(form["protected_files"])
    return Policy.model_validate(data)


def _policy_from_repo_form(current: Policy, form: dict) -> Policy:
    """Repository and index: only these four fields change; everything else is kept as it is."""
    data = current.model_dump()
    for name in REPO_LIST_FIELDS:
        if name in form:
            data[name] = _clean_list(form[name])
    if REPO_PATTERN_FIELD in form:
        data[REPO_PATTERN_FIELD] = str(form[REPO_PATTERN_FIELD] or "").strip()
    if REPO_NUMBER_FIELD in form:
        data[REPO_NUMBER_FIELD] = _number(form[REPO_NUMBER_FIELD])
    if "index_folder_scope" in form:
        data["index_folder_scope"] = str(form["index_folder_scope"] or "").strip()
    if "index_refresh_mode" in form:
        data["index_refresh_mode"] = form["index_refresh_mode"]
    if "index_nightly_time" in form:
        data["index_nightly_time"] = str(form["index_nightly_time"] or "").strip()
    if "index_exclusions" in form:
        rows = [
            {k: str(row.get(k, "")).strip() for k in ("pattern", "reason", "kind")}
            for row in form["index_exclusions"]
        ]
        # An untouched new row (nothing typed) is dropped, as for the glossary.
        data["index_exclusions"] = [r for r in rows if r["pattern"] or r["reason"]]
    return Policy.model_validate(data)


def _number(value):
    # Keep text as text: pydantic reports "abc" as a plain error, and turns "9" into 9.
    return value.strip() if isinstance(value, str) else value


def _trigger_rows(triggers) -> list[dict]:
    """Accept {"name": True} or a list of {"name":..., "on":...}. The form offers five switches."""
    if isinstance(triggers, dict):
        return [{"name": name, "on": bool(on)} for name, on in triggers.items()]
    return [{"name": row["name"], "on": bool(row["on"])} for row in triggers]


def _zone_rows(rows: list[dict]) -> list[dict]:
    zones = []
    for row in rows:
        zone = {
            "name": str(row.get("name", "")).strip(),
            "description": str(row.get("description", "")).strip(),
            "examples": _clean_list(row.get("examples", [])),
            "path_patterns": _clean_list(row.get("path_patterns", [])),
        }
        if zone["name"] or zone["description"] or zone["examples"] or zone["path_patterns"]:
            zones.append(zone)
    return zones


def _clean_list(value) -> list[str]:
    """A list of words from a list, or from text with one item per line. Blank items are dropped."""
    items = value.splitlines() if isinstance(value, str) else value
    return [text for text in (str(item).strip() for item in items) if text]


# --- UI standards and Coding standards (Phase 11b) ---


@dataclass(frozen=True)
class AddRowResult:
    """What the Add row button on a rule table got: a new rule ID, or a message and no row."""

    rule_id: str = ""
    message: str = ""


def add_rule_row(db_path: Path, kind: str, rows_now: int) -> AddRowResult:
    """Hand out the next rule ID for a new row (spec 11-12), unless the judgement cap is reached.

    The number is used up at once, even if Cancel follows (Phase 1 rule R7). rows_now is how many
    rules of this kind the draft form holds, so the cap counts unsaved rows too (11-13)."""
    if kind == "judgement" and rows_now >= MAX_JUDGEMENT_RULES:
        return AddRowResult(
            message=f"There are already {MAX_JUDGEMENT_RULES} judgement rules, the most the pilot "
            "allows. Remove one before adding another."
        )
    return AddRowResult(rule_id=next_rule_id(db_path, kind))


def rule_counter_text(kind: str, count: int) -> str:
    """"7 of 10" for judgement rules; a plain count for UI rules, which have no cap."""
    if kind == "judgement":
        return f"{count} of {MAX_JUDGEMENT_RULES}"
    return str(count)


def _brand_from_form(current: list, form: dict) -> list:
    """Brand constants keep their names (fix 3, D-F): only value and source come from the form.
    A removed or extra row changes nothing; a blank value is a problem."""
    rows = {str(r.get("name", "")).strip(): r for r in form.get("brand_constants", [])}
    result, problems = [], []
    for constant in current:
        row = rows.get(constant.name)
        if row is None:
            result.append(constant)
            continue
        value = str(row.get("value", "")).strip()
        if not value:
            problems.append(f"Brand constant {constant.name} needs a value.")
            continue
        source = str(row.get("source", "")).strip() or constant.source
        result.append(constant.model_copy(update={"value": value, "source": source}))
    if problems:
        raise FormError(problems)
    return result


def _rules_from_form(current: list[Rule], kind: str, form: dict) -> list[Rule]:
    """Replace the rules of this kind with the form rows. Rules of the other kind stay as they are.

    A row that holds only its ID (Add row, nothing typed) is dropped; its ID stays used up."""
    if "rules" not in form:
        return list(current)
    rows, problems = [], []
    saved_patterns = {rule.rule_id: rule.find_pattern for rule in current}
    for row in form["rules"]:
        rule_id = str(row.get("rule_id", "")).strip()
        typed = {name: str(row.get(name, "")).strip() for name in _RULE_TEXT_FIELDS}
        tags = _clean_list(row.get("tags", []))
        severity = str(row.get("severity", "")).strip()
        if not any(typed.values()) and not tags:
            continue  # nothing typed: an untouched new row (or a blank one) is dropped
        if not rule_id:
            problems.append("A rule row has no rule ID. Use Add row to get one.")
            continue
        # A row without the key (a screen that has no such field yet) keeps the saved pattern.
        pattern = _clean_pattern(row["find_pattern"]) if "find_pattern" in row else None
        if pattern is None:
            pattern = saved_patterns.get(rule_id, "")
        bad = _pattern_problems(rule_id, pattern)
        if bad:
            problems.extend(bad)
            continue
        try:
            rows.append(
                Rule.model_validate(
                    {
                        "rule_id": rule_id, "kind": kind, "tags": tags, "severity": severity,
                        "find_pattern": pattern, **typed,
                    }
                )
            )
        except ValidationError as error:
            problems.extend(f"{rule_id} {line}" for line in _plain_errors(error))
    if problems:
        raise FormError(problems)
    return _merge_rules(current, kind, rows)


def _clean_pattern(value) -> str:
    """One pattern per line, blank lines dropped."""
    return "\n".join(_clean_list(value))


def _pattern_problems(rule_id: str, pattern: str) -> list[str]:
    """A line starting with "re:" must be a regular expression that compiles (C2, H-7)."""
    problems = []
    for number, line in enumerate(pattern.splitlines(), 1):
        if line.lower().startswith(REGEX_PREFIX):
            try:
                re.compile(line[len(REGEX_PREFIX):])
            except re.error as error:
                problems.append(
                    f"{rule_id} find pattern line {number} is not a valid pattern: {error}."
                )
    return problems


def _merge_rules(current: list[Rule], kind: str, rows: list[Rule]) -> list[Rule]:
    # Keep each rule's place so an unchanged form gives an identical rulebook ("No changes").
    queue = iter(rows)
    merged = []
    for rule in current:
        if rule.kind != kind:
            merged.append(rule)
        elif (replacement := next(queue, None)) is not None:
            merged.append(replacement)
    merged.extend(queue)
    return merged


def _coding_from_form(base: Rulebook, form: dict) -> Rulebook:
    data = base.policy.model_dump()
    if "approved_libraries" in form:
        data["approved_libraries"] = _clean_list(form["approved_libraries"])
    if "blocked_imports" in form:
        data["build_blocked_imports"] = _clean_list(form["blocked_imports"])
    if "sonar_map" in form:
        data["sonar_severity_map"] = {
            str(key).strip(): str(value).strip() for key, value in form["sonar_map"].items()
        }
    update = {
        "rules": _rules_from_form(base.rules, "judgement", form),
        "policy": Policy.model_validate(data),
    }
    if "golden_examples" in form:
        update["golden_examples"] = [
            GoldenExample.model_validate(row)
            for row in _golden_rows(form["golden_examples"], base.golden_examples)
        ]
    if "design_advice" in form:
        update["design_advice"] = _advice_from_form(form["design_advice"], base.design_advice)
    return base.model_copy(update=update)


def _advice_from_form(rows: list[dict], before: list[AdviceRule]) -> list[AdviceRule]:
    """Design advice rows (G10 A2). A row with only its ID is dropped; a removed row retires
    the rule. The source stays what it was; a new row is `admin`."""
    sources = {rule.rule_id: rule.source for rule in before}
    result, problems = [], []
    for row in rows:
        rule_id = str(row.get("rule_id", "")).strip()
        typed = {k: str(row.get(k, "")).strip() for k in ("when", "suggest", "why", "trade_off")}
        if not any(typed.values()):
            continue
        try:
            result.append(
                AdviceRule.model_validate(
                    {"rule_id": rule_id, **typed, "source": sources.get(rule_id, "admin")}
                )
            )
        except ValidationError as error:
            name = rule_id or "A design advice row"
            problems.extend(f"{name} {line}" for line in _plain_errors(error))
    if problems:
        raise FormError(problems)
    return result


def _golden_rows(rows: list[dict], before: list[GoldenExample] | None = None) -> list[dict]:
    # The drawn table has only four columns, so a row without program_type or module_path takes
    # them from the saved example with the same title (the key the diff uses too).
    saved = {g.title.strip().lower(): g for g in before or []}
    rows = [_with_saved_fields(row, saved) for row in rows]
    cleaned = [
        {
            "title": str(row.get("title", "")).strip(),
            "tags": _clean_list(row.get("tags", [])),
            "code": str(row.get("code", "")).strip(),
            "why": str(row.get("why", "")).strip(),
            # Fix 11-1: keep the new fields a row carries, so a save does not wipe them.
            **{k: str(row[k]).strip() for k in ("program_type", "module_path") if k in row},
        }
        for row in rows
    ]
    return [row for row in cleaned if row["title"] or row["code"] or row["tags"] or row["why"]]


def _with_saved_fields(row: dict, saved: dict[str, GoldenExample]) -> dict:
    old = saved.get(str(row.get("title", "")).strip().lower())
    if old is None:
        return row
    return {"program_type": old.program_type, "module_path": old.module_path, **row}


def library_overlap_problems(policy: Policy) -> list[str]:
    """A library on both the approved list and the blocked list (spec 11-14). "Blocked wins" in
    Build, so the Admin must decide which list it belongs on. Compared the way Approach compares
    names: lower case, "-" and "_" alike."""
    blocked = {library_name(name) for name in policy.build_blocked_imports}
    return [
        f"Library '{name}' is on both the approved list and the blocked list. "
        "Take it off one of them."
        for name in policy.approved_libraries
        if library_name(name) in blocked
    ]


def _tab_problems(tab: str, rulebook: Rulebook) -> list[str]:
    """Checks that belong to one tab only, so they can never lock a save on another tab."""
    if tab == TAB_CHARTER:
        return find_arch_problems(rulebook.charter.arch_rules)
    if tab != TAB_CODING:
        return []
    titles: set[str] = set()
    problems = library_overlap_problems(rulebook.policy)
    for example in rulebook.golden_examples:
        key = example.title.strip().lower()
        if key in titles:
            problems.append(f"Golden example '{example.title}' is listed more than once.")
        titles.add(key)
    return problems


# --- Capability catalog (Phase 11b) ---

_PATTERN_MARKS = "*?["


def capability_rows(policy: Policy) -> list[dict]:
    """The catalog as form rows (patterns as one-per-line text), in catalog order."""
    return [
        {
            "name": c.name,
            "description": c.description,
            "named_senior": c.named_senior,
            "backup_senior": c.backup_senior,
            "kind": c.kind,
            "path_patterns": "\n".join(c.path_patterns),
        }
        for c in policy.capabilities
    ]


def move_row(rows: list, index: int, step: int) -> list:
    """A copy of the rows with row `index` moved up (step -1) or down (step +1). First match wins
    in the catalog, so order matters. At either end nothing moves."""
    target = index + step
    if not (0 <= index < len(rows) and 0 <= target < len(rows)):
        return list(rows)
    moved = list(rows)
    moved[index], moved[target] = moved[target], moved[index]
    return moved


def capabilities_without_backup(policy: Policy) -> list[str]:
    """Names of capabilities with no backup senior. Phase 11c shows this on the Overview."""
    return [c.name for c in policy.capabilities if not c.backup_senior.strip()]


def _policy_from_catalog_form(current: Policy, form: dict) -> Policy:
    data = current.model_dump()
    if "capabilities" in form:
        data["capabilities"] = _capability_form_rows(form["capabilities"])
    return Policy.model_validate(data)


def _capability_form_rows(rows: list[dict]) -> list[dict]:
    cleaned = [
        {
            "name": str(row.get("name", "")).strip(),
            "description": str(row.get("description", "")).strip(),
            "named_senior": str(row.get("named_senior", "")).strip(),
            "backup_senior": str(row.get("backup_senior", "")).strip(),
            "kind": str(row.get("kind") or "Business").strip(),
            "path_patterns": _clean_list(row.get("path_patterns", [])),
        }
        for row in rows
    ]
    # A completely empty row (Add row, nothing typed) is dropped; a half-filled one is an error.
    # (kind defaults to Business, so it does not count as typed.)
    return [row for row in cleaned if any(v for k, v in row.items() if k != "kind")]


def pattern_warnings(policy: Policy) -> list[str]:
    """A path pattern that cannot match any allowed folder (a warning, not a refusal).

    A pattern starting with * or ? may match any root and never warns. Otherwise the text before
    the first wildcard must start inside an allowed folder, or be the start of one's path."""
    folders = [f.strip("/").lower() for f in policy.allowed_folders]
    warnings = []
    for capability in policy.capabilities:
        for pattern in capability.path_patterns:
            if not _can_match_a_folder(pattern, folders):
                warnings.append(
                    f"Capability '{capability.name}': pattern '{pattern}' cannot match any "
                    "allowed folder."
                )
    return warnings


def _can_match_a_folder(pattern: str, folders: list[str]) -> bool:
    text = pattern.strip().lower()
    if not text or text[0] in "*?":
        return True
    cut = next((i for i, ch in enumerate(text) if ch in _PATTERN_MARKS), len(text))
    start = text[:cut]
    return any(
        start == folder or start.startswith(folder + "/") or folder.startswith(start)
        for folder in folders
    )


# --- Results ---


def _plain_errors(error: ValidationError) -> list[str]:
    lines = []
    for item in error.errors():
        where = ".".join(str(part) for part in item["loc"] if not isinstance(part, int))
        bound = ""
        if item["loc"] and item["loc"][0] in Policy.model_fields and field_bounds(item["loc"][0]):
            bound = f" (allowed: {field_bounds(item['loc'][0])})"
        lines.append(f"{where}: {item['msg']}{bound}")
    return lines


def _newest(error: StaleSaveError) -> int | None:
    # The Phase 1 message reads "... but v4 is now the active version ...".
    text = str(error)
    marker = "but v"
    if marker not in text:
        return None
    digits = text.split(marker, 1)[1].split(" ", 1)[0]
    return int(digits) if digits.isdigit() else None


def _result_from_refusal(message: str) -> SaveResult:
    if message.startswith("The change note is empty"):
        return SaveResult(RESULT_REFUSED_NOTE, message=message)
    if message.startswith("No changes to save"):
        return SaveResult(RESULT_UNCHANGED, message=message)
    lines = [line[2:] for line in message.splitlines() if line.startswith("- ")]
    return SaveResult(RESULT_PROBLEMS, message=message, problems=lines or [message])


def _warnings(rulebook: Rulebook) -> list[str]:
    # A protected pattern that is also a whole allowed folder would lock the folder (spec 8).
    folders = {folder.strip("/") for folder in rulebook.policy.allowed_folders}
    return [
        f"Protected pattern '{pattern}' is also a whole folder in the allowed folders."
        for pattern in rulebook.policy.protected_files
        if pattern.strip("/") in folders
    ]

