"""MN99 (sweep 41): a sync on a bad connection says what happened and what to do.

A slow link used to read "the hub stopped answering (ReadTimeout) ... Start the hub", with the hub running,
and a dropped connection told the user to start a hub that was up. The real client runs against a local
HTTP server thread that answers the manifest and then holds the push without answering (a stalled link),
and against an httpx transport that drops the push. No real hub process, no sleeps.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import threading

import httpx
import pytest

from atlas_plus.sync import client as sc
from atlas_plus.sync import manifest

DEAD = "http://127.0.0.1:9"  # never contacted: the transport answers


@pytest.fixture(autouse=True)
def _sandbox(tmp_path, monkeypatch):
    for key in ("ATLAS_SYNC_HUB", "ATLAS_SYNC_DEVICE_TOKEN", "ATLAS_SYNC_SHARE", "ATLAS_SYNC_TIMEOUT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "ws"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    (tmp_path / "mem" / "notes").mkdir(parents=True)
    (tmp_path / "mem" / "notes" / "a.md").write_bytes(b"# a\n\nlocal fact\n")
    return tmp_path


def _manifest_body() -> bytes:
    return json.dumps({"files": {}, "generation": 1, "generation_mark": "m1",
                       "principal": {"name": "devA", "kind": "device", "scope": "rw", "prefixes": []}}).encode()


@pytest.fixture
def stalling_hub():
    """A hub that answers the manifest and then reads a push and never answers it (a stalled link)."""
    release = threading.Event()

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):  # quiet
            pass

        def do_GET(self):
            body = _manifest_body()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            release.wait(30)  # the client gives up long before; the fixture releases at teardown
            self.close_connection = True

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        release.set()
        srv.shutdown()
        srv.server_close()


def test_a_stalled_push_names_the_timeout_and_its_setting_not_a_stopped_hub(_sandbox, stalling_hub):
    with sc.SyncClient(stalling_hub, "tok-" + "mn99", timeout=0.5) as c:
        report = c.sync_once(_sandbox / "mem")
    assert len(report.errors) == 1, report.errors
    line = report.errors[0]
    assert "did not answer within 0.5 s" in line, line
    assert "ATLAS_SYNC_TIMEOUT" in line, line
    assert "stopped answering" not in line, line
    assert "can reach it" in line and " sync` again" in line, line
    assert "Start the hub" not in line, line


class DropHub(httpx.BaseTransport):
    """Answers the manifest, then drops the push the way a tunnel or a sleeping laptop does."""

    def __init__(self, dead):
        self.dead = dead

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/manifest"):
            return httpx.Response(200, content=_manifest_body(), headers={"Content-Type": "application/json"})
        if request.url.path.endswith("/push"):
            raise self.dead("[WinError 10054] An existing connection was forcibly closed", request=request)
        if request.url.path.endswith("/checkin"):
            return httpx.Response(200, json={"server_manifest_hash": manifest.files_hash({})})
        return httpx.Response(404)


@pytest.mark.parametrize("dead", [httpx.ReadError, httpx.RemoteProtocolError])
def test_a_dropped_push_says_check_the_hub_and_the_network(_sandbox, dead):
    with sc.SyncClient(DEAD, "tok-" + "mn99", transport=DropHub(dead)) as c:
        report = c.sync_once(_sandbox / "mem")
    assert len(report.errors) == 1, report.errors
    line = report.errors[0]
    assert "stopped answering" in line and "1 unknown" in line, line
    assert "Check that the hub is running" in line and "can reach it" in line, line
    assert "Start the hub" not in line, line


class SlowFirst(httpx.BaseTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)


def test_a_timeout_before_the_hub_answered_names_the_setting_too(_sandbox):
    """The sibling path: the very first request times out (nothing answered yet in this run)."""
    with sc.SyncClient(DEAD, "tok-" + "mn99", transport=SlowFirst(), timeout=7) as c:
        with pytest.raises(sc.SyncClientError) as info:
            c.sync_once(_sandbox / "mem")
    msg = str(info.value)
    assert "did not answer within 7 s" in msg and "ATLAS_SYNC_TIMEOUT" in msg, msg
