"""SEX-053 (sweep 41, what lane AG137 left; lesson LES-100): `memory_remember` into a note that Windows Notepad
saved as "Unicode" (UTF-16 with a byte-order mark).

Search, the MCP read tools and `memory_confirm` read such a note; `memory_remember` refused it ("is not UTF-8
(byte 0): re-save the note as UTF-8") although nothing was wrong with the note. The read-modify-write paths
(`append_fact`, `locked_atomic_rewrite`) now decode a note that starts with a UTF-16 mark as UTF-16, strictly:
the text is kept, the fact is added, and the note lands as UTF-8 like every other write. Bytes that are neither
UTF-8 nor marked UTF-16 are still refused and left untouched.

The bytes are written explicitly, so every assertion is the same on Windows, Linux and macOS. No clock.
"""
from __future__ import annotations

import pytest

TEXT = "---\ntitle: Demo 東京\n---\n\nnøglen ligger i den blå mappe\n"
FACT = "the deploy key rotates monthly"

MARKED = {
    "le": lambda t: b"\xff\xfe" + t.replace("\n", "\r\n").encode("utf-16-le"),
    "be": lambda t: b"\xfe\xff" + t.replace("\n", "\r\n").encode("utf-16-be"),
}


@pytest.fixture
def root(tmp_path, monkeypatch):
    mem = tmp_path / "mem"
    (mem / "projects").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("ATLAS_INTERACTIVE_WRITES", raising=False)
    from atlas_plus.mcp.memory_server import routing
    from atlas_plus.mcp.memory_server.tools import read, remember
    for mod in (routing, read, remember):
        if hasattr(mod, "MEMORY_ROOT"):
            monkeypatch.setattr(mod, "MEMORY_ROOT", mem)
    return mem


@pytest.mark.parametrize("kind", list(MARKED))
def test_remember_into_a_utf16_note_keeps_the_text_and_adds_the_fact(root, kind):
    from atlas_plus.mcp.memory_server.tools import remember
    note = root / "projects" / "demo.md"
    note.write_bytes(MARKED[kind](TEXT))
    result = remember.memory_remember("project:demo", FACT, interactive=True)
    assert not result.get("error"), result
    after = note.read_bytes()
    assert not after.startswith((b"\xff\xfe", b"\xfe\xff")) and b"\x00" not in after, after[:80]
    text = after.decode("utf-8")           # strict: the note is UTF-8 now, like every other write
    assert "�" not in text
    assert "nøglen ligger i den blå mappe" in text and "Demo 東京" in text
    assert FACT in text


def test_a_note_that_is_neither_utf8_nor_marked_utf16_is_still_refused_untouched(root):
    from atlas_plus.mcp.memory_server.tools import remember
    note = root / "projects" / "demo.md"
    note.write_bytes("---\ntitle: Demo\n---\n\nn\xf8glen\n".encode("latin-1"))
    before = note.read_bytes()
    result = remember.memory_remember("project:demo", FACT, interactive=True)
    assert result.get("error") and "not UTF-8" in str(result.get("error")), result
    assert note.read_bytes() == before


@pytest.mark.parametrize("kind", list(MARKED))
def test_locked_atomic_rewrite_hands_the_callback_the_real_text_of_a_utf16_note(root, kind):
    from atlas_plus.mcp.memory_server import routing
    note = root / "projects" / "demo.md"
    note.write_bytes(MARKED[kind](TEXT))
    seen = []

    def add(text: str) -> str:
        seen.append(text)
        return text + "- added\n"

    routing.locked_atomic_rewrite(note, add)
    assert seen == [TEXT]
    assert note.read_bytes().decode("utf-8") == TEXT + "- added\n"
