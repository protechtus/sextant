"""SEX-071 at the fold (sweep 44, lesson LES-107): what a person's own terminal meets.

Public CI was the first to run `sextant ask` in a shell with no session name: every shell an agent harness
starts carries CLAUDE_CODE_SESSION_ID, and the command accepts that id as the sender. The suite now drops the
id at start (tests/conftest.py), and these tests drive the branch itself."""
from __future__ import annotations

import os
import re

import pytest
from typer.testing import CliRunner


def test_the_suite_does_not_inherit_an_agent_session_id():
    assert "CLAUDE_CODE_SESSION_ID" not in os.environ, (
        "LES-107: the suite runs what a stranger's shell runs; tests/conftest.py drops the id an agent harness "
        "sets, and a test that wants one sets it with monkeypatch")


def _run(args):
    from atlas_plus.telegram import cli
    try:
        runner = CliRunner(mix_stderr=False)
    except TypeError:  # click 8.2 and later always keep the two streams apart
        runner = CliRunner()
    res = runner.invoke(cli.app, args)
    return res.exit_code, res.stdout, getattr(res, "stderr", "") or ""


@pytest.mark.parametrize("args", [["ask", "Fold now or wait?"], ["send", "suite green"]])
def test_no_sender_name_exits_2_and_the_last_line_names_a_command(args, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("ATLAS_SESSION_NAME", raising=False)
    monkeypatch.delenv("SEXTANT_SESSION_NAME", raising=False)
    code, out, err = _run(args)
    assert code == 2 and "Traceback" not in out + err
    last = [ln for ln in err.splitlines() if ln.strip()][-1]
    assert "--sender" in last and "ATLAS_SESSION_NAME" in last
    assert re.search(r"`[^`]+ --help`", last), last          # a command a person can run next
    assert "<" not in last                                     # nothing a shell would read as a redirect


def test_no_sender_name_follows_the_spelling_the_user_typed(monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("ATLAS_SESSION_NAME", raising=False)
    monkeypatch.delenv("SEXTANT_SESSION_NAME", raising=False)
    monkeypatch.setenv("SEXTANT_TELEGRAM_CHAT_ID", "1")        # this user spells settings the new way
    code, out, err = _run(["ask", "Fold now or wait?"])
    assert code == 2
    assert "SEXTANT_SESSION_NAME" in err and "ATLAS_SESSION_NAME" not in err


def test_the_harness_id_is_still_accepted_as_the_sender(monkeypatch):
    """The fix changes a message, not the rule: a shell that carries the id needs no --sender."""
    from atlas_plus.coord import store
    monkeypatch.delenv("ATLAS_SESSION_NAME", raising=False)
    monkeypatch.delenv("SEXTANT_SESSION_NAME", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "11111111-2222-3333-4444-555555555555")
    assert store.session_from_env() == "11111111-2222-3333-4444-555555555555"
