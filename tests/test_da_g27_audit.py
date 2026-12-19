"""Fix G27 S1/S4 end to end: a Must fix capped to FYI ends Ready for your review, and the
`tester_severity_capped` audit names the final finding ID (plain findings are numbered first)."""

import pytest

from agents import da_build_flow as flow
from agents import da_build_loop as loop
from pydantic_classes.da_tester_models import Finding
from tests.da_approach_play import events_of
from tests.da_build_play import ready_with_workspace, run_row

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _fyi(check: int, cites: str) -> Finding:
    return Finding(finding_id="", check=check, severity="fyi", cites=cites, message="A note.")


def test_g27_1_a_capped_finding_ends_ready_and_the_audit_names_its_final_id(
    make_settings, monkeypatch
):
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    # two plain findings come first, so the AI finding (position 0) becomes F-3
    monkeypatch.setattr(
        loop._Run, "_plain_findings", lambda self, last: [_fyi(7, ""), _fyi(7, "")]
    )

    def fake_split(items, code, approach, record, rules, planned, window, capped=None):
        capped.append((0, "CV-PY-001", "must_fix", "fyi"))
        return [_fyi(5, "CV-PY-001")]

    monkeypatch.setattr(loop.tester, "split_findings", fake_split)
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    assert loop.run_build(settings, request_id) == "done"

    assert run_row(settings, request_id).label == "Ready for your review"
    event = events_of(settings, request_id, "tester_severity_capped")[0]
    assert event.details == {"finding": "F-3", "rule": "CV-PY-001", "from": "must_fix", "to": "fyi"}
