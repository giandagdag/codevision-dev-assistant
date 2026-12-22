"""Fix G34, Part A: reading the logo files (T5, T7)."""

import logging
import subprocess
from base64 import b64decode
from pathlib import Path

import pytest

from tests.da_brand_files import grey_png, put_logo
from web import da_brand
from web.da_brand import CODEVISION_LOGO, MAX_BYTES, PNG_START, UOB_LOGO, logo_image

ROOT = Path(__file__).resolve().parent.parent
START = "data:image/png;base64,"


def test_a_good_file_comes_back_as_an_inline_image():
    put_logo(UOB_LOGO, grey_png(8, 4))

    image = logo_image(UOB_LOGO)

    assert image.startswith(START)
    assert b64decode(image.removeprefix(START)) == grey_png(8, 4)


def test_a_missing_folder_or_file_is_normal_and_a_file_copied_later_shows(caplog):
    assert logo_image(CODEVISION_LOGO) is None  # no folder
    put_logo(UOB_LOGO)
    assert logo_image(CODEVISION_LOGO) is None  # the folder is there, this file is not
    assert caplog.records == []

    put_logo(CODEVISION_LOGO)
    assert logo_image(CODEVISION_LOGO).startswith(START)  # A4: no restart


@pytest.mark.parametrize("data, reason", [
    (b"", "not a PNG"),
    (b"just some text", "not a PNG"),
    (PNG_START + b"x" * (MAX_BYTES - 7), "over 1 MB"),
], ids=["empty", "text", "too big"])  # without ids the 1 MB of data becomes the test's name
def test_t5_a_bad_file_counts_as_missing_with_one_log_line(caplog, data, reason):
    put_logo(CODEVISION_LOGO, data)

    with caplog.at_level(logging.INFO):
        assert logo_image(CODEVISION_LOGO) is None

    assert len(caplog.records) == 1
    assert CODEVISION_LOGO in caplog.text and reason in caplog.text


def test_t5_a_folder_with_that_name_counts_as_missing_with_one_log_line(caplog):
    (da_brand.BRAND_DIR / UOB_LOGO).mkdir(parents=True)

    assert logo_image(UOB_LOGO) is None

    assert len(caplog.records) == 1
    assert UOB_LOGO in caplog.text and "cannot be read" in caplog.text


def test_a_file_of_exactly_1_mb_is_used():
    put_logo(UOB_LOGO, PNG_START + b"x" * (MAX_BYTES - 8))

    assert logo_image(UOB_LOGO).startswith(START)


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="a ZIP copy has no .git folder")
def test_t7_no_logo_is_in_git_and_both_names_are_ignored():
    def git(*words):
        return subprocess.run(["git", *words], cwd=ROOT, capture_output=True, text=True)

    tracked = git("ls-files", "assets/brand")
    assert tracked.returncode == 0 and tracked.stdout == ""
    for name in (CODEVISION_LOGO, UOB_LOGO):
        assert git("check-ignore", f"assets/brand/{name}").returncode == 0
