"""The hub's send-side deadline is an IDLE limit for every send call, not a limit on the call (sweep 43).

Public CI (macOS, Python 3.13) cut a reader that took 4 KB every 50 ms: one send call returns only when the
server's write buffer has drained below its low mark, and with a slow reader that took longer than the limit
while bytes left the whole time. These tests drive `api._send_deadline` in process with a transport whose write
buffer the test controls: no socket, no thread, and nothing that depends on how fast the machine is (the moving
case only has to END; the stopped case only has to be CUT).
"""
from __future__ import annotations

import asyncio
import logging

from atlas_plus.sync import api

LIMIT = 0.3   # the hub's idle limit in these tests, seconds
HOLD = 1.2    # how long one send call stays blocked: four times the limit


class _Transport:
    """A write buffer that shrinks steadily for as long as the reader is "moving"."""

    def __init__(self, loop, moving: bool) -> None:
        self.loop, self.moving, self.t0, self.aborted, self.held = loop, moving, loop.time(), False, False

    def get_write_buffer_size(self) -> int:
        if self.aborted or not self.held:
            return 0  # nothing queued outside the one held send
        if not self.moving:
            return 100_000
        return max(1, 100_000 - int((self.loop.time() - self.t0) * 10_000))  # never 0 while the send is held

    def get_extra_info(self, name, default=None):
        return default

    def abort(self) -> None:
        self.aborted = True


class _Cycle:
    """Stands in for the server's request cycle: `send` is a bound method, so `send.__self__.transport` exists."""

    def __init__(self, transport) -> None:
        self.transport, self.sent = transport, []

    async def send(self, message) -> None:
        self.sent.append(message)
        if message["type"] == "http.response.body" and message.get("body"):
            self.transport.held = True
            try:
                await asyncio.sleep(HOLD)  # blocked in the server's drain for longer than the limit
            finally:
                self.transport.held = False


def _run(monkeypatch, caplog, moving: bool):
    monkeypatch.setenv("ATLAS_SYNC_BODY_TIMEOUT", str(LIMIT))
    caplog.set_level(logging.WARNING, logger="atlas_plus.sync.api")
    scope = {"type": "http", "method": "GET", "path": "/sync/v1/file", "client": ("127.0.0.1", 50000)}

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"5")]})
        await send({"type": "http.response.body", "body": b"hello", "more_body": False})

    async def go():
        transport = _Transport(asyncio.get_running_loop(), moving)
        cycle = _Cycle(transport)

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        await asyncio.wait_for(api._send_deadline(app, scope, receive, cycle.send), timeout=20)
        return transport, cycle

    transport, cycle = asyncio.run(go())
    lines = [r.getMessage() for r in caplog.records if "then nothing for" in r.getMessage()]
    return transport, cycle, lines


def test_a_send_call_that_outlasts_the_limit_is_not_cut_while_the_buffer_shrinks(monkeypatch, caplog):
    transport, cycle, lines = _run(monkeypatch, caplog, moving=True)
    assert lines == [] and transport.aborted is False, lines
    bodies = [m for m in cycle.sent if m["type"] == "http.response.body"]
    assert bodies[0]["body"] == b"hello" and bodies[-1].get("more_body", False) is False  # the answer was finished


def test_a_send_call_is_cut_when_the_buffer_stands_still_for_the_limit(monkeypatch, caplog):
    transport, cycle, lines = _run(monkeypatch, caplog, moving=False)
    assert transport.aborted is True
    assert len(lines) == 1 and "read 0 of 5 answer bytes" in lines[0], lines
