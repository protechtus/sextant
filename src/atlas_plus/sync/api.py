"""Sextant Sync hub API. FastAPI, loopback bind, per-device bearer auth.

Protocol v1 (design doc section 7):
  GET  /sync/v1/health    liveness only, unauthenticated, no corpus info
  GET  /sync/v1/manifest  policy-filtered manifest for the caller
  GET  /sync/v1/file      one file's bytes + X-Sextant-Sha256
  POST /sync/v1/push      batch changeset with base-hash preconditions
  POST /sync/v1/checkin   device heartbeat

Security posture mirrors the Brain server: bind 127.0.0.1 by default and
put remote exposure behind the operator's ingress (tunnel, Tailscale,
reverse proxy). There is no shared server token: every caller is a paired
device or peer with its own revocable credential, so an empty registry
means every request is 401 and serving is safe by construction.
"""

from __future__ import annotations

from atlas_plus._next_step import doc as _doc  # a doc a pip install can open (AG140)
from atlas_plus._envnames import spell_text as _spell  # settings named in the user's spelling (AG142)
import hashlib
import base64
import binascii
import logging
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from atlas_plus import paths as atlas_paths
from atlas_plus.auth import AuthFailureLog, bearer_token
from atlas_plus.sync import PROTOCOL_VERSION, apply, devices, manifest, policy, store

DEFAULT_PORT = 8768  # registered in deploy/ports.md
MAX_PUSH_CHANGES = 500
MAX_FILE_BYTES = 20 * 1024 * 1024  # corpus files are markdown; 20 MB is generous


def _corpus_root() -> Path:
    return atlas_paths.memory_root()


# Manifest cache: hashing every corpus file per request is the API's only
# expensive operation, and check-ins are periodic heartbeats. A few seconds
# of staleness is harmless -- push preconditions are re-verified per file
# against the disk at apply time -- so /manifest and /checkin share one
# short-TTL unfiltered build, filtered per principal on the way out. Pushes
# invalidate immediately.
DEFAULT_MANIFEST_CACHE_TTL_SECONDS = 10.0
_MANIFEST_CACHE: dict = {"path": None, "expires": 0.0, "manifest": None}


def _manifest_ttl() -> float:
    # Read at call time so operators (and tests) can tune or disable via env.
    raw = os.environ.get("ATLAS_SYNC_MANIFEST_TTL", "").strip()
    try:
        return float(raw) if raw else DEFAULT_MANIFEST_CACHE_TTL_SECONDS
    except ValueError:
        return DEFAULT_MANIFEST_CACHE_TTL_SECONDS


def _cached_full_manifest(root: Path) -> dict:
    import time

    now = time.monotonic()
    if (
        _MANIFEST_CACHE["manifest"] is not None
        and _MANIFEST_CACHE["path"] == str(root)
        and now < _MANIFEST_CACHE["expires"]
    ):
        return _MANIFEST_CACHE["manifest"]
    built = manifest.build_manifest(root)
    try:
        store.observe_corpus(str(built.get("manifest_hash") or ""))  # a hub-local write is a new count too (MN77)
    except OSError:
        pass
    try:
        built["older"] = store.observe_files(built["files"])  # older content came back: a restore of the corpus alone (SEX-017)
    except (OSError, ValueError, TypeError):
        built["older"] = {}
    _MANIFEST_CACHE.update(
        path=str(root), expires=now + _manifest_ttl(), manifest=built
    )
    return built


# A client that stops sending in the middle of a body (laptop asleep, NAT entry gone, no FIN) held a
# hub request open for good, with nothing in the log (SEX-053, MN99 F1). Every body is read whole
# before any route runs; each wait for the next piece is bounded by ATLAS_SYNC_BODY_TIMEOUT.
DEFAULT_BODY_TIMEOUT_SECONDS = 300.0


def _body_timeout() -> float:
    from atlas_plus import _envnames
    _envnames.adopt_one("ATLAS_SYNC_BODY_TIMEOUT")  # SEXTANT_SYNC_BODY_TIMEOUT set after import counts too
    raw = os.environ.get("ATLAS_SYNC_BODY_TIMEOUT", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_BODY_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_BODY_TIMEOUT_SECONDS
    return value if value > 0 else DEFAULT_BODY_TIMEOUT_SECONDS


class _BodyDeadline:
    """ASGI wrapper: read the request body under the deadline, then hand the route the whole body."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http" or scope.get("method") in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return
        import asyncio
        import logging as _logging
        limit = _body_timeout()
        messages: list = []
        got = 0
        while True:
            try:
                message = await asyncio.wait_for(receive(), timeout=limit)
            except asyncio.TimeoutError:
                client = scope.get("client") or ("unknown", 0)
                _logging.getLogger("atlas_plus.sync.api").warning(
                    _spell("sync hub: %s %s from %s sent %d body bytes, then nothing for %g s; refusing with 408, "
                           "nothing written (ATLAS_SYNC_BODY_TIMEOUT sets the limit)"),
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


# The other direction (SEX-053, AG145): a peer that asks for a download (a file, the manifest) and then
# stops READING held the connection and every unsent byte of the answer (a whole file, up to
# MAX_FILE_BYTES) for good, with nothing in the log. The answer now leaves in pieces; each piece waits
# for room under the same idle limit, and so does the last unsent tail. When the limit runs out the
# connection is cut (the server's transport, when the server hands one over), one line is logged.
_SEND_PIECE = 64 * 1024


async def _flushed(transport, limit: float) -> bool:
    """Wait until the transport has handed every byte to the system; False when nothing moved for `limit`."""
    import asyncio
    loop = asyncio.get_running_loop()
    last, since = transport.get_write_buffer_size(), loop.time()
    while True:
        size = transport.get_write_buffer_size()  # 0 again once the connection is lost
        if size == 0:
            return True
        if size < last:
            last, since = size, loop.time()
        elif loop.time() - since >= limit:
            return False
        await asyncio.sleep(min(0.05, limit / 10))


def _drop_unsent(transport) -> None:
    """Make the close a reset: the system must not keep the unsent bytes queued behind a FIN for a reader that is gone."""
    import socket
    import struct
    sock = transport.get_extra_info("socket")
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("HH" if os.name == "nt" else "ii", 1, 0))  # struct linger
    except (AttributeError, OSError, ValueError):
        pass  # no socket (a test transport) or already closed: abort() alone


async def _send_deadline(app, scope, receive, send) -> None:
    if scope.get("type") != "http":
        await app(scope, receive, send)
        return
    import asyncio
    import logging as _logging
    limit = _body_timeout()
    transport = getattr(getattr(send, "__self__", None), "transport", None)  # uvicorn's request cycle
    state = {"total": "?", "sent": 0, "stalled": False}

    async def stalled() -> None:
        state["stalled"] = True
        client = scope.get("client") or ("unknown", 0)
        _logging.getLogger("atlas_plus.sync.api").warning(
            _spell("sync hub: %s %s to %s read %d of %s answer bytes, then nothing for %g s; closing the "
                   "connection (ATLAS_SYNC_BODY_TIMEOUT sets the limit)"),
            scope.get("method"), scope.get("path"), client[0], state["sent"], state["total"], limit)
        if transport is not None:
            _drop_unsent(transport)
            transport.abort()  # close() would wait for the unsent bytes for good
        await asyncio.sleep(0)  # the server sees the connection gone before the route returns

    async def timed(message) -> bool:
        # One send call returns only when the server's write buffer has drained below its low mark, so with a
        # slow reader it can outlast the limit while bytes leave the whole time (a macOS runner cut a reader
        # that took 4 KB every 50 ms). With a transport, the clock restarts whenever the buffer shrank.
        loop = asyncio.get_running_loop()
        task = asyncio.ensure_future(send(message))
        last, since = None, loop.time()
        step = limit if transport is None else min(0.05, limit / 10)
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=step)
                if done:
                    task.result()  # an error of the send itself goes up as before
                    return True
                if transport is not None:
                    size = transport.get_write_buffer_size()
                    if last is not None and size < last:
                        since = loop.time()  # the reader took bytes inside the limit: slow, not stopped
                    last = size
                if transport is None or loop.time() - since >= limit:
                    break
        finally:
            if not task.done():
                task.cancel()
        await stalled()
        return False

    async def guarded(message) -> None:
        if state["stalled"]:
            return
        if message.get("type") != "http.response.body":
            for name, value in message.get("headers", []) or []:
                if bytes(name).lower() == b"content-length":
                    try:
                        state["total"] = int(bytes(value))  # int() reads ASCII digits from bytes
                    except ValueError:
                        pass
            await timed(message)
            return
        body = bytes(message.get("body", b""))
        for start in range(0, len(body), _SEND_PIECE):
            piece = body[start:start + _SEND_PIECE]
            if not await timed({"type": "http.response.body", "body": piece, "more_body": True}):
                return
            state["sent"] += len(piece)
        if message.get("more_body", False):
            return
        if not await timed({"type": "http.response.body", "body": b"", "more_body": False}):
            return
        if transport is not None and not await _flushed(transport, limit):
            await stalled()

    await app(scope, receive, guarded)


class _HubApp(FastAPI):
    """The hub's app: every answer leaves under the send-side idle limit (`_send_deadline`)."""

    async def __call__(self, scope, receive, send) -> None:
        await _send_deadline(super().__call__, scope, receive, send)


# The request HEAD (SEX-053, AG147 F6): a peer that opened a connection and sent half a request line, or
# one byte of a second request on a kept-alive connection, was held for good with nothing in the log; the
# server arms its keep-alive timer only after an answer and cancels it on any byte, and the token is read
# only once the head is complete. Every head now has a TOTAL deadline (not an idle one: a head is a few
# hundred bytes, and a peer that sends one byte now and then must not keep it open), from the moment the
# connection opens or the first byte of a later request arrives, to the end of its headers.
DEFAULT_HEADER_TIMEOUT_SECONDS = 30.0


def _header_timeout() -> float:
    from atlas_plus import _envnames
    _envnames.adopt_one("ATLAS_SYNC_HEADER_TIMEOUT")
    raw = os.environ.get("ATLAS_SYNC_HEADER_TIMEOUT", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_HEADER_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_HEADER_TIMEOUT_SECONDS
    return value if value > 0 else DEFAULT_HEADER_TIMEOUT_SECONDS


# How many connections the hub holds at once (SEX-053, AG148). Without a cap anyone who can reach the port
# could open sockets until the process ran out of them. A household of devices holds a few at a time.
DEFAULT_MAX_CONNECTIONS = 64


def _max_connections() -> int:
    from atlas_plus import _envnames
    _envnames.adopt_one("ATLAS_SYNC_MAX_CONNECTIONS")
    raw = os.environ.get("ATLAS_SYNC_MAX_CONNECTIONS", "").strip()
    try:
        value = int(raw) if raw else DEFAULT_MAX_CONNECTIONS
    except ValueError:
        return DEFAULT_MAX_CONNECTIONS
    return value if value > 0 else DEFAULT_MAX_CONNECTIONS


def _server_limits() -> dict:
    """The uvicorn options that bound what a peer can hold: the head deadline and the connection cap."""
    # uvicorn counts the asking connection too, so N open connections are served and the next one gets 503.
    cap = _max_connections()
    _install_cap_log(cap)
    return {"http": _head_deadline_protocol(_header_timeout()), "limit_concurrency": cap + 1}


class _CapLog(logging.Filter):
    """uvicorn logs "Exceeded concurrency limit." for each connection past the cap, naming no setting (MN103 F2).
    The 503 stays the server's own. This filter turns that line into one that names the setting and its value,
    at most once a minute; the lines in between are counted and dropped."""

    TEXT = "Exceeded concurrency limit."
    EVERY_S = 60.0

    def __init__(self, cap: int, clock=None) -> None:
        import time as _time

        super().__init__()
        self.cap, self.clock, self.last, self.quiet = cap, clock or _time.monotonic, None, 0

    def filter(self, record) -> bool:
        try:
            if record.getMessage() != self.TEXT:
                return True
        except Exception:  # noqa: BLE001 - a record that cannot be formatted is not ours
            return True
        now = self.clock()
        if self.last is not None and now - self.last < self.EVERY_S:
            self.quiet += 1
            return False
        held = "1 connection" if self.cap == 1 else f"{self.cap} connections"
        line = _spell(f"sync hub: a connection was turned away with HTTP 503: the hub already holds {held}. "
                      "ATLAS_SYNC_MAX_CONNECTIONS sets the limit.")
        if self.quiet:
            line += f" {self.quiet} more were turned away since the last line."
        record.msg, record.args = line, ()
        self.last, self.quiet = now, 0
        return True


def _install_cap_log(cap: int, clock=None) -> "_CapLog":
    """Put one _CapLog on the server's error logger (a second hub build in one process replaces it)."""
    import logging as _logging

    log = _logging.getLogger("uvicorn.error")
    for old in [f for f in log.filters if type(f).__name__ == "_CapLog"]:
        log.removeFilter(old)
    cap_log = _CapLog(cap, clock)
    log.addFilter(cap_log)
    return cap_log


def _head_deadline_protocol(limit: float):
    """The server's HTTP protocol class with a deadline on every unfinished request head, or "auto".

    Hooks only the asyncio.Protocol methods (connection_made, data_received, connection_lost) and reads
    the attributes uvicorn's httptools and h11 protocols both keep (transport, loop, cycle). When they are
    missing (another uvicorn), one line is logged and the server runs as before, with no head deadline.
    """
    import logging as _logging
    log = _logging.getLogger("atlas_plus.sync.api")
    try:
        from uvicorn.protocols.http.httptools_impl import HttpToolsProtocol as base
    except ImportError:
        try:
            from uvicorn.protocols.http.h11_impl import H11Protocol as base
        except ImportError:
            base = None
    if base is None or not all(hasattr(base, n) for n in ("connection_made", "data_received", "connection_lost")):
        log.warning(_spell("sync hub: this server's HTTP protocol is not one the hub knows; running without "
                           "the request head deadline (ATLAS_SYNC_HEADER_TIMEOUT has no effect)"))
        return "auto"
    off = {"warned": False}

    def degrade(exc: Exception) -> None:
        if not off["warned"]:
            off["warned"] = True
            log.warning(_spell("sync hub: the request head deadline is off (%s); ATLAS_SYNC_HEADER_TIMEOUT has "
                               "no effect"), type(exc).__name__)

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
            log.warning(_spell("sync hub: a connection from %s did not finish its request head within %g s; "
                               "closing it (ATLAS_SYNC_HEADER_TIMEOUT sets the limit)"), peer[0], limit)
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


def _invalidate_manifest_cache() -> None:
    _MANIFEST_CACHE.update(path=None, expires=0.0, manifest=None)


def _manifest_for(root: Path, principal) -> dict:
    full = _cached_full_manifest(root)
    files = policy.filter_manifest(full["files"], principal)
    return {
        "generated_utc": full["generated_utc"],
        "manifest_hash": manifest.files_hash(files),
        "files": files,
        "older": policy.filter_manifest(full.get("older") or {}, principal),
    }


# Failed-auth accounting (wave-2 2026-11-09, SEC-04): the hub audited every bad token but
# never slowed the source down. Same primitive and policy as the dashboard: counted per
# real source, loopback without a forwarded source is never locked out.
AUTH_FAILURES = AuthFailureLog()
_LOOPBACK = ("127.0.0.1", "::1", "localhost")


def _sync_trusted():
    import os as _os
    from atlas_plus.auth import trusted_peer_matcher
    return trusted_peer_matcher(_os.environ.get("ATLAS_SYNC_TRUSTED_PEERS") or _os.environ.get("ATLAS_MCP_TRUSTED_PEERS", ""))


_LOCK_WARNED: dict[str, float] = {}


def _source_ips(request: Request) -> tuple[str, str]:
    from atlas_plus.auth import forwarded_ip
    peer = request.client.host if request.client else ""
    return peer, forwarded_ip(request.headers, peer, trusted=_sync_trusted())  # a listed proxy names the real device (AG47: one bad client behind compose locked every device)


async def _require_principal(request: Request) -> devices.Device:
    peer_ip, fwd_ip = _source_ips(request)
    _peer_flood = bool(fwd_ip) and peer_ip not in _LOOPBACK and AUTH_FAILURES.failures_via_peer(peer_ip) >= 10 * AUTH_FAILURES.max_failures_per_window  # a listed proxy whose clients rotate names (MN37: 220 guesses, never a 429)
    if ((fwd_ip or peer_ip not in _LOOPBACK) and AUTH_FAILURES.is_rate_limited(fwd_ip or peer_ip)) or _peer_flood:
        import logging as _logging
        import time as _time
        _src = fwd_ip or peer_ip
        # one line per locked CLIENT per window, at most five per peer, then one summary line per peer (AG65: behind one proxy only
        # the first locked client was named, the dashboard's rule since AG59)
        _now = _time.time()
        _win = AUTH_FAILURES.window_seconds
        if _now - _LOCK_WARNED.get(_src, 0.0) > _win:
            _LOCK_WARNED[_src] = _now
            _pk = f"peer:{peer_ip}"
            _named = _LOCK_WARNED.get(_pk, 0)
            if _now - _LOCK_WARNED.get(_pk + ":t", 0.0) > _win:
                _named = 0
                _LOCK_WARNED[_pk + ":t"] = _now
            if _named < 5:
                _LOCK_WARNED[_pk] = _named + 1
                _logging.getLogger("atlas_plus.sync.api").warning("sync hub: %s is locked out after repeated auth failures%s; refusing with 429", _src, f" (via {peer_ip})" if fwd_ip else "")
            elif _named == 5:
                _LOCK_WARNED[_pk] = _named + 1
                _logging.getLogger("atlas_plus.sync.api").warning("sync hub: more than 5 clients via %s are locked out this window; the rest are not named", peer_ip)
            if len(_LOCK_WARNED) > 512:
                _LOCK_WARNED.pop(next(iter(_LOCK_WARNED)))  # the hub left no trace (AG44)
        raise HTTPException(
            status_code=429, detail="too many failed authentication attempts",
            headers={"Retry-After": str(int(AUTH_FAILURES.window_seconds))},
        )
    token = bearer_token(request.headers.get("authorization", ""))
    device = devices.authenticate(token)
    if device is None:
        store.audit(
            "auth_failure",
            client=((lambda p, f: f or p)(*_source_ips(request)) if request.client else "unknown"),  # the forwarded device, not the proxy (MN41)
            path=request.url.path,
        )
        AUTH_FAILURES.record(path=request.url.path, client_ip=peer_ip, cf_ip=fwd_ip,
                             reason="bad_key" if token else "missing_key")
        raise HTTPException(status_code=401, detail="unauthorized")
    return device


def _split_host(value: str) -> tuple[str, str]:
    """`name[:port]` / `[v6][:port]` / bare v6 -> (lowercased name without brackets, port or "")."""
    h = (value or "").strip().lower()
    if h.startswith("["):
        name, _, rest = h[1:].partition("]")
        return name, rest.lstrip(":")
    if h.count(":") == 1:
        name, _, port = h.partition(":")
        return name, port
    return h, ""


def host_allowed(host_header: str, bind_host: str | None = None) -> bool:
    """The MCP server's Host rule, for the hub's unauthenticated routes (MN86, sweep 25).

    Loopback names always pass. ATLAS_SYNC_ALLOWED_HOSTS (comma-separated; an entry without a
    port matches any port) adds the public name a proxy or tunnel forwards. A bind beyond loopback
    with no list turns the check off, as on the MCP server. A DNS-rebinding page could otherwise
    read `/health` from any name that resolves to this machine.
    """
    bind = (bind_host if bind_host is not None else os.environ.get("ATLAS_SYNC_HOST", "127.0.0.1")).strip() or "127.0.0.1"
    extra = [_split_host(e) for e in os.environ.get("ATLAS_SYNC_ALLOWED_HOSTS", "").split(",") if e.strip()]
    if bind not in _LOOPBACK and not extra:
        return True
    name, port = _split_host(host_header)
    if name in _LOOPBACK:
        return True
    return any(name == en and (not ep or ep == "*" or ep == port) for en, ep in extra)


def create_app(bind_host: str | None = None) -> FastAPI:
    _invalidate_manifest_cache()  # fresh app, fresh view (also isolates tests)
    app = _HubApp(title="Sextant Sync", docs_url=None, redoc_url=None, openapi_url=None)

    def _health_answer(request: Request):
        if not host_allowed(request.headers.get("host", ""), bind_host):
            from fastapi.responses import JSONResponse
            return JSONResponse(
                {"detail": _spell("Invalid Host header. Behind a proxy or tunnel, start the hub with "
                                  f"ATLAS_SYNC_ALLOWED_HOSTS=<the public name> ({_doc('CONFIGURATION.md')}).")},
                status_code=421)
        return {"status": "ok", "role": "hub", "protocol": PROTOCOL_VERSION}

    @app.get("/sync/v1/health")
    async def health(request: Request):
        return _health_answer(request)

    @app.get("/health")
    async def health_alias(request: Request):
        """The same liveness answer at the path every other service uses (doctor, monitors)."""
        return _health_answer(request)

    @app.get("/sync/v1/manifest")
    async def get_manifest(device: devices.Device = Depends(_require_principal), since: int | None = None) -> dict:
        principal = device.principal()
        result = dict(_manifest_for(_corpus_root(), principal))
        # {path: [newer sha256, ...]}: the hub holds content OLDER than it held before (SEX-017)
        result["hub_older"] = result.pop("older", {})
        # The caller learns HOW this hub pairs it. A spoke uses this only to be MORE
        # restrictive (a peer with no local share list refuses to push); local consent
        # is never inferred from it (wave-2 2026-11-09, R2-01).
        result["principal"] = {
            "name": principal.name, "kind": principal.kind,
            "scope": principal.scope, "prefixes": list(principal.prefixes),
        }
        result["limits"] = {"max_file_bytes": MAX_FILE_BYTES, "max_push_changes": MAX_PUSH_CHANGES}  # a device skips a file the hub would refuse (AG88)
        result["generation"] = store.hub_generation()  # devices notice a hub restored from an older backup (MN71)
        result["generation_mark"] = store.generation_mark(result["generation"])  # ...even after it caught up again (AG79)
        if since is not None:
            result["since_mark"] = store.generation_mark(since)
        store.audit("manifest", device=device.name, files=len(result["files"]))
        return result

    @app.get("/sync/v1/file")
    async def get_file(
        path: str, device: devices.Device = Depends(_require_principal)
    ) -> Response:
        principal = device.principal()
        target, reason = policy.resolved_target(_corpus_root(), path, principal, "read")
        if reason is not None or target is None:
            store.audit("file_denied", device=device.name, path=path, reason=reason)
            raise HTTPException(status_code=403, detail=reason or "invalid path")
        if not target.is_file():
            raise HTTPException(status_code=404, detail="not found")
        try:
            content = target.read_bytes()
        except OSError:
            # A file can be listed in the manifest yet unreadable by pull
            # time (permissions changed, exclusive lock; the digest cache
            # may also have skipped re-reading it). Clean per-file 409
            # beats an unhandled 500 mid-sync (expert pass 2026-10-05,
            # finding 6 -- the client skips and retries next cycle).
            store.audit("file_unreadable", device=device.name, path=path)
            raise HTTPException(status_code=409, detail="file unreadable on hub")
        sha = apply.current_sha256(_corpus_root(), path) or ""
        store.audit("file_served", device=device.name, path=path)
        return Response(
            content=content,
            media_type="application/octet-stream",
            headers={"X-Sextant-Sha256": sha},
        )

    @app.post("/sync/v1/push")
    async def push(
        body: dict, device: devices.Device = Depends(_require_principal)
    ) -> dict:
        principal = device.principal()
        if principal.scope != "rw":
            raise HTTPException(status_code=403, detail="read-only principal")
        changes = body.get("changes")
        if not isinstance(changes, list) or not changes:
            raise HTTPException(status_code=400, detail="changes must be a non-empty list")
        if len(changes) > MAX_PUSH_CHANGES:
            raise HTTPException(
                status_code=400, detail=f"too many changes (max {MAX_PUSH_CHANGES})"
            )
        root = _corpus_root()
        results = []
        written: dict = {}
        for change in changes:
            rel = str(change.get("path", ""))
            outcome: dict = {"path": rel}
            try:
                raw = base64.b64decode(change.get("content_b64", ""), validate=True)
            except (binascii.Error, ValueError):
                outcome["result"] = "error"
                outcome["detail"] = "content_b64 is not valid base64"
                results.append(outcome)
                continue
            if len(raw) > MAX_FILE_BYTES:
                outcome["result"] = "error"
                # the limit is named: "file too large" left the operator guessing, every sync (AG88)
                outcome["detail"] = (f"file too large ({len(raw):,} bytes; this hub accepts at most "
                                     + (f"{MAX_FILE_BYTES // 1048576} MB" if MAX_FILE_BYTES >= 1048576 else f"{MAX_FILE_BYTES:,} bytes") + " per file)")
                store.audit("push_error", device=device.name, path=rel, reason="too_large")
                results.append(outcome)
                continue
            announced = change.get("sha256")
            base_sha = change.get("base_sha256")  # None = sender believes file is new
            try:
                if device.kind == "peer":
                    reason = policy.deny_reason(rel, principal, "write", hub=True)
                    if reason is not None:
                        raise apply.SyncPolicyError(reason)
                    landed = apply.inbox(root, device.name, rel, raw, announced)
                    outcome["result"] = "inbox"
                    outcome["landed"] = landed.relative_to(root).as_posix()
                else:
                    # LOAD-BEARING ordering: no `await` between this hash check
                    # and apply_change below -- single asyncio worker means no
                    # interleaving. Adding an await here reintroduces the
                    # conflict race the quarantine guarantee depends on.
                    # Policy BEFORE the hash check: a denied path must come back "denied", never
                    # "conflict", and must never park attacker bytes in the quarantine (W1, 2026-11-09).
                    reason = policy.deny_reason(rel, principal, "write", hub=True)
                    if reason is not None:
                        raise apply.SyncPolicyError(reason)
                    current = apply.current_sha256(root, rel)
                    if current is not None and current == hashlib.sha256(raw).hexdigest():
                        outcome["result"] = "applied"  # the hub already holds these bytes: two overlapping syncs made 150 fake conflicts (MN65)
                        written[rel] = current  # a device chose these bytes: newest now (SEX-017)
                    elif current is not None and current != base_sha:
                        parked = apply.quarantine(
                            root, rel, raw,
                            reason=f"push conflict from {device.name}: base "
                            f"{str(base_sha)[:12]} != current {current[:12]}",
                        )
                        outcome["result"] = "conflict"
                        outcome["quarantined"] = parked.relative_to(root).as_posix()
                    else:
                        apply.apply_change(root, rel, raw, announced, principal)
                        outcome["result"] = "applied"
                        written[rel] = hashlib.sha256(raw).hexdigest()  # a pushed revert is new content, not a restore (SEX-017)
            except apply.SyncPolicyError as exc:
                outcome["result"] = "denied"
                outcome["detail"] = str(exc)
            except apply.SyncIntegrityError as exc:
                outcome["result"] = "error"
                outcome["detail"] = str(exc)
            except Exception as exc:  # noqa: BLE001 - one bad change never 500s the batch (round C, F6)
                outcome["result"] = "error"
                outcome["detail"] = "the hub could not apply this change; the hub's audit log names the cause"
                store.audit("push_exception", device=device.name, path=rel, error=repr(exc)[:200])
            store.audit(
                "push_" + outcome["result"], device=device.name, path=rel
            )
            results.append(outcome)
        _invalidate_manifest_cache()  # the corpus just changed
        if written:
            store.record_written(written)
        if any(r.get("result") == "applied" for r in results):
            store.bump_hub_generation()
        _g = store.hub_generation()
        return {"results": results, "generation": _g, "generation_mark": store.generation_mark(_g)}  # the device records the exact number

    @app.post("/sync/v1/checkin")
    async def checkin(
        body: dict, device: devices.Device = Depends(_require_principal)
    ) -> dict:
        entry = store.record_checkin(device.device_id, body if isinstance(body, dict) else {})
        server_manifest = _manifest_for(_corpus_root(), device.principal())
        store.audit("checkin", device=device.name)
        return {
            "acknowledged": True,
            "received_utc": entry["received_utc"],
            "server_manifest_hash": server_manifest["manifest_hash"],
        }

    app.add_middleware(_BodyDeadline)  # a stalled upload is cut off and logged (SEX-053)
    return app


def main() -> None:
    """Entry point for `atlas-sync serve` (also callable directly)."""
    import argparse

    import uvicorn

    from atlas_plus import _next_step  # usage errors name --help (LES-054)
    parser = _next_step.ArgumentParser(description="Sextant Sync hub server")
    parser.add_argument("--host", default=os.environ.get("ATLAS_SYNC_HOST", "127.0.0.1"))
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("ATLAS_SYNC_PORT", DEFAULT_PORT))
    )
    args = parser.parse_args()
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        active = [d for d in devices.load_devices() if not d.revoked]
        if not active:
            raise SystemExit(
                "refusing to bind a non-loopback host with an empty device registry; "
                "pair a device first (atlas-sync pair <name>)"
            )
    # Single-worker only: the manifest cache + auth audit state are in-process.
    import os as _os
    import socket as _socket
    try:
        with _socket.socket(_socket.AF_INET6 if ":" in args.host else _socket.AF_INET) as _s:
            if _os.name != "nt":
                _s.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
            elif hasattr(_socket, "SO_EXCLUSIVEADDRUSE"):
                _s.setsockopt(_socket.SOL_SOCKET, _socket.SO_EXCLUSIVEADDRUSE, 1)  # a listener on 0.0.0.0 was missed (MN65)
            _s.bind((args.host, args.port))
    except OSError:
        print(f"Port {args.port} is already in use on {args.host}: another hub, or another program. "
              + _spell("Set ATLAS_SYNC_PORT to a free port."), file=__import__('sys').stderr)  # the raw uvicorn bind error named nothing (AG71)
        raise SystemExit(3)
    # uvicorn logs at warning, so nothing said the hub was up; flushed, so an output redirected to a
    # file shows it at once (MN92 F8)
    _shown = f"[{args.host}]" if ":" in args.host else args.host
    print(f"sync hub listening on http://{_shown}:{args.port} (stop it with Ctrl+C)", flush=True)
    uvicorn.run(create_app(bind_host=args.host), host=args.host, port=args.port,
                **_server_limits(),  # an unfinished request head is cut; open connections are capped (AG148)
                log_level=_os.environ.get("ATLAS_SYNC_LOG_LEVEL", "warning").lower(), access_log=False, proxy_headers=False)  # every request incl. file paths was logged at INFO (MN35)


if __name__ == "__main__":
    main()
