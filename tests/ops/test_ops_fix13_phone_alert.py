"""Phase A fix 13 (9 Dec): questions reach Gian's phone, and the team asks early.

Fakes and tmp_path only: no real gh, no network (conftest sandboxes every ops path).
"""

import json
from pathlib import Path

import chief_tick as c

ROOT = Path(__file__).resolve().parents[2]
CHIEF = (ROOT / ".claude" / "agents" / "chief.md").read_text(encoding="utf-8")
BUILDER = (ROOT / ".claude" / "agents" / "builder.md").read_text(encoding="utf-8")
NOW = 1_765_000_000.0


class Gh:
    def __init__(self, issues=(), fail=False):
        self.issues, self.fail, self.calls = list(issues), fail, []

    def __call__(self, args):
        self.calls.append(args)
        if self.fail:
            raise RuntimeError("gh is down")
        return json.dumps([{"number": n, "title": t, "url": f"https://x/{n}"}
                           for n, t in self.issues])


class Poster:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def __call__(self, topic, title, message, click):
        if self.fail:
            raise OSError("no network")
        self.sent.append((topic, title, message, click))


def topic(text="secret-topic"):
    c.ntfy_topic_path().parent.mkdir(parents=True, exist_ok=True)
    c.ntfy_topic_path().write_text(text, encoding="utf-8")


def test_no_topic_file_means_no_gh_call_and_no_push():
    gh, poster = Gh([(134, "q")]), Poster()
    assert c.phone_alert(gh, NOW, poster) == 0
    assert gh.calls == [] and poster.sent == []


def test_one_push_per_new_issue_and_never_twice():
    topic()
    gh, poster = Gh([(134, "G13 finish"), (135, "other")]), Poster()
    assert c.phone_alert(gh, NOW, poster) == 2
    assert poster.sent[0] == ("secret-topic", "CodeVision team needs you: #134", "G13 finish",
                              "https://x/134")
    assert c.phone_alert(gh, NOW, poster) == 0
    assert len(poster.sent) == 2
    assert "needs-gian" in gh.calls[0]


def test_a_failed_push_is_tried_again_next_tick():
    topic()
    gh = Gh([(134, "q")])
    assert c.phone_alert(gh, NOW, Poster(fail=True)) == 0
    poster = Poster()
    assert c.phone_alert(gh, NOW, poster) == 1


def test_gh_failure_never_raises():
    topic()
    assert c.phone_alert(Gh(fail=True), NOW, Poster()) == 0


def test_empty_topic_file_sends_nothing():
    topic("  ")
    gh = Gh([(1, "q")])
    assert c.phone_alert(gh, NOW, Poster()) == 0 and gh.calls == []


def test_tick_alerts_even_while_a_worker_is_busy(monkeypatch):
    topic()
    poster = Poster()
    monkeypatch.setattr(c, "PHONE_POSTER", poster)
    monkeypatch.setattr(c, "_tick", lambda *a, **k: "busy")
    monkeypatch.setattr(c.stall, "clear_stall", lambda: None)
    assert c.tick(reader=None, gh=Gh([(7, "q")]), status_file=c.STATUS_FILE, now=NOW,
                  git=lambda *a, **k: "") == "busy"
    assert [s[1] for s in poster.sent] == ["CodeVision team needs you: #7"]


def test_tick_without_git_never_alerts(monkeypatch):
    topic()
    poster = Poster()
    monkeypatch.setattr(c, "PHONE_POSTER", poster)
    monkeypatch.setattr(c, "_tick", lambda *a, **k: "idle")
    c.tick(reader=None, gh=Gh([(7, "q")]), status_file=c.STATUS_FILE, now=NOW, git=None)
    assert poster.sent == []


def test_agent_files_carry_the_ask_early_rules():
    assert "Ask Gian early, keep working (Phase A fix 13" in BUILDER
    assert "WAITING #N" in BUILDER
    assert "ops/chief_tick.py issue --label needs-gian" in BUILDER
    assert "Questions are asked early, and the team keeps working (Phase A fix 13" in CHIEF
    assert "all remaining work waits on #N" in CHIEF
