"""MN102 (sweep 43): what a first-time installer met on the new head.

F1: doctor's sentence about a note's encoding must agree with what search does. A UTF-16 note saved WITHOUT a
byte-order mark that holds one letter outside ASCII was filed under "neither UTF-8 nor UTF-16, so Sextant cannot
read them" while search returned it with a clean snippet. One note per encoding; for each, doctor's category is
compared with whether the reader gives clean text. Bytes are written explicitly, so every case is the same on
Windows, Linux and macOS.
"""
from __future__ import annotations

import codecs

import pytest

TEXT = "---\ntitle: Quokka\n---\n\nThe quokkabravo word lives here, with café and naïve.\n"

CASES = {
    # name: (bytes, doctor's category, the reader gives clean text)
    "utf8.md": (TEXT.encode("utf-8"), None, True),
    "utf8bom.md": (codecs.BOM_UTF8 + TEXT.encode("utf-8"), "converted_on_write", True),
    "u16bom.md": (codecs.BOM_UTF16_LE + TEXT.encode("utf-16-le"), "converted_on_write", True),
    "u16nobom.md": (TEXT.encode("utf-16-le"), "utf16_no_bom", True),
    "u16nobom_be.md": (TEXT.replace("\n", "\r\n").encode("utf-16-be"), "utf16_no_bom", True),
    "cp1252.md": (TEXT.encode("cp1252"), "not_utf8", False),
}


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    from atlas_plus.doctor import cli as doctor
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    for name, (raw, _, _) in CASES.items():
        (root / "reference" / name).write_bytes(raw)
    monkeypatch.setattr(doctor, "MEMORY_ROOT", root)
    return root


def test_doctors_category_for_each_encoding_matches_what_the_reader_does(corpus):
    from atlas_plus._readahead import read_note_text
    from atlas_plus.doctor import cli as doctor
    r = doctor.check_memory_corpus()
    for name, (_, category, clean) in CASES.items():
        rel = f"reference/{name}"
        text = read_note_text(corpus / "reference" / name, "utf-8-sig")
        assert ("café" in text and "�" not in text and "\x00" not in text) is clean, (name, text[:60])
        for key in ("converted_on_write", "utf16_no_bom", "not_utf8"):
            assert (rel in r.get(key, [])) is (key == category), (name, key, r.get(key))
    # the sentence that says "cannot read" names only the note the reader cannot read
    assert "reference/cp1252.md" in r["not_utf8_hint"] and "u16nobom" not in r["not_utf8_hint"], r["not_utf8_hint"]
    assert r["not_utf8_hint"].startswith("1 note is")  # the count chooses the word (AG150)
    hint = r["utf16_no_bom_hint"]
    assert hint.startswith("2 note(s)") and "Search reads them" in hint and "writes to them are refused" in hint
    assert "reference/u16nobom.md" in hint and "reference/u16nobom_be.md" in hint


def test_a_write_to_the_accented_note_without_a_mark_is_refused_and_keeps_its_bytes(corpus, tmp_path, monkeypatch):
    # the second half of doctor's sentence ("writes to them are refused"), which the manual lane did not run
    from atlas_plus.mcp.memory_server import routing
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    p = corpus / "reference" / "u16nobom.md"
    before = p.read_bytes()
    with pytest.raises(ValueError) as info:
        routing.read_note_for_rewrite(p)
    assert "u16nobom.md" in str(info.value) and "nothing was written" in str(info.value)
    assert p.read_bytes() == before
