"""AG149 (sweep 44): the acceptance walk's wording items in the claims board and in sync.

Item 1 (MN103 F7 to F10, F12): every command the claims board prints runs when pasted. Each test takes
the command FROM THE OUTPUT, splits it as a shell would and runs it through the real claims CLI.
"""

from __future__ import annotations

import re
import shlex
import sys

import pytest


@pytest.fixture()
def board(tmp_path, monkeypatch):
    db = tmp_path / "board" / "claims.sqlite"
    work = tmp_path / "work"
    work.mkdir()
    for var in ("ATLAS_SESSION_NAME", "SEXTANT_SESSION_NAME", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ATLAS_CLAIMS_DB", str(db))
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.chdir(work)
    return db


def _claims(*args: str):
    from typer.testing import CliRunner

    from atlas_plus.coord import cli as coord_cli
    return CliRunner().invoke(coord_cli.app, list(args), prog_name="sextant")


def _commands(text: str) -> list[str]:
    """Every `...` command in a message, in order."""
    return [part for i, part in enumerate(text.split("`")) if i % 2 == 1]


def _run_printed(cmd: str):
    """Run a printed command as a user would paste it: drop the program words, keep the rest."""
    words = shlex.split(cmd)
    assert "<" not in cmd and ">" not in cmd, cmd  # a placeholder is a redirect in a shell
    words = words[2:] if words[:2] == ["sextant", "claims"] else words[1:]
    return _claims(*words)


def test_notes_prints_the_real_id_and_the_printed_ack_runs(board):
    _claims("note", "alice", "hello", "-s", "bob")
    out = _claims("notes", "-s", "alice")
    assert out.exit_code == 0, out.output
    ack = [c for c in _commands(out.output) if " ack " in c]
    assert len(ack) == 1, out.output
    ran = _run_printed(ack[0])
    assert ran.exit_code == 0 and "acknowledged N-" in ran.output, ran.output
    assert _claims("notes", "-s", "alice").output.strip() == "No notes."


def test_several_notes_print_the_first_waiting_id(board):
    _claims("note", "alice", "one", "-s", "bob")
    _claims("note", "alice", "two", "-s", "carol")
    out = _claims("notes", "-s", "alice").output
    ack = [c for c in _commands(out) if " ack " in c]
    assert len(ack) == 1 and "each one" in out, out
    assert _run_printed(ack[0]).exit_code == 0
    left = _claims("notes", "-s", "alice").output
    assert "    two" in left and "    one" not in left and "Acknowledge it with" in left, left


def test_the_refusal_note_command_sends_a_real_question_and_the_share_command_shares(board):
    _claims("claim", "docs/guide.md", "-i", "editing guide", "-s", "alice")
    refused = _claims("claim", "docs/guide.md", "-s", "bob")
    assert refused.exit_code == 3, refused.output
    assert "<your question>" not in refused.output, refused.output
    note_cmd, share_cmd = _commands(refused.output)
    sent = _run_printed(note_cmd)
    assert sent.exit_code == 0, sent.output
    inbox = _claims("notes", "-s", "alice").output
    assert "Can I take docs/guide.md?" in inbox, inbox
    shared = _run_printed(share_cmd)
    assert shared.exit_code == 0 and "(shared)" in shared.output, shared.output


def test_a_lane_refusal_prints_a_share_command_with_the_lane(board):
    _claims("claim", "--lane", "T-7", "-s", "alice")
    refused = _claims("claim", "--lane", "T-7", "-s", "bob")
    assert refused.exit_code == 3, refused.output
    share_cmd = _commands(refused.output)[-1]
    assert "--lane T-7" in share_cmd, share_cmd
    assert _run_printed(share_cmd).exit_code == 0


def test_note_says_how_the_sender_sees_the_read_and_that_command_shows_it(board):
    left = _claims("note", "alice", "hello", "-s", "bob")
    assert left.exit_code == 0, left.output
    sent_cmd = _commands(left.output)[0]
    assert "--sent" in sent_cmd and sent_cmd.endswith(" -s bob"), sent_cmd
    note_id = left.output.split()[1]
    acked = _claims("ack", note_id, "-s", "alice")
    assert "--sent" in acked.output, acked.output
    seen = _run_printed(sent_cmd)
    assert seen.exit_code == 0 and "ack: alice at" in seen.output, seen.output
    # a CI runner forces styled help: the escape codes split `--sent` apart, so read the help as plain text
    assert "--sent" in re.sub(r"\x1b\[[0-9;]*m", "", _claims("ack", "--help").output)


def test_check_on_a_held_path_prints_a_whole_share_command_that_runs(board):
    _claims("claim", "docs/guide.md", "-s", "alice")
    held = _claims("check", "docs/guide.md", "-s", "carol")
    assert held.exit_code == 3, held.output
    note_cmd, share_cmd = _commands(held.output)
    assert share_cmd.endswith("claim docs/guide.md --shared -s carol"), share_cmd
    assert _run_printed(share_cmd).exit_code == 0
    assert _run_printed(note_cmd).exit_code == 0
    assert _claims("check", "docs/guide.md", "-s", "carol").exit_code == 0


def test_a_path_that_needs_quotes_is_quoted_in_both_commands(board):
    _claims("claim", "my docs/a b.md", "-s", "alice")
    held = _claims("check", "my docs/a b.md", "-s", "carol")
    note_cmd, share_cmd = _commands(held.output)
    assert '"my docs/a b.md"' in share_cmd, share_cmd
    assert _run_printed(note_cmd).exit_code == 0
    assert _run_printed(share_cmd).exit_code == 0


def test_claiming_again_with_a_new_intent_says_the_old_intent_stays(board):
    from atlas_plus.coord import store

    _claims("claim", "docs/guide.md", "-i", "editing guide", "-s", "alice")
    again = _claims("claim", "docs/guide.md", "-i", "second", "-s", "alice")
    assert again.exit_code == 0, again.output
    assert 'Its intent stays "editing guide".' in again.output, again.output
    assert "The new intent was not saved." in again.output, again.output
    assert [c["intent"] for c in store.list_claims()] == ["editing guide"]
    same = _claims("claim", "docs/guide.md", "-i", "editing guide", "-s", "alice").output
    assert "not saved" not in same, same


def test_an_empty_intent_reads_the_same_in_claim_and_check(board):
    made = _claims("claim", "x.md", "-s", "dave").output
    held = _claims("check", "x.md", "-s", "erin").output
    assert "intent   no intent given" in made, made
    assert "no intent given" in held, held
    again = _claims("claim", "x.md", "-s", "dave").output
    assert "It still has no intent." in again, again


# ---- item 2 (round 6 leftover 4): the claims_claim_tool description says what the CLI help says, and
# every key it names is in a real answer

def _claim_description() -> str:
    import asyncio

    from atlas_plus.mcp.memory_server import server

    tools = asyncio.run(server.mcp.list_tools())
    return next(t for t in tools if t.name == "claims_claim_tool").description


def test_the_claim_tool_description_defines_lane_lease_and_heartbeat():
    import re

    text = " ".join(_claim_description().split())
    assert re.search(r"A lane is a label for a piece of work", text), text
    assert re.search(r"The lease: minutes the claim lasts without a renewal", text), text
    assert re.search(r"each renewal \(a heartbeat\) starts the lease again", text), text


def test_every_key_the_claim_tool_description_names_is_in_a_real_answer(board, tmp_path):
    import re

    from atlas_plus.mcp.memory_server.tools.claims import claims_claim

    work = str(tmp_path / "work")
    made = claims_claim("alice", "", ["docs/guide.md"], "", work, False, 0, "")
    refused = claims_claim("bob", "", ["docs/guide.md"], "", work, False, 0, "")
    assert made["ok"] and refused["refused"], (made, refused)
    seen = set(made) | set(made["claim"]) | set(refused) | set(refused["holders"][0])
    named = {k for k in re.findall(r"`([a-z_]+)`", _claim_description())}
    assert {"reason", "folder", "cwd"} <= named, named
    assert named <= seen, sorted(named - seen)
    assert refused["reason"] == refused["error"] and refused["reason"].startswith("refused:")


# ---- item 3 (MN103 F4, round 6 leftover 6): sync messages name the cause in words, never the library's
# class name, and "refused" only when the hub said no. A transport the test controls plays the hub.

_LIBRARY_NAMES = ("ConnectError", "ConnectTimeout", "ReadError", "ReadTimeout", "WriteError", "WriteTimeout",
                  "PoolTimeout", "RemoteProtocolError", "TimeoutException", "NetworkError")


@pytest.fixture()
def sync_sandbox(tmp_path, monkeypatch):
    for key in ("ATLAS_SYNC_HUB", "ATLAS_SYNC_DEVICE_TOKEN", "ATLAS_SYNC_SHARE", "ATLAS_SYNC_TIMEOUT",
                "SEXTANT_SYNC_HUB", "SEXTANT_SYNC_DEVICE_TOKEN", "SEXTANT_SYNC_SHARE", "SEXTANT_SYNC_TIMEOUT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "ws"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    monkeypatch.setenv("COLUMNS", "200")
    (tmp_path / "mem" / "notes").mkdir(parents=True)
    (tmp_path / "mem" / "notes" / "a.md").write_bytes(b"# a\n\nlocal fact\n")
    return tmp_path


def _answers_once_then(exc_type):
    import httpx

    calls = []

    def handler(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(200, json={"ok": True})
        raise exc_type("raw library text", request=request)
    return httpx.MockTransport(handler)


@pytest.mark.parametrize("exc_name, words", [
    ("ConnectError", "the connection was refused"),
    ("ReadError", "it closed the connection"),
    ("RemoteProtocolError", "it closed the connection"),
    ("WriteError", "the connection closed while this device was sending"),
])
def test_a_hub_that_goes_away_is_named_in_words_not_by_class(sync_sandbox, exc_name, words):
    import httpx

    from atlas_plus.sync import client as sc

    c = sc.SyncClient("http://127.0.0.1:9", "tok-" + "ag149", transport=_answers_once_then(getattr(httpx, exc_name)))
    c.health()
    with pytest.raises(sc.SyncHubGoneError) as info:
        c.health()
    msg = str(info.value)
    assert "stopped answering: " + words in msg, msg
    assert not [n for n in _LIBRARY_NAMES if n in msg], msg


@pytest.mark.parametrize("exc_name", ["ConnectError", "ConnectTimeout", "ReadTimeout", "WriteTimeout", "PoolTimeout"])
def test_a_first_request_that_fails_names_no_class(sync_sandbox, exc_name):
    import httpx

    from atlas_plus.sync import client as sc

    def handler(request):
        raise getattr(httpx, exc_name)("raw library text", request=request)

    c = sc.SyncClient("http://127.0.0.1:9", "tok-" + "ag149", transport=httpx.MockTransport(handler), timeout=3)
    with pytest.raises(sc.SyncUnreachableError) as info:
        c.health()
    msg = str(info.value)
    assert not [n for n in _LIBRARY_NAMES if n in msg], msg
    assert "raw library text" not in msg, msg


def _cli_sync(monkeypatch, capsys, transport):
    from atlas_plus.sync import cli
    from atlas_plus.sync import client as sc

    real = getattr(sc.SyncClient, "_real", sc.SyncClient)  # a second call wraps the real class again

    class Wired(real):
        _real = real

        def __init__(self, base_url="", token="", **kw):
            kw["transport"] = transport
            super().__init__(base_url, token, **kw)

    monkeypatch.setattr(sc, "SyncClient", Wired)
    monkeypatch.setattr(sys, "argv", ["sync-cli", "sync", "--hub", "http://127.0.0.1:9", "--token", "tok-" + "ag149"])
    with pytest.raises(SystemExit) as code:
        cli.main()
    return code.value.code, capsys.readouterr().err


def test_a_hub_that_stops_mid_answer_says_stopped_and_a_next_step_that_can_help(sync_sandbox, monkeypatch, capsys):
    import httpx

    class Stall(httpx.SyncByteStream):
        def __iter__(self):
            yield b'{"fi'
            raise httpx.ReadTimeout("raw library text")

    def handler(request):
        return httpx.Response(200, headers={"Content-Type": "application/json"}, stream=Stall())

    code, err = _cli_sync(monkeypatch, capsys, httpx.MockTransport(handler))
    assert code == 2, err
    assert err.startswith("sync stopped: ") and "stopped sending in the middle of its answer" in err, err
    assert "sync` again once the hub is running." in err and "raise ATLAS_SYNC_TIMEOUT" not in err, err
    assert not [n for n in _LIBRARY_NAMES if n in err], err


def test_a_busy_hub_says_stopped_and_a_rejected_token_still_says_refused(sync_sandbox, monkeypatch, capsys):
    import httpx

    code, err = _cli_sync(monkeypatch, capsys, httpx.MockTransport(lambda r: httpx.Response(503, text="busy")))
    assert code == 2 and err.startswith("sync stopped: ") and "busy (HTTP 503)" in err, err
    code, err = _cli_sync(monkeypatch, capsys, httpx.MockTransport(lambda r: httpx.Response(401, json={"detail": "no"})))
    assert code == 2 and err.startswith("sync refused: "), err



def test_a_push_the_hub_cannot_apply_names_no_class(tmp_path, monkeypatch):
    import base64
    import hashlib

    from fastapi.testclient import TestClient

    from atlas_plus.sync import api, apply, devices

    corpus = tmp_path / "mem"
    (corpus / "notes").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(corpus))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    _, token = devices.pair("laptop")

    def broken(*a, **k):
        raise KeyError("raw library text")

    monkeypatch.setattr(apply, "apply_change", broken)
    client = TestClient(api.create_app(), raise_server_exceptions=False, base_url="http://127.0.0.1")
    raw = b"fresh"
    change = {"path": "notes/new.md", "sha256": hashlib.sha256(raw).hexdigest(), "base_sha256": None,
              "content_b64": base64.b64encode(raw).decode("ascii")}
    out = client.post("/sync/v1/push", json={"changes": [change]},
                      headers={"Authorization": f"Bearer {token}"}).json()["results"][0]
    assert out["result"] == "error", out
    assert "KeyError" not in out["detail"] and "audit log" in out["detail"], out


# ---- item 4 (MN103 F2): the hub's line at its connection cap names the setting and its value, once a minute.
# The server's own 503 is untouched. A clock the test controls; the end-to-end case waits on the server's state.

class _Lines(__import__("logging").Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


@pytest.fixture()
def uvicorn_log(monkeypatch):
    import logging

    log = logging.getLogger("uvicorn.error")
    keep = list(log.filters)
    for name in ("ATLAS_SYNC_MAX_CONNECTIONS", "SEXTANT_SYNC_MAX_CONNECTIONS"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    sink = _Lines()
    log.addHandler(sink)
    yield log, sink
    log.removeHandler(sink)
    log.filters[:] = keep


def test_the_cap_line_names_the_setting_in_the_users_spelling_at_most_once_a_minute(uvicorn_log, monkeypatch):
    from atlas_plus import _envnames
    from atlas_plus.sync import api

    log, sink = uvicorn_log
    monkeypatch.setenv("SEXTANT_SYNC_MAX_CONNECTIONS", "2")
    _envnames.adopt_one("ATLAS_SYNC_MAX_CONNECTIONS")
    now = [1000.0]
    limits = api._server_limits()
    assert limits["limit_concurrency"] == 3
    cap_log = api._install_cap_log(api._max_connections(), clock=lambda: now[0])
    for t in (1000.0, 1010.0, 1059.9, 1060.0, 1061.0):
        now[0] = t
        log.warning("Exceeded concurrency limit.")  # the server's own call, word for word
    assert len(sink.lines) == 2, sink.lines
    first, second = sink.lines
    assert "the hub already holds 2 connections" in first, first
    assert "SEXTANT_SYNC_MAX_CONNECTIONS sets the limit." in first and "ATLAS_SYNC_MAX_CONNECTIONS" not in first, first
    assert "2 more were turned away since the last line." in second, second
    assert "Exceeded concurrency limit." not in " ".join(sink.lines)
    log.warning("some other server line")
    assert sink.lines[-1] == "some other server line"
    assert type(cap_log).__name__ == "_CapLog" and sum(type(f).__name__ == "_CapLog" for f in log.filters) == 1


def test_a_real_hub_past_its_cap_still_answers_503_and_logs_the_spelled_line(uvicorn_log, tmp_path, monkeypatch):
    import socket
    import threading
    import time

    uvicorn = pytest.importorskip("uvicorn")
    from atlas_plus.sync import api

    log, sink = uvicorn_log
    corpus = tmp_path / "mem"
    (corpus / "projects").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(corpus))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_SYNC_HEADER_TIMEOUT", "30")
    monkeypatch.setenv("ATLAS_SYNC_MAX_CONNECTIONS", "1")
    server = uvicorn.Server(uvicorn.Config(api.create_app(), host="127.0.0.1", port=0, log_level="warning",
                                           access_log=False, lifespan="off", **api._server_limits()))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        threading.Event().wait(0.05)
    assert server.started
    if sink not in log.handlers:  # the server's logging setup ran after the fixture
        log.addHandler(sink)
    port = server.servers[0].sockets[0].getsockname()[1]
    held = socket.create_connection(("127.0.0.1", port), timeout=20)
    extra = socket.create_connection(("127.0.0.1", port), timeout=20)
    try:
        while len(server.server_state.connections) != 2 and time.monotonic() < deadline:
            threading.Event().wait(0.02)
        extra.sendall(b"GET /sync/v1/health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        answer = b""
        while not answer.endswith(b"\r\n\r\n") and b"\r\n\r\n" not in answer:
            chunk = extra.recv(65536)
            if not chunk:
                break
            answer += chunk
    finally:
        held.close()
        extra.close()
        server.should_exit = True
        thread.join(20)
    assert answer.startswith(b"HTTP/1.1 503"), answer[:80]
    spelled = [ln for ln in sink.lines if "turned away" in ln]
    assert len(spelled) == 1 and "already holds 1 connection." in spelled[0], sink.lines
    assert "ATLAS_SYNC_MAX_CONNECTIONS sets the limit." in spelled[0], spelled


@pytest.mark.parametrize("verb", ["plan", "checkin"])
def test_plan_and_checkin_say_stopped_for_a_busy_hub_too(sync_sandbox, monkeypatch, capsys, verb):
    import httpx

    from atlas_plus.sync import cli
    from atlas_plus.sync import client as sc

    real = getattr(sc.SyncClient, "_real", sc.SyncClient)
    busy = httpx.MockTransport(lambda r: httpx.Response(503, text="busy"))

    class Wired(real):
        _real = real

        def __init__(self, base_url="", token="", **kw):
            kw["transport"] = busy
            super().__init__(base_url, token, **kw)

    monkeypatch.setattr(sc, "SyncClient", Wired)
    monkeypatch.setattr(sys, "argv", ["sync-cli", verb, "--hub", "http://127.0.0.1:9", "--token", "tok-" + "ag149"])
    with pytest.raises(SystemExit) as code:
        cli.main()
    err = capsys.readouterr().err
    assert code.value.code == 2 and err.startswith(f"{verb} stopped: "), (code.value.code, err)
