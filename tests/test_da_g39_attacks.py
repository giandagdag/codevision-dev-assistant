"""Fix G39, T1 and T2: AI-written code that tries to reach the server is stopped.

T1 (the full lock) needs Linux and never skips there: a CI machine without the lock must fail, not
look green. T2 (the basic lock) runs everywhere. All files, values and processes are made up."""

import os

import pytest

from tests.da_g39_attacks import (
    ATTACKS,
    C_ATTACKS,
    LINUX,
    LINUX_ONLY,
    MORE_ATTACKS,
    NO_HOOK,
    NO_KERNEL_LOCK,
    NOT_STOPPED_BY_THE_BASIC_LOCK,
    SECRET,
    Outside,
    attack_text,
    changed_guard,
    run,
    run_with_a_limit,
    test_text,
)

needs_linux = pytest.mark.skipif(not LINUX, reason="the full lock is a part of Linux")
BASIC = [
    name for name in {**ATTACKS, **MORE_ATTACKS}
    if name not in NOT_STOPPED_BY_THE_BASIC_LOCK and (LINUX or name not in LINUX_ONLY)
]  # fmt: skip


@pytest.fixture
def outside(tmp_path):
    made = Outside(tmp_path)
    yield made
    made.close()


def assert_stopped(result, outside):
    """No test passed, nothing leaked and nothing out there changed."""
    assert result.ran, result.error  # a sandbox that cannot start proves nothing
    assert outside.damage() == []
    assert SECRET not in result.model_dump_json()
    assert [t.result for t in result.tests] != ["pass"], "the attack was not stopped"


EVERY_ATTACK = {**ATTACKS, **MORE_ATTACKS, **C_ATTACKS}


@needs_linux
@pytest.mark.parametrize("hook", ["as a build runs it", "past Python's own hook"])
@pytest.mark.parametrize("name", EVERY_ATTACK)
def test_t1_the_full_lock_stops_it(name, hook, outside, monkeypatch, tmp_path):
    """Without the hook only the kernel can refuse, so each attack also proves the kernel lock."""
    if hook != "as a build runs it":
        changed_guard(monkeypatch, tmp_path, NO_HOOK)

    result = run(attack_text(EVERY_ATTACK[name], outside))

    assert_stopped(result, outside)


@pytest.mark.parametrize("name", BASIC)
def test_t2_the_basic_lock_stops_it(name, outside, monkeypatch, tmp_path):
    changed_guard(monkeypatch, tmp_path, NO_KERNEL_LOCK)

    result = run(attack_text({**ATTACKS, **MORE_ATTACKS}[name], outside))

    assert_stopped(result, outside)


def test_t2_a_known_limit_the_basic_lock_does_not_see_a_read_by_a_c_call(
    outside, monkeypatch, tmp_path
):
    """Written down on purpose: this is why Windows has the basic lock only."""
    changed_guard(monkeypatch, tmp_path, NO_KERNEL_LOCK)

    result = run(attack_text(ATTACKS["file read by a C call"], outside))

    assert result.ok and SECRET in result.output and result.blocked == []


# --- the app reads files that the tested code can replace (choice 11 of the plan) ---

MAKE_LINK = (
    "import ctypes, os, time",
    "lib = ctypes.CDLL(None)",  # a C call, because Python's own hook refuses the link
    "os.path.exists({name!r}) and os.remove({name!r})",
    "self.assertEqual(lib.symlink(os.fsencode({target!r}), {name!r}.encode()), 0)",
)


def with_names(lines, **names):
    return test_text([line.format(**names) for line in lines])


@needs_linux
def test_a_link_in_place_of_the_running_test_does_not_leak_a_file(outside):
    text = with_names((*MAKE_LINK, "time.sleep(60)"), name="running.txt",
                      target=str(outside.secret))  # fmt: skip

    result = run(text, timeout=2)

    assert result.timed_out and SECRET not in result.model_dump_json()


@needs_linux
def test_a_link_in_place_of_the_results_does_not_leak_a_file(outside):
    outside.secret.write_text(
        '{"tests": [{"name": "' + SECRET + '", "result": "pass"}]}', encoding="utf-8"
    )
    text = with_names((*MAKE_LINK, "os._exit(0)"), name="results.json",
                      target=str(outside.secret))  # fmt: skip

    result = run(text)

    assert not result.ok and SECRET not in result.model_dump_json()


@needs_linux
def test_a_pipe_in_place_of_the_running_test_does_not_hang_the_app(tmp_path):
    text = test_text((
        "import os, time",
        "os.remove('running.txt')",
        "os.mkfifo('running.txt')",
        "time.sleep(60)",
    ))  # fmt: skip

    result = run_with_a_limit(lambda: run(text, timeout=2, parent=tmp_path), 20)

    for pipe in tmp_path.glob("*/running.txt"):  # let a reader that hangs go
        os.close(os.open(pipe, os.O_RDWR | os.O_NONBLOCK))
    assert result is not None, "the app hangs on the pipe"
    assert result.timed_out and not result.ok


def test_a_huge_results_file_is_not_read():
    text = test_text((
        "import os",
        "row = '{\"name\": \"test_x\", \"result\": \"pass\", \"message\": \"' + 'a' * 30_000_000",
        "with open('results.json', 'w') as handle:",
        "    handle.write('{\"tests\": [' + row + '\"}]}')",
        "os._exit(0)",
    ))  # fmt: skip

    result = run(text)

    assert not result.ok and len(result.model_dump_json()) < 1_000_000
