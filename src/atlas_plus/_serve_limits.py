"""What a peer can hold on a server this project starts: a deadline on every request head, a cap on connections.

Every listening server the product starts goes through `server_limits()` (guardrail G30; SEX-053, AG148, AG152).
A peer that opened a connection and sent half a request line, or one byte of a second request on a kept-alive
connection, was held for good with nothing in the log: uvicorn arms its keep-alive timer only after an answer and
cancels it on any byte, and a token is read only once the head is complete. So every head gets a TOTAL deadline
(not an idle one: a head is a few hundred bytes, and a peer that sends one byte now and then must not keep it
open), from the moment the connection opens or the first byte of a later request arrives, to the end of its
headers. A loopback-only server with a token gets it too: any local program can hold a socket.

The sync hub keeps its own two settings (`ATLAS_SYNC_HEADER_TIMEOUT`, `ATLAS_SYNC_MAX_CONNECTIONS`); the MCP HTTP
transport, the Brain, the dashboard and the capture proxies share `ATLAS_HTTP_HEADER_TIMEOUT` and
`ATLAS_HTTP_MAX_CONNECTIONS` (both spellings), because their defaults are the same for the same reason.

When the server library's internals are not the ones this module knows, one line is logged and the server runs
as before (no head deadline); nothing here ever stops a server from starting.
"""

from __future__ import annotations

import logging
import os

DEFAULT_HEADER_TIMEOUT_SECONDS = 30.0
# A household of devices, a few browser tabs or a few clients hold a handful of connections at a time.
DEFAULT_MAX_CONNECTIONS = 64

HTTP_HEADER_SETTING = "ATLAS_HTTP_HEADER_TIMEOUT"
HTTP_CAP_SETTING = "ATLAS_HTTP_MAX_CONNECTIONS"


def _spell(text: str) -> str:
    from atlas_plus import _envnames
    return _envnames.spell_text(text)


def header_timeout(setting: str = HTTP_HEADER_SETTING, default: float = DEFAULT_HEADER_TIMEOUT_SECONDS) -> float:
    """Seconds a request head may take, from `setting` (either spelling); a bad or non-positive value is the default."""
    from atlas_plus import _envnames
    _envnames.adopt_one(setting)
    raw = os.environ.get(setting, "").strip()
    try:
        value = float(raw) if raw else default
    except ValueError:
        return default
    return value if value > 0 else default


def max_connections(setting: str = HTTP_CAP_SETTING, default: int = DEFAULT_MAX_CONNECTIONS) -> int:
    """How many connections are served at once, from `setting` (either spelling); a bad value is the default."""
    from atlas_plus import _envnames
    _envnames.adopt_one(setting)
    raw = os.environ.get(setting, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        return default
    return value if value > 0 else default


def server_limits(who: str, *, header_setting: str = HTTP_HEADER_SETTING, cap_setting: str = HTTP_CAP_SETTING,
                  header_default: float = DEFAULT_HEADER_TIMEOUT_SECONDS, cap_default: int = DEFAULT_MAX_CONNECTIONS,
                  logger: str | None = None) -> dict:
    """The uvicorn.run options that bound what a peer can hold: `http=` (the head deadline) and `limit_concurrency=`."""
    proto = head_deadline_protocol(header_timeout(header_setting, header_default), who=who, setting=header_setting,
                                   logger=logger)
    # uvicorn counts the asking connection too, so N open connections are served and the next one gets 503.
    return {"http": proto, "limit_concurrency": max_connections(cap_setting, cap_default) + 1}


HTTP_BODY_SETTING = "ATLAS_HTTP_BODY_TIMEOUT"
DEFAULT_BODY_TIMEOUT_SECONDS = 60.0


class body_deadline:  # noqa: N801 - used as a function at the server start: uvicorn.run(body_deadline(app, who), ...)
    """ASGI wrapper: read a request body under an IDLE deadline (each piece), then hand the route the whole body.

    Without it a peer that sent a complete head and then stopped mid-body held the connection for good; with
    the connection cap, a few such peers could fill the cap and lock everyone out. The same mechanism as the
    hub's `_BodyDeadline` (AG145); the hub keeps its own wrapper and setting.
    """

    def __init__(self, app, who: str = "server", *, setting: str = HTTP_BODY_SETTING,
                 default: float = DEFAULT_BODY_TIMEOUT_SECONDS) -> None:
        self.app, self.who, self.setting, self.default = app, who, setting, default

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http" or scope.get("method") in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return
        import asyncio
        limit = header_timeout(self.setting, self.default)
        messages: list = []
        got = 0
        while True:
            try:
                message = await asyncio.wait_for(receive(), timeout=limit)
            except asyncio.TimeoutError:
                client = scope.get("client") or ("unknown", 0)
                logging.getLogger(__name__).warning(
                    _spell(f"{self.who}: %s %s from %s sent %d body bytes, then nothing for %g s; refusing with "
                           f"408 ({self.setting} sets the limit)"),
                    scope.get("method"), scope.get("path"), client[0], got, limit)
                answer = b'{"detail":"request body not received in time"}'
                await send({"type": "http.response.start", "status": 408,
                            "headers": [(b"content-type", b"application/json"), (b"connection", b"close"),
                                        (b"content-length", str(len(answer)).encode("ascii"))]})
                await send({"type": "http.response.body", "body": answer})
                return
            if message.get("type") == "http.disconnect":
                return  # the client went away mid-body: no route runs, nothing to answer
            messages.append(message)
            got += len(message.get("body", b""))
            if not message.get("more_body", False):
                break
        pending = iter(messages)

        async def replay():
            for message in pending:
                return message
            return await receive()

        await self.app(scope, replay, send)


def head_deadline_protocol(limit: float, *, who: str = "server", setting: str = HTTP_HEADER_SETTING,
                           logger: str | None = None):
    """The server's HTTP protocol class with a deadline on every unfinished request head, or "auto".

    Hooks only the asyncio.Protocol methods (connection_made, data_received, connection_lost) and reads
    the attributes uvicorn's httptools and h11 protocols both keep (transport, loop, cycle). When they are
    missing (another uvicorn), one line is logged and the server runs as before, with no head deadline.
    """
    log = logging.getLogger(logger or __name__)
    try:
        from uvicorn.protocols.http.httptools_impl import HttpToolsProtocol as base
    except ImportError:
        try:
            from uvicorn.protocols.http.h11_impl import H11Protocol as base
        except ImportError:
            base = None
    if base is None or not all(hasattr(base, n) for n in ("connection_made", "data_received", "connection_lost")):
        log.warning(_spell(f"{who}: this server's HTTP protocol is not one this program knows; running without "
                           f"the request head deadline ({setting} has no effect)"))
        return "auto"
    off = {"warned": False}

    def degrade(exc: Exception) -> None:
        if not off["warned"]:
            off["warned"] = True
            log.warning(_spell(f"{who}: the request head deadline is off (%s); {setting} has no effect"),
                        type(exc).__name__)

    expired_text = _spell(f"{who}: a connection from %s did not finish its request head within %g s; "
                          f"closing it ({setting} sets the limit)")

    class _HeadDeadline(base):
        _head_timer = None
        _head_cycle = None

        def _arm(self) -> None:
            self._head_cycle = self.cycle
            self._head_timer = self.loop.call_later(limit, self._head_expired)

        def _disarm(self) -> None:
            if self._head_timer is not None:
                self._head_timer.cancel()
                self._head_timer = None

        def _head_expired(self) -> None:
            self._head_timer = None
            if self.transport.is_closing():
                return
            peer = self.transport.get_extra_info("peername") or ("unknown", 0)
            log.warning(expired_text, peer[0], limit)
            self.transport.close()

        def connection_made(self, transport) -> None:
            super().connection_made(transport)
            if off["warned"]:
                return
            try:
                self._arm()
            except AttributeError as exc:
                degrade(exc)

        def data_received(self, data: bytes) -> None:
            if not off["warned"]:
                try:
                    if self._head_timer is None and (self.cycle is None or self.cycle.response_complete):
                        self._arm()  # the first byte of a later request on a kept-alive connection
                except AttributeError as exc:
                    degrade(exc)
            super().data_received(data)
            if self._head_timer is not None and getattr(self, "cycle", None) is not self._head_cycle:
                self._disarm()  # the head is complete: the server made a new request cycle

        def connection_lost(self, exc) -> None:
            self._disarm()
            super().connection_lost(exc)

    return _HeadDeadline
