"""AG144 item 4 (sweep 43, SEX-053): the index reads a UTF-16 note saved WITHOUT a byte-order mark.

Such a note was indexed with a NUL between its letters, so no word in it matched (AG140 had doctor name it).
The certainty test moved from doctor into `_readahead.utf16_without_bom` (one definition), the reader decodes
what it is certain of, and `fts.PARSE_REVISION` 3 heals an index the old reader built. Bytes are written
explicitly, so every case is the same on Windows, Linux and macOS.
"""
from __future__ import annotations

import codecs

import pytest

TEXT = "---\ntitle: Quokka\n---\n\nthe quokkaword lives on Rottnest\n"


@pytest.mark.parametrize("raw,want", [
    (TEXT.replace("\n", "\r\n").encode("utf-16-le"), "utf-16-le"),            # Notepad-style, no mark
    (TEXT.encode("utf-16-be"), "utf-16-be"),
    (codecs.BOM_UTF16_LE + TEXT.encode("utf-16-le"), None),                    # with a mark: the BOM path
    (codecs.BOM_UTF16_BE + TEXT.encode("utf-16-be"), None),
    (TEXT.encode("utf-8"), None),                                              # UTF-8
    ("rødgrød med fløde, 北海道".encode("utf-8"), None),
    (b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4, None),                       # binary
    (b"\x00" * 64, None),                                                      # all NULs: not text
    (b"ab", None), ("abc".encode("utf-16-le"), None),                          # short files
    (b"", None),                                                               # empty
    ("北海道札幌市の雪まつり".encode("utf-16-le"), None),  # CJK: few NULs
    (b"---\ntitle: N\n---\none stray \x00 byte in a long UTF-8 note\n", None),
])
def test_the_certainty_test_names_only_utf16_without_a_mark(raw, want):
    from atlas_plus import _readahead
    assert _readahead.utf16_without_bom(raw) == want


def test_doctor_uses_the_same_definition(tmp_path):
    from atlas_plus.doctor import cli as doctor
    p = tmp_path / "n.md"
    p.write_bytes(TEXT.encode("utf-16-le"))
    assert doctor._utf16_without_bom(p) is True
    p.write_bytes(TEXT.encode("utf-8"))
    assert doctor._utf16_without_bom(p) is False


@pytest.mark.parametrize("enc", ["utf-16-le", "utf-16-be"])
def test_the_readers_decode_a_note_without_a_mark(tmp_path, enc):
    from atlas_plus import _readahead
    p = tmp_path / "n.md"
    raw = TEXT.replace("\n", "\r\n").encode(enc)
    p.write_bytes(raw)
    assert _readahead.read_note_text(p, "utf-8-sig") == TEXT
    assert _readahead.decode_note_bytes(raw) == TEXT.replace("\n", "\r\n")   # line ends kept
    stray = tmp_path / "s.md"
    stray.write_bytes(b"---\ntitle: N\n---\none stray \x00 byte\n")
    assert "\x00" in _readahead.read_note_text(stray, "utf-8-sig")            # not certain: read as before


def _corpus(tmp_path, monkeypatch):
    from atlas_plus.mcp.memory_server import fts
    mem = tmp_path / "mem"
    (mem / "reference").mkdir(parents=True)
    monkeypatch.setattr(fts, "MEMORY_ROOT", mem)
    monkeypatch.setattr(fts, "FTS_DB", tmp_path / "state" / "fts.sqlite")
    return fts, mem


def test_search_finds_a_word_in_a_note_without_a_mark(tmp_path, monkeypatch):
    fts, mem = _corpus(tmp_path, monkeypatch)
    (mem / "reference" / "nobom.md").write_bytes(TEXT.replace("\n", "\r\n").encode("utf-16-le"))
    hits = fts.search("quokkaword")
    assert any("nobom.md" in str(h) for h in hits), hits
    assert "\x00" not in str(hits)


def test_an_index_the_old_reader_built_heals_on_the_next_update(tmp_path, monkeypatch):
    """The upgrade: an index built at revision 2 holds the note with NULs between its letters and the note
    itself did not change, so only the parse revision brings it back (lesson LES-092)."""
    from atlas_plus import _readahead
    fts, mem = _corpus(tmp_path, monkeypatch)
    (mem / "reference" / "nobom.md").write_bytes(
        "# Rottnest\r\n\r\nquokkaword snowfestival\r\n".encode("utf-16-le"))
    (mem / "reference" / "plain.md").write_text("# plain\n\ntokyo tower\n", encoding="utf-8")
    now_rev = fts.PARSE_REVISION
    assert int(now_rev) >= 3

    def old_reader(path, encoding="utf-8"):   # the revision 2 reader: a mark is decoded, nothing else
        text = path.read_text(encoding=encoding, errors="replace")
        raw = path.read_bytes()
        if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
            text = raw.decode("utf-16", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        return text

    with monkeypatch.context() as old:
        old.setattr(_readahead, "read_note_text", old_reader)
        old.setattr(fts, "PARSE_REVISION", "2")
        fts.rebuild(force=True)
        assert not any("nobom.md" in str(h) for h in fts.search("quokkaword"))   # the defect, as H had it
    assert fts.PARSE_REVISION == now_rev
    # A search in THIS process inside the 10 s freshness window skips the update: call it, as the first
    # search of the upgraded install (a new process) does.
    changed = fts.update_incremental()
    assert changed >= 1 and fts._HEAL_STATS.get("queued") == 1, (changed, fts._HEAL_STATS)   # only that note
    hits = fts.search("quokkaword")
    assert any("nobom.md" in str(h) for h in hits), hits
    assert any("plain.md" in str(h) for h in fts.search("tower"))


def test_doctor_line_for_a_note_without_a_mark_says_what_is_true(tmp_path, monkeypatch):
    from atlas_plus.doctor import cli as doctor
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    (root / "reference" / "nobom.md").write_bytes(TEXT.replace("\n", "\r\n").encode("utf-16-le"))
    monkeypatch.setattr(doctor, "MEMORY_ROOT", root)
    r = doctor.check_memory_corpus()
    assert r["utf16_no_bom"] == ["reference/nobom.md"]
    hint = r["utf16_no_bom_hint"]
    assert "Search reads them" in hint and "writes to them are refused" in hint and "save it as UTF-8" in hint
    assert "cannot find" not in hint


def test_a_writer_still_refuses_a_note_without_a_mark_and_keeps_its_bytes(tmp_path, monkeypatch):
    from atlas_plus.mcp.memory_server import routing
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    p = tmp_path / "nobom.md"
    raw = TEXT.replace("\n", "\r\n").encode("utf-16-le")
    p.write_bytes(raw)
    with pytest.raises(ValueError, match="UTF-16 without a byte-order mark"):
        routing.locked_atomic_rewrite(p, lambda t: t + "x")
    assert p.read_bytes() == raw


def test_the_marks_leave_a_note_without_a_mark_alone(tmp_path, monkeypatch):
    from atlas_plus.mcp.memory_server import routing
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    monkeypatch.setattr(routing, "MEMORY_ROOT", root)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    a = root / "reference" / "nobom.md"
    raw = TEXT.replace("\n", "\r\n").encode("utf-16-le")
    a.write_bytes(raw)
    (root / "reference" / "b.md").write_text(TEXT, encoding="utf-8")
    ua, ub = routing.mark_contradiction("reference/nobom.md", "reference/b.md")
    assert ua is False and ub is True
    assert a.read_bytes() == raw
