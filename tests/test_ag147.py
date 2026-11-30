"""AG147 (sweep 43): leftovers of AG143 and AG145, and G28 rows.

Item 1: a sync against a hub that stops SENDING in the middle of an answer said "did not answer". A raw
loopback socket server plays the hub: it sends the status line, the headers and part of the body, then goes
quiet (or it accepts and never answers). The deadline is set through SEXTANT_SYNC_TIMEOUT, so the message
must name that spelling. No real hub, no sleeps, no wall-clock ratio.
"""

from __future__ import annotations

import socket
import sys
import threading

import pytest

from atlas_plus import _envnames
from atlas_plus.sync import client as sc


@pytest.fixture(autouse=True)
def _sandbox(tmp_path, monkeypatch):
    for key in ("ATLAS_SYNC_HUB", "ATLAS_SYNC_DEVICE_TOKEN", "ATLAS_SYNC_SHARE", "ATLAS_SYNC_TIMEOUT",
                "SEXTANT_SYNC_HUB", "SEXTANT_SYNC_DEVICE_TOKEN", "SEXTANT_SYNC_SHARE", "SEXTANT_SYNC_TIMEOUT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "ws"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    monkeypatch.setenv("COLUMNS", "120")
    (tmp_path / "mem" / "notes").mkdir(parents=True)
    (tmp_path / "mem" / "notes" / "a.md").write_bytes(b"# a\n\nlocal fact\n")
    return tmp_path


def _new_spelling_deadline(monkeypatch, seconds: str) -> None:
    monkeypatch.setenv("SEXTANT_SYNC_TIMEOUT", seconds)
    _envnames.adopt_one("ATLAS_SYNC_TIMEOUT")  # what the import-time adoption does for a set SEXTANT_ name


class QuietHub:
    """A loopback hub that reads one request, then either sends headers and half a body ("half") or nothing."""

    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.srv.settimeout(0.2)
        self.held: list[socket.socket] = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.srv.getsockname()[1]}"

    def _run(self) -> None:
        while not self.stop.is_set():
            try:
                conn, _ = self.srv.accept()
            except (socket.timeout, OSError):
                continue
            self.held.append(conn)
            conn.settimeout(5)
            buf = b""
            try:
                while b"\r\n\r\n" not in buf:
                    data = conn.recv(4096)
                    if not data:
                        break
                    buf += data
                if self.mode == "half":
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 4000\r\n\r\n"
                                 b'{"files": {' + b" " * 200)
            except OSError:
                pass

    def close(self) -> None:
        self.stop.set()
        self.thread.join(5)
        for c in self.held:
            c.close()
        self.srv.close()


@pytest.fixture
def hub(request):
    h = QuietHub(request.param)
    yield h
    h.close()


def _corpus(root) -> dict:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.mark.parametrize("hub", ["half"], indirect=True)
def test_a_hub_that_stops_mid_answer_is_told_from_one_that_never_answered(_sandbox, monkeypatch, hub):
    _new_spelling_deadline(monkeypatch, "0.5")
    with sc.SyncClient(hub.url, "tok-" + "ag147") as c:
        with pytest.raises(sc.SyncClientError) as info:
            c.remote_manifest()
    msg = str(info.value)
    assert "stopped sending in the middle of its answer" in msg, msg
    assert "for 0.5 s" in msg and "did not answer" not in msg, msg
    assert "SEXTANT_SYNC_TIMEOUT sets the limit" in msg and "ATLAS_SYNC_TIMEOUT" not in msg, msg
    assert "Next: run `" in msg and " sync` again" in msg, msg


@pytest.mark.parametrize("hub", ["silent"], indirect=True)
def test_a_hub_that_never_answers_still_says_did_not_answer_with_a_next_step(_sandbox, monkeypatch, hub):
    _new_spelling_deadline(monkeypatch, "0.5")
    with sc.SyncClient(hub.url, "tok-" + "ag147") as c:
        with pytest.raises(sc.SyncClientError) as info:
            c.remote_manifest()
    msg = str(info.value)
    assert "did not answer within 0.5 s" in msg and "middle" not in msg, msg
    assert "SEXTANT_SYNC_TIMEOUT" in msg and "ATLAS_SYNC_TIMEOUT" not in msg, msg
    assert "Next: run `" in msg and " sync` again" in msg, msg


@pytest.mark.parametrize("hub", ["half"], indirect=True)
def test_the_sync_command_exits_2_and_writes_nothing_from_a_half_answer(_sandbox, monkeypatch, capsys, hub):
    from atlas_plus.sync import cli

    _new_spelling_deadline(monkeypatch, "0.5")
    before = _corpus(_sandbox / "mem")
    monkeypatch.setattr(sys, "argv", ["sync-cli", "sync", "--hub", hub.url, "--token", "tok-" + "ag147"])
    with pytest.raises(SystemExit) as code:
        cli.main()
    assert code.value.code == 2
    err = capsys.readouterr().err
    assert "stopped sending in the middle of its answer" in err and "SEXTANT_SYNC_TIMEOUT" in err, err
    assert _corpus(_sandbox / "mem") == before


# ---- item 2: a claim on a path the asker already holds (AG143 F1, not-done table) -------------------

@pytest.fixture()
def board(tmp_path, monkeypatch):
    db = tmp_path / "board" / "claims.sqlite"
    work = tmp_path / "work"
    work.mkdir()
    for var in ("ATLAS_SESSION_NAME", "SEXTANT_SESSION_NAME", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ATLAS_CLAIMS_DB", str(db))
    monkeypatch.chdir(work)
    return db


def _claims(*args: str):
    from typer.testing import CliRunner

    from atlas_plus.coord import cli as coord_cli
    return CliRunner().invoke(coord_cli.app, list(args), prog_name="sextant")


def test_claiming_the_same_path_twice_renews_the_claim_and_says_so(board):
    from atlas_plus.coord import store

    first = _claims("claim", "a.txt", "-s", "alpha")
    assert first.exit_code == 0, first.output
    again = _claims("claim", "a.txt", "-s", "alpha")
    assert again.exit_code == 0, again.output
    assert len(store.list_claims()) == 1  # one claim stored, not a silent second one
    listed = _claims("list").output
    assert listed.count("alpha @") == 1, listed
    assert "already yours" in again.output and "no second claim was added" in again.output, again.output
    released = _claims("release", "-s", "alpha")
    assert "released 1 claim(s)" in released.output, released.output


def test_a_wider_claim_beside_your_own_is_added_and_named(board):
    _claims("claim", "a.txt", "-s", "alpha")
    wider = _claims("claim", "a.txt", "b.txt", "-s", "alpha")
    assert wider.exit_code == 0, wider.output
    assert "already holds part of this in C-" in wider.output, wider.output
    assert "A second claim was added" in wider.output and " release C-" in wider.output, wider.output
    assert _claims("list").output.count("alpha @") == 2


def test_the_mcp_tool_carries_the_same_fact_as_added_keys(board, tmp_path):
    from atlas_plus.mcp.memory_server.tools import claims as tool

    path = str(tmp_path / "work" / "a.txt")
    one = tool.claims_claim("alpha", "edit", [path])
    two = tool.claims_claim("alpha", "edit", [path])
    assert one["ok"] and two["ok"], (one, two)
    assert one["renewed_existing"] == "" and one["already_yours"] == []
    assert two["renewed_existing"] == one["claim"]["id"] and two["already_yours"] == [one["claim"]["id"]]
    assert two["claim"]["id"] == one["claim"]["id"]
    assert set(one) <= set(two) and {"claim", "overlaps"} <= set(two)  # keys added, none renamed


# ---- item 3: G28 rows, each message read in the SEXTANT_ spelling -----------------------------------

def _sextant(monkeypatch, **values: str) -> None:
    """Set settings the way a user who types SEXTANT_<NAME> does, then adopt them as the import does."""
    for name, value in values.items():
        monkeypatch.delenv("ATLAS_" + name, raising=False)
        monkeypatch.setenv("SEXTANT_" + name, value)
        _envnames.adopt_one("ATLAS_" + name)


def test_the_autonomous_gates_name_the_setting_as_the_user_spells_it(monkeypatch):
    from atlas_plus import autonomous

    _sextant(monkeypatch, AUTONOMOUS="off", SESSION_AUTONOMOUS="off", INTERACTIVE_WRITES="off")
    with pytest.raises(RuntimeError) as one:
        autonomous.require_autonomous_writes("tag")
    with pytest.raises(RuntimeError) as two:
        autonomous.require_session_write("summary")
    with pytest.raises(RuntimeError) as three:
        autonomous.require_write("remember", interactive=True)
    for info, name in ((one, "SEXTANT_AUTONOMOUS"), (two, "SEXTANT_SESSION_AUTONOMOUS"),
                       (three, "SEXTANT_INTERACTIVE_WRITES")):
        msg = str(info.value)
        assert f"Set {name}=on" in msg and "ATLAS_" not in msg, msg


def test_the_intake_folder_message_follows_the_users_spelling(monkeypatch):
    from atlas_plus.intake import engine

    monkeypatch.delenv("ATLAS_INTAKE_DIR", raising=False)
    monkeypatch.delenv("SEXTANT_INTAKE_DIR", raising=False)
    _sextant(monkeypatch, AUTONOMOUS="off")  # this user spells settings SEXTANT_
    with pytest.raises(Exception) as info:
        engine.source_dir(None)
    msg = str(info.value)
    assert "set SEXTANT_INTAKE_DIR" in msg and "ATLAS_" not in msg, msg


def test_local_only_refusal_names_the_setting_as_typed(monkeypatch):
    from atlas_plus import llm

    _sextant(monkeypatch, LOCAL_ONLY="on")
    monkeypatch.setenv("ATLAS_BRAIN_PROVIDER", "anthropic")
    monkeypatch.setattr(llm, "_provider_name_for", lambda role: "anthropic")
    with pytest.raises(llm.ProviderError) as info:
        llm.get_provider("brain")
    msg = str(info.value)
    assert msg.startswith("SEXTANT_LOCAL_ONLY is on") and "ATLAS_" not in msg, msg


def test_backup_without_a_remote_names_the_setting_as_typed(monkeypatch, _sandbox):
    from rich.console import Console
    from typer.testing import CliRunner

    from atlas_plus import backup

    _sextant(monkeypatch, AUTONOMOUS="off")
    monkeypatch.setattr(backup, "RCLONE_REMOTE", "")
    for cmd in ("verify", "now"):
        con = Console(record=True, width=400, file=__import__("io").StringIO())
        monkeypatch.setattr(backup, "console", con)
        result = CliRunner().invoke(backup.app, [cmd], prog_name="sextant-backup")
        text = con.export_text() + result.output
        assert result.exit_code != 0, (cmd, text)
        assert "SEXTANT_RCLONE_REMOTE" in text and "ATLAS_RCLONE" not in text, (cmd, text)


def test_verify_against_a_closed_port_names_the_host_setting_as_typed(monkeypatch):
    from atlas_plus import roundtrip

    _sextant(monkeypatch, AUTONOMOUS="off")
    rpc, close = roundtrip._http_rpc("http://127.0.0.1:9/mcp", "", 2, [])
    with pytest.raises(RuntimeError) as info:
        rpc("initialize", {})
    msg = str(info.value)
    assert "bind SEXTANT_MCP_HOST=0.0.0.0" in msg and "ATLAS_MCP_HOST" not in msg, msg


# ---- item 2b (MN102 via the coordinator): next commands carry -s, check beside a share, renew says until when

def test_a_refusal_hint_carries_the_session_passed_with_s_and_runs_as_printed(board):
    import shlex

    _claims("claim", "src/app.py", "-s", "alpha")
    refused = _claims("claim", "src/app.py", "-s", "beta")
    assert refused.exit_code == 3, refused.output
    line = next(ln for ln in refused.output.splitlines() if ln.startswith("Next: ask the holder"))
    printed = line.split("`")[1]
    assert printed.endswith(" -s beta"), printed
    ran = _claims(*shlex.split(printed)[2:])  # drop the program words, keep what the user would type
    assert ran.exit_code == 0 and "left N-" in ran.output, ran.output


def test_the_ack_hint_carries_the_session_and_the_setting_case_stays_as_it_was(board, monkeypatch):
    _claims("note", "alpha", "hello", "-s", "beta")
    by_flag = _claims("notes", "-s", "alpha").output
    assert "ack N-" in by_flag and " -s alpha`" in by_flag, by_flag  # AG149: the real id, not <id>
    monkeypatch.setenv("ATLAS_SESSION_NAME", "alpha")
    by_setting = _claims("notes").output
    assert "ack N-" in by_setting and "-s alpha" not in by_setting, by_setting


def test_check_beside_a_share_says_the_asker_holds_nothing(board):
    _claims("claim", "src/app.py", "-s", "alpha", "--shared")
    out = _claims("check", "src/app.py", "-s", "gamma")
    assert out.exit_code == 0, out.output  # exit codes unchanged
    assert "alpha holds src/app.py as shared" in out.output, out.output
    assert "This session holds no claim on it" in out.output, out.output
    assert "you may go on" not in out.output and "--shared -s gamma`" in out.output, out.output


def test_renew_says_until_when_from_the_lease(board):
    _claims("claim", "a.txt", "-s", "alpha", "--lease", "90")
    out = _claims("renew", "-s", "alpha").output
    assert "renewed 1 claim(s)" in out and "ends in 90 minutes unless renewed again" in out, out
    out = _claims("renew", "-s", "alpha", "--lease", "30").output
    assert "ends in 30 minutes unless renewed again" in out, out
