"""MN100 (sweep 41): a note saved as UTF-16 LE WITHOUT a byte-order mark decodes as UTF-8 when its text is
ASCII (every other byte is NUL). memory_confirm and memory_remember rewrote it as text: each CRLF became two
line ends, the appended fact landed in UTF-8 behind UTF-16 bytes, and both reported success. They refuse now
and leave the bytes alone."""
from __future__ import annotations

from pathlib import Path

import pytest

from atlas_plus.mcp.memory_server import routing


def _nobom(tmp_path: Path) -> tuple[Path, bytes]:
    note = tmp_path / "projects" / "nobom.md"
    note.parent.mkdir(parents=True)
    raw = "# nobom\r\n\r\n- first fact\r\n".encode("utf-16-le")
    note.write_bytes(raw)
    return note, raw


def test_confirm_refuses_bomless_utf16_and_keeps_bytes(tmp_path):
    note, raw = _nobom(tmp_path)
    with pytest.raises(ValueError, match="saved as UTF-16 without a byte-order mark"):  # the wording of AG150
        routing.confirm_fact(note)
    assert note.read_bytes() == raw


def test_locked_rewrite_refuses_bomless_utf16_and_keeps_bytes(tmp_path):
    note, raw = _nobom(tmp_path)
    with pytest.raises(ValueError, match="nothing was written"):
        routing.locked_atomic_rewrite(note, lambda t: t + "\nmore\n")
    assert note.read_bytes() == raw


def test_confirm_still_writes_a_plain_utf8_note(tmp_path):
    note = tmp_path / "projects" / "plain.md"
    note.parent.mkdir(parents=True)
    note.write_text("---\ntitle: plain\n---\n# plain\n", encoding="utf-8")
    assert routing.confirm_fact(note) is True
    assert "last_confirmed:" in note.read_text(encoding="utf-8")
