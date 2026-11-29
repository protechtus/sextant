"""AG141 (SEX-053, MN99 F1): a client that stalls in the middle of a body no longer holds a hub request open for good.

Each wait for the next piece of a request body is bounded by ATLAS_SYNC_BODY_TIMEOUT (SEXTANT_SYNC_BODY_TIMEOUT too):
on expiry the hub answers 408, logs one warning line, and no route runs, so nothing of that request is written.
These tests call the hub in process (an ASGI call, and a real uvicorn server on a free loopback port reached with a
raw socket that sends half a body). Nothing here branches on the platform.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import socket
import threading

import pytest

from atlas_plus.sync import api, devices

OUTER = 20.0  # seconds a test waits for the hub at most; the hub's own limit in these tests is 0.5 s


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


def _push_body(rel: str, content: bytes) -> bytes:
    change = {"path": rel, "sha256": hashlib.sha256(content).hexdigest(), "base_sha256": None,
              "content_b64": base64.b64encode(content).decode("ascii")}
    return json.dumps({"changes": [change]}).encode("utf-8")


def _scope(path: str, token: str, length: int) -> dict:
    return {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
            "path": path, "raw_path": path.encode("ascii"), "query_string": b"", "root_path": "",
            "headers": [(b"host", b"127.0.0.1"), (b"content-type", b"application/json"),
                        (b"content-length", str(length).encode("ascii")),
                        (b"authorization", ("Bearer " + token).encode("ascii"))],
            "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8768)}


def _call(app, scope, pieces, then_hang=True):
    """Run one ASGI request: `pieces` arrive in order, then receive() never returns (a stalled client)."""
    sent: list = []

    async def go():
        queue = list(pieces)

        async def receive():
            if queue:
                return queue.pop(0)
            if then_hang:
                await asyncio.Event().wait()
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        await asyncio.wait_for(app(scope, receive, send), timeout=OUTER)

    asyncio.run(go())
    return sent


def _status(sent):
    starts = [m for m in sent if m["type"] == "http.response.start"]
    return starts[0]["status"] if starts else None


@pytest.mark.parametrize("spelling", ["ATLAS_SYNC_BODY_TIMEOUT", "SEXTANT_SYNC_BODY_TIMEOUT"])
def test_stalled_push_body_gets_408_logged_and_nothing_written(hub, monkeypatch, caplog, spelling):
    token, corpus = hub
    monkeypatch.setenv(spelling, "0.5")
    body = _push_body("projects/stalled.md", b"never complete")
    half = {"type": "http.request", "body": body[: len(body) // 2], "more_body": True}
    with caplog.at_level(logging.WARNING, logger="atlas_plus.sync.api"):
        sent = _call(api.create_app(), _scope("/sync/v1/push", token, len(body)), [half])
    assert _status(sent) == 408
    lines = [r.getMessage() for r in caplog.records if r.name == "atlas_plus.sync.api"]
    # the line names the setting the way this user spelled it (guardrail G28, sweep 42)
    assert any("408" in ln and "/sync/v1/push" in ln and spelling in ln for ln in lines), lines
    assert not (corpus / "projects" / "stalled.md").exists()
    assert not list(corpus.rglob("stalled*"))  # no quarantine copy, no version copy, no partial file


def test_stalled_checkin_body_gets_408_too(hub, monkeypatch):
    token, _ = hub
    monkeypatch.setenv("ATLAS_SYNC_BODY_TIMEOUT", "0.5")
    sent = _call(api.create_app(), _scope("/sync/v1/checkin", token, 100),
                 [{"type": "http.request", "body": b'{"a":', "more_body": True}])
    assert _status(sent) == 408


def test_body_in_pieces_still_applies(hub, monkeypatch):
    token, corpus = hub
    monkeypatch.setenv("ATLAS_SYNC_BODY_TIMEOUT", "0.5")
    body = _push_body("projects/whole.md", b"all of it")
    cut = len(body) // 3
    pieces = [{"type": "http.request", "body": body[:cut], "more_body": True},
              {"type": "http.request", "body": body[cut: 2 * cut], "more_body": True},
              {"type": "http.request", "body": body[2 * cut:], "more_body": False}]
    sent = _call(api.create_app(), _scope("/sync/v1/push", token, len(body)), pieces, then_hang=False)
    assert _status(sent) == 200
    answer = json.loads(b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body"))
    assert answer["results"][0]["result"] == "applied"
    assert (corpus / "projects" / "whole.md").read_bytes() == b"all of it"


def test_client_gone_mid_body_runs_no_route(hub, monkeypatch):
    token, corpus = hub
    monkeypatch.setenv("ATLAS_SYNC_BODY_TIMEOUT", "5")
    body = _push_body("projects/gone.md", b"half")
    sent = _call(api.create_app(), _scope("/sync/v1/push", token, len(body)),
                 [{"type": "http.request", "body": body[:10], "more_body": True}], then_hang=False)
    assert _status(sent) is None
    assert not (corpus / "projects" / "gone.md").exists()


def test_real_socket_that_stops_mid_body_is_answered_408(hub, monkeypatch):
    uvicorn = pytest.importorskip("uvicorn")
    token, corpus = hub
    monkeypatch.setenv("ATLAS_SYNC_BODY_TIMEOUT", "0.5")
    server = uvicorn.Server(uvicorn.Config(api.create_app(), host="127.0.0.1", port=0, log_level="warning",
                                           access_log=False, lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(400):
            if server.started:
                break
            threading.Event().wait(0.05)
        assert server.started, "the test hub did not start"
        port = server.servers[0].sockets[0].getsockname()[1]
        body = _push_body("projects/socket.md", b"x" * 4000)
        head = ("POST /sync/v1/push HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Type: application/json\r\n"
                "Content-Length: %d\r\nAuthorization: Bearer %s\r\n\r\n" % (port, len(body), token)).encode("ascii")
        with socket.create_connection(("127.0.0.1", port), timeout=OUTER) as s:
            s.sendall(head + body[: len(body) // 2])  # then the client goes quiet, the socket stays open
            reply = s.recv(4096)
        assert reply.startswith(b"HTTP/1.1 408"), reply[:80]
        assert not (corpus / "projects" / "socket.md").exists()
    finally:
        server.should_exit = True
        thread.join(OUTER)
