"""AG152 (SEX-053): every server the product starts bounds what a peer can hold.

The sync hub got a request-head deadline and a connection cap (AG148) and a body deadline (AG145). The MCP
server in HTTP mode, the Brain, the dashboard and the two capture proxies called uvicorn with its defaults: half
a request line, or one byte of a second request on a kept-alive connection, was held for good; 200 idle sockets
were all held while request 201 was still served; and a body that stopped midway was held for good (the
dashboard's POST /api/tasks even with a key set and no token sent).

The mechanism lives in `atlas_plus._serve_limits`. These tests (1) run each server's real start path with
uvicorn.run replaced by a recorder and check what it was handed, and (2) drive the shared protocol and body
wrapper with a real loopback server on port 0 whose own state the test reads (the pattern of
tests/test_ag148.py): no small receive buffer, no sleep, nothing that measures the runner's network stack.
Linux and macOS run the same selector-loop call_later and transport.close, so their clients read EOF as
Windows does.
"""

from __future__ import annotations

import logging
import socket
import sys
import threading
import time

import pytest

uvicorn = pytest.importorskip("uvicorn")

from atlas_plus import _serve_limits  # noqa: E402

OUTER = 20.0
HTTP_NAMES = ("ATLAS_HTTP_HEADER_TIMEOUT", "SEXTANT_HTTP_HEADER_TIMEOUT", "ATLAS_HTTP_BODY_TIMEOUT",
              "SEXTANT_HTTP_BODY_TIMEOUT", "ATLAS_HTTP_MAX_CONNECTIONS", "SEXTANT_HTTP_MAX_CONNECTIONS")


@pytest.fixture
def clean_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    for name in HTTP_NAMES:
        monkeypatch.setenv(name, "")  # recorded, so the teardown also removes a value adopt_one copied over
        monkeypatch.delenv(name)
    return monkeypatch


class _Recorded(Exception):
    pass


def _recorder(monkeypatch):
    seen: dict = {}

    def fake_run(app, **kwargs):
        seen.update(kwargs, app=app)
        raise _Recorded()

    monkeypatch.setattr(uvicorn, "run", fake_run)
    return seen


def _start_mcp(mp):
    from atlas_plus.mcp.memory_server import server
    mp.setattr(server, "_check_port_free", lambda host: None)
    server._run_http_with_auth("k" * 40)


def _start_brain(mp):
    from atlas_plus.brain import server
    mp.setattr(server, "_API_KEY", "k" * 40)
    mp.setattr(server, "_install_key_redaction", lambda: None)
    mp.setattr(sys, "argv", ["brain"])
    server.main()


def _start_dashboard(mp):
    from atlas_plus.web import app
    mp.setattr(app, "API_KEY", "k" * 40)
    mp.setattr(app, "_port_free", lambda host, port: True)
    mp.setattr(sys, "argv", ["web"])
    app.main()


def _start_ollama_proxy(mp):
    from atlas_plus.transcripts.sources import ollama_native
    mp.setattr(sys, "argv", ["proxy"])
    ollama_native.main()


def _start_openai_proxy(mp):
    from atlas_plus.transcripts.sources import openai_proxy
    mp.setattr(sys, "argv", ["proxy"])
    openai_proxy.main()


STARTS = {"MCP server": _start_mcp, "Brain": _start_brain, "dashboard": _start_dashboard,
          "Ollama capture proxy": _start_ollama_proxy, "OpenAI capture proxy": _start_openai_proxy}


@pytest.mark.parametrize("who", sorted(STARTS))
def test_every_server_start_hands_uvicorn_the_head_deadline_the_cap_and_the_body_deadline(clean_env, who):
    seen = _recorder(clean_env)
    with pytest.raises(_Recorded):
        STARTS[who](clean_env)
    proto = seen.get("http")
    assert isinstance(proto, type) and proto.__name__ == "_HeadDeadline", seen
    assert seen.get("limit_concurrency") == _serve_limits.DEFAULT_MAX_CONNECTIONS + 1, seen
    served = seen.get("app")
    assert isinstance(served, _serve_limits.body_deadline) and served.who == who, served


@pytest.mark.parametrize("who", sorted(STARTS))
def test_the_cap_setting_reaches_each_server_in_either_spelling(clean_env, who):
    clean_env.setenv("SEXTANT_HTTP_MAX_CONNECTIONS", "7")
    seen = _recorder(clean_env)
    with pytest.raises(_Recorded):
        STARTS[who](clean_env)
    assert seen.get("limit_concurrency") == 8, seen


def test_the_settings_read_both_spellings_and_fall_back(clean_env):
    assert _serve_limits.header_timeout() == _serve_limits.DEFAULT_HEADER_TIMEOUT_SECONDS
    clean_env.setenv("SEXTANT_HTTP_HEADER_TIMEOUT", "7")
    assert _serve_limits.header_timeout() == 7.0
    clean_env.delenv("SEXTANT_HTTP_HEADER_TIMEOUT")
    for bad in ("0", "-1", "soon"):
        clean_env.setenv("ATLAS_HTTP_HEADER_TIMEOUT", bad)
        assert _serve_limits.header_timeout() == _serve_limits.DEFAULT_HEADER_TIMEOUT_SECONDS
        clean_env.setenv("ATLAS_HTTP_MAX_CONNECTIONS", bad)
        assert _serve_limits.max_connections() == _serve_limits.DEFAULT_MAX_CONNECTIONS


def test_the_hub_keeps_its_own_settings(clean_env):
    from atlas_plus.sync import api
    clean_env.setenv("ATLAS_HTTP_MAX_CONNECTIONS", "3")  # the shared setting does not reach the hub
    clean_env.setenv("ATLAS_SYNC_MAX_CONNECTIONS", "5")
    assert api._server_limits()["limit_concurrency"] == 6
    clean_env.delenv("ATLAS_SYNC_MAX_CONNECTIONS")


def test_an_unknown_server_library_runs_as_before_with_one_line(clean_env, caplog):
    caplog.set_level(logging.WARNING, logger="atlas_plus._serve_limits")
    clean_env.setitem(sys.modules, "uvicorn.protocols.http.httptools_impl", None)  # import fails; restored after
    clean_env.setitem(sys.modules, "uvicorn.protocols.http.h11_impl", None)
    limits = _serve_limits.server_limits("dashboard")
    assert limits["http"] == "auto"
    lines = [r.getMessage() for r in caplog.records if "request head deadline" in r.getMessage()]
    assert len(lines) == 1 and "dashboard" in lines[0] and "HTTP_HEADER_TIMEOUT" in lines[0], lines


# -- the shared protocol and body wrapper on a real loopback server ------------------------------------------

async def _app(scope, receive, send):
    if scope["type"] != "http":
        return
    body = b""
    while True:
        message = await receive()
        body += message.get("body", b"")
        if not message.get("more_body"):
            break
    _app.bodies.append(body)
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"2")]})
    await send({"type": "http.response.body", "body": b"ok"})


_app.bodies = []


class _Server:
    def __init__(self, who: str = "test server"):
        self.server = uvicorn.Server(uvicorn.Config(
            _serve_limits.body_deadline(_app, who), host="127.0.0.1", port=0, log_level="warning",
            access_log=False, lifespan="off", **_serve_limits.server_limits(who)))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self) -> int:
        self.thread.start()
        deadline = time.monotonic() + OUTER
        while time.monotonic() < deadline and not self.server.started:
            threading.Event().wait(0.05)
        assert self.server.started, "the test server did not start"
        return self.server.servers[0].sockets[0].getsockname()[1]

    def __exit__(self, *exc) -> None:
        self.server.should_exit = True
        self.thread.join(OUTER)

    def open_count(self, n: int) -> None:
        deadline = time.monotonic() + OUTER
        while time.monotonic() < deadline and len(self.server.server_state.connections) != n:
            threading.Event().wait(0.02)
        assert len(self.server.server_state.connections) == n


def _connect(port: int) -> socket.socket:
    s = socket.create_connection(("127.0.0.1", port), timeout=OUTER)
    s.settimeout(OUTER)
    return s


def _ended(s: socket.socket) -> bool:
    try:
        while True:
            if not s.recv(65536):
                return True
    except (ConnectionResetError, ConnectionAbortedError):
        return True
    except socket.timeout:
        return False


def _read_answer(s: socket.socket) -> bytes:
    got = b""
    while b"\r\n\r\n" not in got:
        chunk = s.recv(65536)
        if not chunk:
            break
        got += chunk
    return got


@pytest.mark.parametrize("name", ("ATLAS_HTTP_HEADER_TIMEOUT", "SEXTANT_HTTP_HEADER_TIMEOUT"))
def test_half_a_request_line_is_cut_and_logged_with_the_servers_name(clean_env, caplog, name):
    clean_env.setenv(name, "0.5")
    caplog.set_level(logging.WARNING, logger="atlas_plus._serve_limits")
    server = _Server("Brain")
    with server as port:
        s = _connect(port)
        try:
            s.sendall(b"GET /hea")
            assert _ended(s), "the server held an unfinished request head"
        finally:
            s.close()
        server.open_count(0)
    lines = [r.getMessage() for r in caplog.records if "did not finish its request head" in r.getMessage()]
    assert len(lines) == 1 and lines[0].startswith("Brain: ") and "HTTP_HEADER_TIMEOUT" in lines[0], lines


def test_a_complete_request_is_answered_and_not_cut(clean_env, caplog):
    clean_env.setenv("ATLAS_HTTP_HEADER_TIMEOUT", "3")
    caplog.set_level(logging.WARNING, logger="atlas_plus._serve_limits")
    with _Server() as port:
        s = _connect(port)
        try:
            s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
            answer = _read_answer(s)
        finally:
            s.close()
    assert answer.startswith(b"HTTP/1.1 200"), answer[:80]
    assert not [r for r in caplog.records if "did not finish its request head" in r.getMessage()]


def test_a_connection_past_the_cap_gets_503_and_the_cap_frees_up(clean_env):
    clean_env.setenv("ATLAS_HTTP_MAX_CONNECTIONS", "2")
    ask = b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"
    server = _Server()
    with server as port:
        held = [_connect(port), _connect(port)]  # two open connections that have sent nothing yet
        extra = _connect(port)
        try:
            server.open_count(3)
            extra.sendall(ask)
            refused = _read_answer(extra)
            assert _ended(extra)
            extra.close()
            server.open_count(2)
            held[0].sendall(ask)
            served = _read_answer(held[0])
        finally:
            for s in held + [extra]:
                s.close()
    assert refused.startswith(b"HTTP/1.1 503"), refused[:80]
    assert served.startswith(b"HTTP/1.1 200"), served[:80]


@pytest.mark.parametrize("name", ("ATLAS_HTTP_BODY_TIMEOUT", "SEXTANT_HTTP_BODY_TIMEOUT"))
def test_a_body_that_stops_midway_gets_408_and_one_line(clean_env, caplog, name):
    clean_env.setenv(name, "0.5")
    caplog.set_level(logging.WARNING, logger="atlas_plus._serve_limits")
    with _Server("dashboard") as port:
        s = _connect(port)
        try:
            s.sendall(b"POST /api/tasks HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                      b"Content-Length: 1000\r\n\r\n{\"a\":\"")
            answer = _read_answer(s)
            assert _ended(s), "the server held a connection whose body stopped"
        finally:
            s.close()
    assert answer.startswith(b"HTTP/1.1 408"), answer[:80]
    lines = [r.getMessage() for r in caplog.records if "body bytes, then nothing" in r.getMessage()]
    assert len(lines) == 1 and lines[0].startswith("dashboard: POST /api/tasks") and "HTTP_BODY_TIMEOUT" in lines[0], lines


def test_a_body_sent_in_two_pieces_reaches_the_route_whole(clean_env):
    clean_env.setenv("ATLAS_HTTP_BODY_TIMEOUT", "3")
    _app.bodies.clear()
    with _Server() as port:
        s = _connect(port)
        try:
            s.sendall(b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhel")
            s.sendall(b"lo")
            answer = _read_answer(s)
        finally:
            s.close()
    assert answer.startswith(b"HTTP/1.1 200"), answer[:80]
    assert _app.bodies == [b"hello"]
