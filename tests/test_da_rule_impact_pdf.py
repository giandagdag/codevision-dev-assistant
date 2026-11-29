"""Upgrade H step 10 (P4, P5, H-14 PDF part): the six report pages from fake data."""

from agents.da_rule_impact_pdf import NOT_PLACED, build_pdf, pdf_file_name

SECRET_CODE = "password = fetch_secret_value()"  # stands for code text that must never be printed


def _row(module, item, risk, how="Exact", capability="Loans", hours=1.5):
    return {
        "module": module, "item": item, "how": how, "kind": "logic", "lines": [3, 9],
        "hits": 2, "users": 4, "users_2_levels": 6, "risk": risk,
        "reason": "Logic change, used by 4 modules" if risk else "", "hours": hours,
        "capability": capability,
    }  # fmt: skip


def _report(requests=None):
    return {
        "draft_id": "D-20261130-1", "base_version": 8, "user": "admin1", "when": "30 Nov 2026",
        "changes": [{"item": "Rule UI-3 title", "old": "Old words", "new": "New words"}],
        "rows": [
            _row("agents/da_loans.py", "UI-3", "HIGH"),
            _row("agents/da_cards.py", "UI-3", "LOW", capability=""),
            _row("agents/da_odd.py", "UI-3", "", how="Could not check", hours=0),
        ],
        "estimate": {"modules": 2, "lines": 4, "hours": 3.0, "ai_rounds": 2, "high": 1},
        "open_requests": requests if requests is not None else [
            {"request_id": "CVDA-7", "title": "Add a fee screen", "version": 8}
        ],
        "coverage_lines": ["AI checked the 3 most likely of 40 modules."],
        "not_checked": ["Rule tag change on SEC-1"],
    }  # fmt: skip


def test_six_pages_with_tiles_and_bars():
    data = build_pdf(_report())
    assert data.count(b"/Type /Page ") == 6
    assert b"Page 6 of 6" in data
    for words in (b"Modules affected", b"HIGH risk", b"Open requests", b"By capability",
                  b"Not placed", b"Notes", b"CVDA-7", b"LOW", b"MEDIUM", b"HIGH"):  # fmt: skip
        assert words in data
    assert NOT_PLACED.encode() in data


def test_colours_come_from_the_brand_constants():
    data = build_pdf(_report())
    assert b"0.082 0.498 0.231 rg" in data  # GREEN #157F3B for LOW
    assert b"0.706 0.137 0.094 rg" in data  # RED #B42318 for HIGH


def test_no_code_text_and_no_server_path():
    report = _report()
    report["changes"][0]["new"] = "New words"
    data = build_pdf(report)
    assert SECRET_CODE.encode() not in data
    assert b"C:\\" not in data and b"/home/" not in data


def test_no_requests_and_no_rows_still_make_six_pages():
    report = _report(requests=[])
    report["rows"] = []
    report["changes"] = []
    data = build_pdf(report)
    assert data.count(b"/Type /Page ") == 6
    assert b"No open request is affected." in data


def test_download_name():
    assert pdf_file_name(8, "D-1") == "rule-impact-v8-D-1.pdf"


def test_other_effects_reach_the_notes_page():
    report = _report()
    report["other_notes"] = ["Stops being checked: rule UI-9 (Old title). No open request uses it."]
    data = build_pdf(report)
    assert b"Other effects" in data
    assert b"Stops being checked" in data
