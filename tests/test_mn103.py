"""MN103 (sweep 43): an exit code a doc names is the exit code the command gives.

docs/HOWTO-sync.md said `sync` "exits 1" for a hub that stops, and "exits 1 only when a transfer failed". A hub
that is busy, never answers or stops in the middle of its FIRST answer makes `sync` exit 2 with nothing changed
(1 is for a transfer that failed after the run began). A script that checked for 1 took a dead hub for success.
The test drives the command against a hub nobody listens on and compares the number with the doc's sentence.
"""
from __future__ import annotations

import re
import socket
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _howto() -> str:
    for rel in ("docs/HOWTO-sync.md",):
        p = REPO / rel
        if p.exists():
            return re.sub(r"\s+", " ", p.read_text(encoding="utf-8"))
    pytest.skip("docs/HOWTO-sync.md is not in this tree")


def test_sync_against_a_hub_that_is_not_there_exits_2_and_the_doc_says_2(tmp_path, monkeypatch, capsys):
    from atlas_plus.sync import cli

    for key in ("ATLAS_SYNC_HUB", "ATLAS_SYNC_DEVICE_TOKEN", "ATLAS_SYNC_SHARE", "SEXTANT_SYNC_HUB",
                "SEXTANT_SYNC_DEVICE_TOKEN", "SEXTANT_SYNC_SHARE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "ws"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    note = tmp_path / "mem" / "notes" / "a.md"
    note.parent.mkdir(parents=True)
    note.write_bytes(b"# a\n\nlocal fact\n")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listens on this port now
    monkeypatch.setattr(sys, "argv", ["sync-cli", "sync", "--hub", f"http://127.0.0.1:{port}", "--token", "tok-" + "mn103"])
    with pytest.raises(SystemExit) as code:
        cli.main()
    err = capsys.readouterr().err
    assert code.value.code == 2 and err.startswith("sync stopped:"), (code.value.code, err)  # AG149: nothing was refused
    assert note.read_bytes() == b"# a\n\nlocal fact\n"
    doc = _howto()
    assert 'begins "sync stopped:", changes nothing and exits 2' in doc
    assert "exits 1 when a transfer failed, and 2 when it could not start" in doc
    assert "exits 1 only when a transfer failed" not in doc
