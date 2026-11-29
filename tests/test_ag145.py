"""AG145 (SEX-053): a peer that asks for a download and then stops READING no longer holds the hub for good.

The hub's answers leave in pieces; each piece, and the last unsent tail, waits for room under the idle limit
ATLAS_SYNC_BODY_TIMEOUT (SEXTANT_SYNC_BODY_TIMEOUT too), the same limit the upload side uses. When it runs out the
hub logs one warning line and cuts the connection (a reset: the unsent bytes are dropped, never queued). A slow
reader that keeps moving gets the whole answer. The tests run a real uvicorn server on a free loopback port and a
raw socket, plus one in-process ASGI call; nothing here branches on the platform (the reset is the same on Linux,
macOS and Windows: SO_LINGER 0 then close).
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import socket
import threading
import time

import pytest

from atlas_plus.sync import api, devices

OUTER = 20.0  # seconds a test waits at most; the hub's own limit in these tests is 0.5 to 2 s


@pytest.fixture
def hub(tmp_path, monkeypatch):
    corpus = tmp_path / "mem"
    (corpus / "projects").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(corpus))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    for name in ("ATLAS_SYNC_BODY_TIMEOUT", "SEXTANT_SYNC_BODY_TIMEOUT"):
        monkeypatch.setenv(name, "")  # recorded, so the teardown also removes a value adopt_one copied over
        monkeypatch.delenv(name)
    _, token = devices.pair("laptop")
    return token, corpus


class _Server:
    def __init__(self):
        uvicorn = pytest.importorskip("uvicorn")
        self.server = uvicorn.Server(uvicorn.Config(api.create_app(), host="127.0.0.1", port=0, log_level="warning",
                                                    access_log=False, lifespan="off"))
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


def _ask(port: int, token: str, rel: str, small_window: bool = True) -> socket.socket:
    s = socket.socket()
    if small_window:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)  # a small window, so the hub's side fills up
    s.settimeout(OUTER)
    s.connect(("127.0.0.1", port))
    s.sendall(("GET /sync/v1/file?path=%s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nAuthorization: Bearer %s\r\n\r\n"
               % (rel, port, token)).encode("ascii"))
    return s


def _drain(s: socket.socket) -> int:
    """Read until the hub ends the connection; the count of bytes that arrived."""
    got = 0
    try:
        while True:
            data = s.recv(65536)
            if not data:
                break
            got += len(data)
    except (ConnectionResetError, ConnectionAbortedError):
        pass
    return got


def _stall_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if "answer bytes, then nothing for" in r.getMessage()]


def _wait_for_line(caplog) -> list[str]:
    deadline = time.monotonic() + OUTER
    while time.monotonic() < deadline and not _stall_lines(caplog):
        threading.Event().wait(0.05)
    return _stall_lines(caplog)


@pytest.mark.parametrize("spelling", ["ATLAS_SYNC_BODY_TIMEOUT", "SEXTANT_SYNC_BODY_TIMEOUT"])
def test_reader_that_stops_is_cut_off_and_logged_once(hub, monkeypatch, caplog, spelling):
    token, corpus = hub
    content = b"line of text for the stall test\n" * 131072  # 4 MiB: far more than every buffer on the way
    (corpus / "projects" / "big.md").write_bytes(content)
    monkeypatch.setenv(spelling, "0.5")
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    with _Server() as port:
        s = _ask(port, token, "projects/big.md")
        try:
            assert s.recv(1024).startswith(b"HTTP/1.1 200")
            lines = _wait_for_line(caplog)  # the client reads nothing more while the hub waits
            assert len(lines) == 1, lines
            assert "GET /sync/v1/file to 127.0.0.1" in lines[0] and spelling in lines[0], lines[0]
            got = _drain(s)
        finally:
            s.close()
    assert got < len(content), "the hub kept the unsent bytes queued instead of cutting the connection"
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR], [r.getMessage() for r in caplog.records]


def test_slow_reader_that_keeps_moving_gets_the_whole_file(hub, monkeypatch, caplog):
    token, corpus = hub
    content = bytes(range(256)) * 4096  # 1 MiB
    (corpus / "projects" / "slow.md").write_bytes(content)
    monkeypatch.setenv("ATLAS_SYNC_BODY_TIMEOUT", "4")
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    with _Server() as port:
        # The system's default receive buffer: with a 4 KB one, macOS's own flow control stalled for longer than
        # the limit while this reader kept reading (CI, twice), which measures the runner and not the hub. The
        # hub's rule itself is pinned without a socket in tests/test_ag145_progress.py.
        s = _ask(port, token, "projects/slow.md", small_window=False)
        raw = b""
        try:
            while True:
                data = s.recv(16384)  # 16 KB every 50 ms: slow, but never still for the limit
                if not data:
                    break
                raw += data
                head, sep, body = raw.partition(b"\r\n\r\n")
                if sep and len(body) >= len(content):
                    break
                threading.Event().wait(0.05)
        finally:
            s.close()
    assert raw.startswith(b"HTTP/1.1 200")
    assert hashlib.sha256(raw.partition(b"\r\n\r\n")[2]).hexdigest() == hashlib.sha256(content).hexdigest()
    assert _stall_lines(caplog) == []


@pytest.mark.parametrize("route", ["/sync/v1/file", "/sync/v1/manifest"])
def test_send_that_never_returns_ends_the_request(hub, monkeypatch, caplog, route):
    """In process, with no transport to cut (another server): the request still ends and says why."""
    token, corpus = hub
    (corpus / "projects" / "a.md").write_bytes(b"# a\n" * 1000)
    monkeypatch.setenv("ATLAS_SYNC_BODY_TIMEOUT", "0.5")
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    app = api.create_app()
    query = b"path=projects/a.md" if route.endswith("file") else b""
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": route, "raw_path": route.encode("ascii"), "query_string": query, "root_path": "",
             "headers": [(b"host", b"127.0.0.1"), (b"authorization", ("Bearer " + token).encode("ascii"))],
             "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8768)}
    sent: list = []

    async def go():
        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)
            if message["type"] == "http.response.body" and message.get("body"):
                await asyncio.Event().wait()  # the reader never takes a byte of the body

        await asyncio.wait_for(app(scope, receive, send), timeout=OUTER)

    asyncio.run(go())
    assert sent[0]["type"] == "http.response.start" and sent[0]["status"] == 200
    lines = _stall_lines(caplog)
    assert len(lines) == 1 and ("GET %s to 127.0.0.1 read 0 of" % route) in lines[0], lines
