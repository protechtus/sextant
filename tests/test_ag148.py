"""AG148 (SEX-053): the sync hub gives an unfinished request head a deadline.

A peer that opened a connection and sent half a request line, or one byte of a second request on a kept-alive
connection, was held for good with nothing in the log. Every head now has a total deadline,
ATLAS_SYNC_HEADER_TIMEOUT (SEXTANT_SYNC_HEADER_TIMEOUT too); when it runs out the hub logs one warning line and
closes the connection. A slow client that finishes its head in time is not cut. The tests run a real uvicorn
server built the way `atlas-sync serve` builds it, on a free loopback port, and raw sockets. Nothing branches on
the platform: Linux, macOS and Windows all answer a closed connection with EOF on the reading side.
"""
from __future__ import annotations

import logging
import socket
import sys
import threading
import time

import pytest

from atlas_plus.sync import api

OUTER = 20.0  # seconds a test waits at most; the hub's own limit in these tests is 0.5 to 3 s
NAMES = ("ATLAS_SYNC_HEADER_TIMEOUT", "SEXTANT_SYNC_HEADER_TIMEOUT")


@pytest.fixture
def hub_env(tmp_path, monkeypatch):
    corpus = tmp_path / "mem"
    (corpus / "projects").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(corpus))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    for name in NAMES + ("ATLAS_SYNC_MAX_CONNECTIONS", "SEXTANT_SYNC_MAX_CONNECTIONS"):
        monkeypatch.setenv(name, "")  # recorded, so the teardown also removes a value adopt_one copied over
        monkeypatch.delenv(name)
    return monkeypatch


class _Server:
    def __init__(self):
        uvicorn = pytest.importorskip("uvicorn")
        self.server = uvicorn.Server(uvicorn.Config(
            api.create_app(), host="127.0.0.1", port=0, log_level="warning", access_log=False, lifespan="off",
            **api._server_limits()))  # the same build as api.main()
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self) -> int:
        self.thread.start()
        for _ in range(400):
            if self.server.started:
                break
            threading.Event().wait(0.05)
        assert self.server.started, "the test hub did not start"
        return self.server.servers[0].sockets[0].getsockname()[1]

    def __exit__(self, *exc) -> None:
        self.server.should_exit = True
        self.thread.join(OUTER)


def _connect(port: int) -> socket.socket:
    s = socket.create_connection(("127.0.0.1", port), timeout=OUTER)
    s.settimeout(OUTER)
    return s


def _ended(s: socket.socket) -> bool:
    """True when the hub closed the connection (EOF or reset) before OUTER ran out."""
    try:
        while True:
            data = s.recv(65536)
            if not data:
                return True
    except (ConnectionResetError, ConnectionAbortedError):
        return True
    except socket.timeout:
        return False


def _read_answer(s: socket.socket) -> bytes:
    got = b""
    while b"\r\n\r\n" not in got:
        got += s.recv(65536)
    head, _, body = got.partition(b"\r\n\r\n")
    length = [int(line.split(b":", 1)[1]) for line in head.split(b"\r\n") if line.lower().startswith(b"content-length:")]
    while length and len(body) < length[0]:
        body += s.recv(65536)
    return head + b"\r\n\r\n" + body


def _answered(server: "_Server") -> None:
    """Wait until the SERVER has finished the answer the client just read. The client holds every byte a step
    before the server marks the response complete; a byte sent in between is taken as part of the request in
    flight and the server's own keep-alive timer (not the head deadline) ends the connection."""
    deadline = time.monotonic() + OUTER
    while time.monotonic() < deadline:
        cycles = [c.cycle for c in list(server.server.server_state.connections) if getattr(c, "cycle", None) is not None]
        if cycles and all(c.response_complete for c in cycles):
            return
        threading.Event().wait(0.01)
    raise AssertionError("the test hub never finished its answer")


def _head_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if "did not finish its request head" in r.getMessage()]


def _wait_lines(caplog, n: int) -> list[str]:
    deadline = time.monotonic() + OUTER
    while time.monotonic() < deadline and len(_head_lines(caplog)) < n:
        threading.Event().wait(0.05)
    return _head_lines(caplog)


@pytest.mark.parametrize("name", NAMES)
def test_half_a_request_line_is_cut_and_logged_once(hub_env, caplog, name):
    hub_env.setenv(name, "0.5")
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    with _Server() as port:
        s = _connect(port)
        try:
            s.sendall(b"GET /sync/v1/mani")  # no token, the line never ends
            assert _ended(s), "the hub still holds a connection whose request head never finished"
        finally:
            s.close()
        lines = _wait_lines(caplog, 1)
    assert len(lines) == 1, lines
    assert name in lines[0] and "0.5 s" in lines[0] and "closing it" in lines[0]


def test_one_byte_of_a_second_request_on_a_kept_alive_connection_is_cut(hub_env, caplog):
    hub_env.setenv("SEXTANT_SYNC_HEADER_TIMEOUT", "0.5")
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    server = _Server()
    with server as port:
        s = _connect(port)
        try:
            s.sendall(("GET /health HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % port).encode("ascii"))
            assert _read_answer(s).startswith(b"HTTP/1.1 200")
            _answered(server)
            s.sendall(b"G")  # keep-alive's own timer is cancelled by this byte
            assert _ended(s), "one byte of a second request held the connection"
        finally:
            s.close()
        lines = _wait_lines(caplog, 1)
    assert len(lines) == 1 and "SEXTANT_SYNC_HEADER_TIMEOUT" in lines[0], lines


def test_a_slow_head_that_finishes_in_time_is_answered(hub_env, caplog):
    hub_env.setenv("ATLAS_SYNC_HEADER_TIMEOUT", "3")
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    head = ("GET /health HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n")
    with _Server() as port:
        s = _connect(port)
        try:
            data = (head % port).encode("ascii")
            for i in range(0, len(data), 8):  # eight bytes at a time, a short pause between pieces
                s.sendall(data[i:i + 8])
                threading.Event().wait(0.02)
            answer = _read_answer(s)
        finally:
            s.close()
    assert answer.startswith(b"HTTP/1.1 200") and b'"role":"hub"' in answer
    assert _head_lines(caplog) == []


def test_an_unknown_server_runs_as_before_with_one_line(hub_env, caplog):
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    hub_env.setitem(sys.modules, "uvicorn.protocols.http.httptools_impl", None)  # import fails; restored after
    hub_env.setitem(sys.modules, "uvicorn.protocols.http.h11_impl", None)
    assert api._head_deadline_protocol(1.0) == "auto"
    lines = [r.getMessage() for r in caplog.records if "request head deadline" in r.getMessage()]
    assert len(lines) == 1 and "ATLAS_SYNC_HEADER_TIMEOUT has no effect" in lines[0]


def test_the_setting_reads_both_spellings_and_falls_back(hub_env):
    assert api._header_timeout() == api.DEFAULT_HEADER_TIMEOUT_SECONDS
    hub_env.setenv("SEXTANT_SYNC_HEADER_TIMEOUT", "7")
    assert api._header_timeout() == 7.0
    hub_env.setenv("ATLAS_SYNC_HEADER_TIMEOUT", "nonsense")
    hub_env.delenv("SEXTANT_SYNC_HEADER_TIMEOUT")
    assert api._header_timeout() == api.DEFAULT_HEADER_TIMEOUT_SECONDS


def test_the_h11_server_gets_the_same_deadline(hub_env, caplog):
    pytest.importorskip("h11")
    hub_env.setenv("ATLAS_SYNC_HEADER_TIMEOUT", "0.5")
    hub_env.setitem(sys.modules, "uvicorn.protocols.http.httptools_impl", None)  # no httptools: uvicorn's h11 server
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    server = _Server()
    assert "H11Protocol" in [c.__name__ for c in server.server.config.http.__mro__]
    with server as port:
        s = _connect(port)
        t = _connect(port)
        try:
            s.sendall(b"GET /sync/v1/mani")
            t.sendall(("GET /health HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % port).encode("ascii"))
            assert _read_answer(t).startswith(b"HTTP/1.1 200")
            _answered(server)
            t.sendall(b"G")
            assert _ended(s) and _ended(t)
        finally:
            s.close()
            t.close()
        lines = _wait_lines(caplog, 2)
    assert len(lines) == 2, lines


@pytest.mark.parametrize("name", ("ATLAS_SYNC_MAX_CONNECTIONS", "SEXTANT_SYNC_MAX_CONNECTIONS"))
def test_a_connection_past_the_cap_gets_503_and_the_cap_frees_up(hub_env, name):
    hub_env.setenv(name, "2")
    ask = "GET /health HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n"
    server = _Server()

    def open_count(n: int) -> None:  # wait until the server itself counts n open connections
        deadline = time.monotonic() + OUTER
        while time.monotonic() < deadline and len(server.server.server_state.connections) != n:
            threading.Event().wait(0.02)
        assert len(server.server.server_state.connections) == n

    with server as port:
        held = [_connect(port), _connect(port)]  # two open connections that have sent nothing yet
        extra = _connect(port)
        try:
            open_count(3)
            extra.sendall((ask % port).encode("ascii"))
            refused = _read_answer(extra)
            assert _ended(extra)  # the refused connection is closed by the hub
            extra.close()
            open_count(2)
            held[0].sendall((ask % port).encode("ascii"))
            served = _read_answer(held[0])  # a held connection is still served: the cap refuses only past it
        finally:
            for s in held + [extra]:
                s.close()
    assert refused.startswith(b"HTTP/1.1 503"), refused[:80]
    assert served.startswith(b"HTTP/1.1 200"), served[:80]


def test_the_cap_setting_reads_both_spellings_and_falls_back(hub_env):
    assert api._max_connections() == api.DEFAULT_MAX_CONNECTIONS
    assert api._server_limits()["limit_concurrency"] == api.DEFAULT_MAX_CONNECTIONS + 1
    hub_env.setenv("SEXTANT_SYNC_MAX_CONNECTIONS", "5")
    assert api._max_connections() == 5
    hub_env.setenv("ATLAS_SYNC_MAX_CONNECTIONS", "0")
    hub_env.delenv("SEXTANT_SYNC_MAX_CONNECTIONS")
    assert api._max_connections() == api.DEFAULT_MAX_CONNECTIONS
