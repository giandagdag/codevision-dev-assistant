import stat

from agents.da_rule_impact import (
    PENDING_NOTE,
    changed_items,
    exact_report,
    read_modules,
)
from db_table_functions.db_tbl_da_requests import create_request
from pydantic_classes.da_rulebook_models import BrandConstant, Rulebook

ADMIN = "admin-0001"


def make_source(tmp_path):
    """A made-up source folder: 3 modules with a typed-in hex code, one that reads PRIMARY."""
    src = tmp_path / "src"
    (src / "styles").mkdir(parents=True)
    (src / "styles" / "da_brand.py").write_text("PRIMARY = '#123456'\n", encoding="utf-8")
    (src / "styles" / "colours.py").write_text("PRIMARY = '#123456'\n", encoding="utf-8")
    for name in ("a", "b", "c"):
        (src / f"{name}.py").write_text(f"x = 1\ncolour = '#123456'\n# {name}\n", encoding="utf-8")
    uses = "from styles.colours import PRIMARY\ny = PRIMARY\n"
    (src / "uses.py").write_text(uses, encoding="utf-8")
    (src / "imp.py").write_text("import fancylib\nfrom fancylib.auth import X\n", encoding="utf-8")
    (src / "da_own.py").write_text("colour = '#123456'\n", encoding="utf-8")
    (src / "secret_keys.py").write_text("colour = '#123456'\n", encoding="utf-8")
    return src


def with_rule(rulebook: Rulebook, rule_id: str, **changes) -> Rulebook:
    rules = [r.model_copy(update=changes) if r.rule_id == rule_id else r for r in rulebook.rules]
    return rulebook.model_copy(update={"rules": rules})


def test_read_modules_follows_the_index_rules(tmp_path):
    src = make_source(tmp_path)

    modules = read_modules(src)

    assert "a.py" in modules and "styles/colours.py" in modules
    assert "da_own.py" not in modules and "secret_keys.py" not in modules


def test_h6_find_pattern_lists_modules_with_line_numbers_and_no_code(
    tmp_path, db_path, published_rulebook
):
    src = make_source(tmp_path)
    old = published_rulebook.rulebook
    new = with_rule(old, "CV-UI-001", find_pattern="#123456")

    report = exact_report(db_path, old, new, src)

    scan = report["rule_scans"][0]
    paths = {m["module"]: m for m in scan["modules"]}
    assert scan["how"] == "Exact"
    assert {"a.py", "b.py", "c.py", "styles/colours.py", "styles/da_brand.py"} >= set(paths)
    assert paths["a.py"]["lines"] == [2] and paths["a.py"]["hits"] == 1
    assert "colour =" not in str(report)  # line numbers only, never code text


def test_regex_pattern_and_case_insensitive_text(tmp_path, db_path, published_rulebook):
    src = make_source(tmp_path)
    old = published_rulebook.rulebook
    new = with_rule(old, "CV-UI-001", find_pattern="COLOUR =\nre:^# [bc]$")

    report = exact_report(db_path, old, new, src)

    found = {m["module"] for m in report["rule_scans"][0]["modules"]}
    assert {"a.py", "b.py", "c.py"} <= found


def test_a_rule_without_pattern_goes_to_the_ai_list(tmp_path, db_path, published_rulebook):
    old = published_rulebook.rulebook
    new = with_rule(old, "CV-UI-001", bad_example="Something else entirely.")

    report = exact_report(db_path, old, new, make_source(tmp_path))

    assert [r["rule_id"] for r in report["needs_ai"]] == ["CV-UI-001"]
    assert report["rule_scans"] == []


def test_a_wording_only_change_is_not_checked(tmp_path, db_path, published_rulebook):
    old = published_rulebook.rulebook
    new = with_rule(old, "CV-UI-001", why="A new reason.")

    report = exact_report(db_path, old, new, make_source(tmp_path))

    assert report["needs_ai"] == [] and report["rule_scans"] == []
    assert [o["item"] for o in report["other"]] == ["Rules CV-UI-001: Why"]


def test_h9_brand_constant_typed_in_and_read_from_styles(tmp_path, db_path, published_rulebook):
    old = published_rulebook.rulebook.model_copy(
        update={"brand_constants": [BrandConstant(name="PRIMARY", value="#123456", source="Brand")]}
    )
    new = old.model_copy(
        update={"brand_constants": [BrandConstant(name="PRIMARY", value="#654321", source="Brand")]}
    )

    report = exact_report(db_path, old, new, make_source(tmp_path))

    scan = report["constant_scans"][0]
    typed = {m["module"] for m in scan["typed_in"]}
    assert typed == {"a.py", "b.py", "c.py"}  # not the styles folder, not da_ or secret files
    assert scan["reads_from_styles"] == 1  # only uses.py
    assert report["other"] == []


def test_pending_brand_guide_gets_a_note_and_no_scan(tmp_path, db_path, published_rulebook):
    pending = BrandConstant(name="PRIMARY", value="Pending brand guide", source="B")
    old = published_rulebook.rulebook.model_copy(update={"brand_constants": [pending]})
    new = old.model_copy(
        update={"brand_constants": [BrandConstant(name="PRIMARY", value="#654321", source="B")]}
    )

    scan = exact_report(db_path, old, new, make_source(tmp_path))["constant_scans"][0]

    assert scan["typed_in"] == [] and scan["note"] == PENDING_NOTE


def test_h10_blocked_library_lists_importing_modules(tmp_path, db_path, published_rulebook):
    old = published_rulebook.rulebook
    policy = old.policy.model_copy(
        update={"build_blocked_imports": [*old.policy.build_blocked_imports, "fancylib"]}
    )
    new = old.model_copy(update={"policy": policy})

    scan = exact_report(db_path, old, new, make_source(tmp_path))["library_scans"][0]

    assert scan["name"] == "fancylib" and scan["how"] == "Exact"
    assert [(m["module"], m["lines"]) for m in scan["modules"]] == [("imp.py", [1, 2])]


def test_h11_deleted_rule_is_listed_with_open_requests_and_nothing_scanned(
    tmp_path, db_path, published_rulebook
):
    old = published_rulebook.rulebook
    request = create_request(db_path, "Pinned to v1", ADMIN)
    new = old.model_copy(update={"rules": [r for r in old.rules if r.rule_id != "CV-UI-001"]})

    report = exact_report(db_path, old, new, make_source(tmp_path))

    deleted = report["deleted"][0]
    assert deleted["rule_id"] == "CV-UI-001"
    assert deleted["open_requests"] == [{"request_id": request.request_id, "version": 1}]
    assert report["rule_scans"] == [] and report["needs_ai"] == []


def test_changed_items_of_an_unchanged_rulebook_are_empty(published_rulebook):
    items = changed_items(published_rulebook.rulebook, published_rulebook.rulebook)

    assert all(value == [] for value in items.values())


def test_h23_the_scan_never_writes_under_the_source_folder(tmp_path, db_path, published_rulebook):
    src = make_source(tmp_path)
    files = [p for p in src.rglob("*") if p.is_file()]
    try:
        # Files only: read-only folders break tmp cleanup on Linux.
        for file in files:
            file.chmod(stat.S_IREAD)

        def snapshot():
            return sorted(
                (p.relative_to(src).as_posix(), p.stat().st_mtime_ns) for p in src.rglob("*")
            )

        before = snapshot()
        old = published_rulebook.rulebook

        exact_report(db_path, old, with_rule(old, "CV-UI-001", find_pattern="#123456"), src)

        assert before == snapshot()
    finally:
        for file in files:
            file.chmod(stat.S_IWRITE | stat.S_IREAD)


def test_a_capital_re_prefix_is_a_regular_expression_in_the_scan():
    from agents.da_rule_impact import scan_text

    assert scan_text({"a.py": "x = 1"}, ["RE:^x"])
