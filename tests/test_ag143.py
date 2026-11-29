"""Sweep 43 AG143 item 3: claims board wording a first-timer can read (round 5, section 4).

Each test reads the real command's output (typer's runner, in-process): durations in minutes (the
unit --lease takes), the folder printed as the session gave it, "lease", "heartbeat" and "lane"
explained in help, the --session help naming the setting in the user's spelling first, and a
one-line hint when the session name is the long id Claude Code gives a shell. A board written
before the display column existed keeps working (release and renew by the same long name).
"""

from __future__ import annotations

import importlib
import json
import sqlite3

import pytest
from typer.testing import CliRunner

from atlas_plus.coord import cli, store

_LONG_ID = "-".join(["0123abcd", "0000", "1111", "2222", "333344445555"])


@pytest.fixture()
def board(tmp_path, monkeypatch):
    db = tmp_path / "board" / "claims.sqlite"
    work = tmp_path / "Work Folder"
    work.mkdir()
    for var in ("ATLAS_SESSION_NAME", "SEXTANT_SESSION_NAME", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ATLAS_CLAIMS_DB", str(db))
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.chdir(work)
    return db, work


def _run(*args: str, app=None):
    return CliRunner().invoke(app or cli.app, list(args), prog_name="sextant")


def test_claim_prints_minutes_and_the_folder_as_given(board):
    db, work = board
    out = _run("claim", "a.txt", "-s", "alpha", "--lease", "90").output
    assert "renewed  under a minute ago, ends in 90 minutes unless renewed" in out
    assert f"folder   {work}" in out  # the case and separators of this system, not the match key
    assert " s ago" not in out and "expires in" not in out and "beat " not in out


def test_refusal_names_the_holder_with_minutes(board):
    _run("claim", "a.txt", "-s", "alpha")
    res = _run("claim", "a.txt", "-s", "beta")
    assert res.exit_code == 3
    assert "renewed under a minute ago, ends in 60 minutes unless renewed" in res.output
    assert "heartbeat 0 s ago" not in res.output


def test_minutes_reads_like_a_person_counts():
    assert store.minutes(0) == "under a minute"
    assert store.minutes(59) == "under a minute"
    assert store.minutes(60) == "1 minute"
    assert store.minutes(3599, up=True) == "60 minutes"
    assert store.minutes(61, up=True) == "2 minutes"


def test_help_explains_lease_heartbeat_and_lane_once(board):
    top = _run("--help").output
    assert "A claim lasts for its lease" in top and "(a heartbeat)" in top
    assert "A lane is a label for a piece of work" in top
    claim_help = _run("claim", "--help").output
    assert "label for the piece of work" in claim_help
    assert "minutes the claim lasts without a renewal" in claim_help


@pytest.mark.parametrize("set_name,first,second", [
    ("SEXTANT_SESSION_NAME", "SEXTANT_SESSION_NAME", "ATLAS_SESSION_NAME"),
    ("ATLAS_SESSION_NAME", "ATLAS_SESSION_NAME", "SEXTANT_SESSION_NAME"),
])
def test_session_help_names_both_spellings_the_users_first(board, monkeypatch, set_name, first, second):
    monkeypatch.setenv(set_name, "night-shift")
    try:
        mod = importlib.reload(cli)
        text = " ".join(_run("check", "--help", app=mod.app).output.replace("\u2502", " ").split())
        assert f"{first} (or {second})" in text, text
    finally:
        monkeypatch.delenv(set_name, raising=False)
        importlib.reload(cli)


def test_no_session_message_uses_the_users_spelling(board, monkeypatch):
    monkeypatch.setenv("SEXTANT_MEMORY_ROOT", str(board[1]))
    res = _run("claim", "a.txt")
    assert res.exit_code == 2 and "SEXTANT_SESSION_NAME" in res.output
    assert "ATLAS_SESSION_NAME" not in res.output


def test_long_claude_code_id_gets_a_one_line_hint(board, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", _LONG_ID)
    res = _run("claim", "a.txt")
    assert res.exit_code == 0
    assert f"Your session name is the id Claude Code gave this shell ({_LONG_ID})" in res.output
    assert "pass -s <short name>" in res.output
    named = _run("claim", "b.txt", "-s", "alpha")
    assert "Your session name is the id" not in named.output


def test_a_board_from_before_the_display_column_keeps_working(board, monkeypatch):
    db, work = board
    db.parent.mkdir(parents=True)
    conn = sqlite3.connect(str(db))
    # the table as the released build creates it (no cwd_shown column)
    conn.execute("CREATE TABLE claims (id TEXT PRIMARY KEY, session TEXT NOT NULL, host TEXT NOT NULL, "
                 "cwd TEXT NOT NULL, intent TEXT NOT NULL, globs TEXT NOT NULL, asked TEXT NOT NULL, "
                 "lane TEXT NOT NULL, shared INTEGER NOT NULL, created REAL NOT NULL, heartbeat REAL NOT NULL, "
                 "lease_s INTEGER NOT NULL, expires REAL NOT NULL)")
    import time
    now = time.time()
    conn.execute("INSERT INTO claims VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 ("C-0ld00001", _LONG_ID, "host1", "c:/projects/demo", "old work",
                  json.dumps(["c:/projects/demo/a.txt"]), json.dumps(["a.txt"]), "", 0, now, now, 3600, now + 3600))
    conn.commit()
    conn.close()
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", _LONG_ID)
    listed = _run("list")
    assert listed.exit_code == 0 and "folder   c:/projects/demo" in listed.output
    assert _run("check", "C:/Projects/demo/a.txt").exit_code == 0  # its own claim: yours
    assert "renewed 1 claim(s)" in _run("renew").output
    released = _run("release")
    assert released.exit_code == 0 and "C-0ld00001" in released.output
