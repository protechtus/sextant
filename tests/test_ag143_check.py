"""Sweep 43 AG143 item 1: `claims check` after an agreed share (round 5, new problem 3).

Session a claims a file, session b claims it again with --shared (as the refusal tells it to).
Before the fix both sessions were told "Held" with exit 3, and neither line said "shared" or
"yours". Now `check` tells the session that asks which claims are its own, which are another
session's shared claim (go on, exit 0) and which are another session's exclusive claim (stop,
exit 3). The MCP tool carries the same facts as added keys.
"""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from atlas_plus.coord import cli, store


@pytest.fixture()
def board(tmp_path, monkeypatch):
    db = tmp_path / "board" / "claims.sqlite"
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.txt").write_text("x\n", encoding="utf-8")
    for var in ("ATLAS_SESSION_NAME", "SEXTANT_SESSION_NAME", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ATLAS_CLAIMS_DB", str(db))
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.chdir(work)
    return db, work


def _run(*args: str):
    return CliRunner().invoke(cli.app, list(args), prog_name="sextant")


def _share(board):
    assert _run("claim", "a.txt", "-s", "alpha", "-i", "edit a").exit_code == 0
    assert _run("claim", "a.txt", "-s", "beta", "-i", "edit a too").exit_code == 3
    assert _run("claim", "a.txt", "-s", "beta", "-i", "edit a too", "--shared").exit_code == 0


def test_first_holder_is_told_the_other_claim_is_shared_and_may_go_on(board):
    _share(board)
    res = _run("check", "a.txt", "-s", "alpha")
    assert res.exit_code == 0, res.output
    assert "shared: you may go on with a.txt" in res.output
    assert "yours: claim C-" in res.output
    assert "shared with: beta on" in res.output
    assert "Held" not in res.output


def test_the_sharer_sees_its_own_shared_claim_and_may_go_on(board):
    _share(board)
    res = _run("check", "a.txt", "-s", "beta")
    assert res.exit_code == 0, res.output
    assert "yours: claim C-" in res.output and "(shared)" in res.output
    assert "shared with: alpha on" in res.output


def test_a_third_session_is_still_told_to_stop_by_the_exclusive_claim(board):
    _share(board)
    res = _run("check", "a.txt", "-s", "gamma")
    assert res.exit_code == 3, res.output
    assert "Held: a.txt (another session holds it and did not share it)" in res.output
    assert "alpha on" in res.output and "also, shared: beta on" in res.output


def test_only_the_asker_holds_it_and_a_free_path(board):
    assert _run("claim", "a.txt", "-s", "alpha").exit_code == 0
    res = _run("check", "a.txt", "-s", "alpha")
    assert res.exit_code == 0 and "yours: only this session holds a.txt" in res.output
    res = _run("check", "b.txt", "-s", "alpha")
    assert res.exit_code == 0 and "free: no session holds b.txt" in res.output


def test_list_marks_the_askers_own_claims_beside_shared(board):
    _share(board)
    out = _run("list", "-s", "beta").output
    beta_line = next(line for line in out.splitlines() if " beta @ " in line)
    alpha_line = next(line for line in out.splitlines() if " alpha @ " in line)
    assert "(shared) (yours)" in beta_line
    assert "(yours)" not in alpha_line and "(shared)" not in alpha_line


def test_store_and_mcp_answer_carry_the_split_as_added_keys(board):
    db, work = board
    _share(board)
    for who, verdict in (("alpha", "shared"), ("beta", "shared"), ("gamma", "held")):
        res = store.check("a.txt", cwd=str(work), session=who, db=db)
        assert res["verdict"] == verdict
        assert res["blocked"] is (verdict == "held")
        assert res["held"] is True  # unchanged meaning: another session has a claim on it
    from atlas_plus.mcp.memory_server.tools.claims import claims_who

    check = claims_who(str(work / "a.txt"), "alpha")["check"]
    assert check["blocked"] is False and check["verdict"] == "shared"
    assert [c["session"] for c in check["shared_with"]] == ["beta"]
    assert [c["session"] for c in check["mine"]] == ["alpha"]
    assert check["exclusive"] == []
