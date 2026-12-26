"""Fix G41 step 1: what the scorecard must not change. These tests were green on the source before
the first change of G41 (Z2)."""

import json
from datetime import datetime

import pytest
import requests

from agents import da_admin_job as job
from agents import da_rejected_reply_log
from agents.da_admin_index import index_dir
from agents.da_admin_modules import module_paths
from agents.da_code_index import PIECES_NAME
from agents.da_llm_client import LLMClientError, get_llm_client
from agents.da_rejected_reply_log import write_rejected_reply
from tests.test_da_llm_client_onprem import FakePost, onprem_settings, reply_with


def test_the_index_folder_and_its_list_of_files_follow_the_setting(monkeypatch, tmp_path):
    pieces = {"pieces": [{"path": "src/loans/rates.py"}]}
    (tmp_path / PIECES_NAME).write_text(json.dumps(pieces), encoding="utf-8")
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))
    assert index_dir() == tmp_path
    assert module_paths() == ["src/loans/rates.py"]


def test_a_rejected_reply_goes_to_the_log_of_the_app():
    write_rejected_reply("CVDA-2026-0001", 1, "onprem", "m", ["bad"], "raw text")
    assert "raw text" in da_rejected_reply_log.LOG_FILE.read_text(encoding="utf-8")


def test_the_title_and_line_of_an_index_job(tmp_path):
    job.begin(tmp_path, datetime.now(), "admin-0001", "full", "Manual", 7)
    job.progress(tmp_path, 3, 10)
    status = job.read_status(tmp_path)
    assert job.step_title(status) == "Reading code"
    line = "Build 7. Step 1 of 3: reading the code, 3 of 10 pieces (30%)"
    assert job.progress_line(status) == line


def test_a_good_reply_and_a_failed_call_of_the_work_client(make_settings, monkeypatch, sleeps):
    answer = {"choices": [{"message": {"content": "hello"}}], "model": "made-up-2"}
    monkeypatch.setattr(requests, "post", FakePost(reply_with(200, answer, text="{}")))
    reply = get_llm_client("generator", onprem_settings(make_settings)).complete("hi")
    assert (reply.text, reply.provider, reply.model) == ("hello", "onprem", "made-up-2")

    monkeypatch.setattr(requests, "post", FakePost(reply_with(401, {}, text="no")))
    with pytest.raises(LLMClientError, match="HTTP 401"):
        get_llm_client("generator", onprem_settings(make_settings)).complete("hi")
