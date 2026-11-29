"""AG148 F3 (sweep 43): what `sextant sync` says when the hub is at its connection cap.

The hub's server answers a connection past the cap with 503 and "connection: close". The client printed
"sync refused: manifest: HTTP 503: Service Unavailable". A loopback socket plays that answer byte for byte; the
message must say the hub is busy, name the setting in the spelling the user typed, and name the next command.
"""
from __future__ import annotations

import socket
import sys
import threading

import pytest

from atlas_plus import _envnames
from atlas_plus.sync import client as sc

ANSWER = (b"HTTP/1.1 503 Service Unavailable\r\ncontent-type: text/plain; charset=utf-8\r\n"
          b"content-length: 19\r\nconnection: close\r\n\r\nService Unavailable")


class BusyHub:
    def __init__(self) -> None:
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.srv.settimeout(0.2)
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
            with conn:
                conn.settimeout(5)
                buf = b""
                try:
                    while b"\r\n\r\n" not in buf:
                        data = conn.recv(4096)
                        if not data:
                            break
                        buf += data
                    conn.sendall(ANSWER)
                except OSError:
                    pass

    def close(self) -> None:
        self.stop.set()
        self.thread.join(5)
        self.srv.close()


@pytest.fixture
def hub(tmp_path, monkeypatch):
    for key in ("ATLAS_SYNC_HUB", "ATLAS_SYNC_DEVICE_TOKEN", "ATLAS_SYNC_SHARE", "ATLAS_SYNC_TIMEOUT",
                "ATLAS_SYNC_MAX_CONNECTIONS", "SEXTANT_SYNC_HUB", "SEXTANT_SYNC_DEVICE_TOKEN", "SEXTANT_SYNC_SHARE",
                "SEXTANT_SYNC_TIMEOUT", "SEXTANT_SYNC_MAX_CONNECTIONS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "ws"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    monkeypatch.setenv("COLUMNS", "120")
    (tmp_path / "mem" / "notes").mkdir(parents=True)
    (tmp_path / "mem" / "notes" / "a.md").write_bytes(b"# a\n\nlocal fact\n")
    h = BusyHub()
    yield h
    h.close()


def test_a_503_from_the_hub_reads_as_busy_with_a_next_step(hub):
    with sc.SyncClient(hub.url, "tok-" + "ag148") as c:
        with pytest.raises(sc.SyncClientError) as info:
            c.remote_manifest()
    msg = str(info.value)
    assert "is busy (HTTP 503)" in msg and "Service Unavailable" not in msg, msg
    assert "ATLAS_SYNC_MAX_CONNECTIONS" in msg and "Next: run `" in msg and " sync` again in a minute" in msg, msg


def test_the_sync_command_names_the_setting_as_the_user_spells_it(hub, tmp_path, monkeypatch, capsys):
    from atlas_plus.sync import cli

    monkeypatch.setenv("SEXTANT_SYNC_TIMEOUT", "5")   # the user types the new spelling
    _envnames.adopt_one("ATLAS_SYNC_TIMEOUT")
    before = {p.name: p.read_bytes() for p in (tmp_path / "mem" / "notes").iterdir()}
    monkeypatch.setattr(sys, "argv", ["sync-cli", "sync", "--hub", hub.url, "--token", "tok-" + "ag148"])
    with pytest.raises(SystemExit) as code:
        cli.main()
    assert code.value.code == 2
    err = capsys.readouterr().err
    assert "is busy (HTTP 503)" in err and "SEXTANT_SYNC_MAX_CONNECTIONS" in err, err
    assert "ATLAS_SYNC_MAX_CONNECTIONS" not in err, err
    assert {p.name: p.read_bytes() for p in (tmp_path / "mem" / "notes").iterdir()} == before
