"""AG138 (sweep 41, SEX-053, lesson LES-100): the note readers outside the MCP server read a UTF-16 note
(Windows Notepad's "Unicode": a byte-order mark, CRLF line ends) and a UTF-8 note with a byte-order mark
(Windows PowerShell 5.1 output) as the index does, through `atlas_plus._readahead.read_note_text(path,
"utf-8-sig")` or, for bytes already read, `decode_note_bytes`.

Before: `read_text(encoding="utf-8", errors="replace")` turned the UTF-16 notes into replacement
characters; a reader that also WROTE the file back (the Stop hook's updates.txt prepend, a ticket's
frontmatter rewrite) saved those replacement characters as UTF-8 and the note's text was gone. A UTF-8
BOM hid a frontmatter block (`text.startswith("---")` was False), so an inbox item was "not found".

Every assertion is the same on Windows, Linux and macOS: the note bytes are written explicitly and
decoded by the product; no platform encoding is involved, nothing branches on os.name.
"""
from __future__ import annotations

import pytest

_TITLE = "Kobenhavn notat æøå 東京メモ"
_FACT = "nøglen ligger i den blå mappe 鍵は青いバインダー"


def _note_text(title=_TITLE, fact=_FACT, fm=""):
    return (fm + f"# {title}\n\n{fact}\n")


def _write(path, text, kind):
    """kind: u16le (BOM, CRLF), u16be (BOM, CRLF), u8bom (BOM, CRLF), plain (LF)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    crlf = text.replace("\n", "\r\n")
    if kind == "u16le":
        path.write_bytes(b"\xff\xfe" + crlf.encode("utf-16-le"))
    elif kind == "u16be":
        path.write_bytes(b"\xfe\xff" + crlf.encode("utf-16-be"))
    elif kind == "u8bom":
        path.write_bytes(b"\xef\xbb\xbf" + crlf.encode("utf-8"))
    else:
        path.write_bytes(text.encode("utf-8"))
    return path


KINDS = ["u16le", "u16be", "u8bom", "plain"]


@pytest.fixture
def ws(tmp_path, monkeypatch):
    """A workspace of our own: nothing reaches the real home folder or the owner's state."""
    mem = tmp_path / "mem"
    mem.mkdir()
    for var in ("ATLAS_MEMORY_ROOT", "ATLAS_STATE_DIR", "ATLAS_WORKSPACE_ROOT"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "work"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(mem))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    return tmp_path


# ---------------------------------------------------------------------------------------------- helper
@pytest.mark.parametrize("kind", KINDS)
def test_decode_note_bytes_reads_every_shape(tmp_path, kind):
    from atlas_plus._readahead import decode_note_bytes, read_note_text
    p = _write(tmp_path / "n.md", _note_text(), kind)
    got = decode_note_bytes(p.read_bytes(), "utf-8-sig")
    assert "�" not in got and _FACT in got and _TITLE in got
    # the bytes decoder and the file reader agree once line endings are translated
    assert got.replace("\r\n", "\n") == read_note_text(p, "utf-8-sig")


# ---------------------------------------------------------------------------------------------- the Stop hook (writes)
@pytest.mark.parametrize("kind", ["u16le", "u16be", "u8bom"])
def test_stop_hook_prepend_keeps_a_notepad_updates_txt(ws, monkeypatch, kind):
    """write_outputs (the Stop hook's writer) prepends to updates.txt: read-modify-write. On H a UTF-16
    updates.txt came back as UTF-8 replacement characters, every earlier entry destroyed."""
    import atlas_plus.summarizer.renderer as r
    sessions = ws / "sessions"
    sessions.mkdir()
    upd = _write(ws / "updates.txt", f"==== log ====\n\n2026-11-01 {_FACT}\n", kind)
    monkeypatch.setattr(r, "MEMORY_SESSIONS_DIR", sessions)
    monkeypatch.setattr(r, "UPDATES_TXT", upd)
    monkeypatch.setattr(r, "VERSIONS_DIR", ws / "versions", raising=False)
    monkeypatch.setenv("ATLAS_AUTONOMOUS", "on")
    r.write_outputs("# 2026-11-29\n\nnew entry\n", "2026-11-29 new entry\n", "2026-11-29")
    after = upd.read_bytes()
    assert b"\x00" not in after
    text = after.decode("utf-8")          # written back as UTF-8, the writer's encoding
    assert "�" not in text
    assert _FACT in text and "2026-11-29 new entry" in text
    assert text.index("2026-11-29 new entry") < text.index(_FACT)


@pytest.mark.parametrize("kind", KINDS)
def test_stop_hook_finds_its_marker_in_a_notepad_day_log(ws, monkeypatch, kind):
    """find_session_entry: a re-fired Stop must see its own marker in a day log Notepad re-saved."""
    import atlas_plus.summarizer.renderer as r
    sessions = ws / "sessions"
    sid = "abc123"
    sample = f"<!-- session:{sid} turns:7 -->"   # the marker summarizer/cli.py writes
    _write(sessions / "2026-11-29.md", f"{sample}\n# {_TITLE}\n\n{_FACT}\n", kind)
    found = r.find_session_entry(sessions, sid)
    assert found is not None and found == (sessions / "2026-11-29.md", 7)
    assert r.partial_count(sessions, sid) == 0


# ---------------------------------------------------------------------------------------------- tickets (writes)
def _ticket_text(tid="SEX-001"):
    return (f"---\nid: {tid}\ntitle: {_TITLE}\ntype: ticket\nstatus: open\nproject: sextant\n"
            f"priority: P2\nupdated: '2026-11-01'\n---\n\n## What\n\n{_FACT}\n")


@pytest.mark.parametrize("kind", KINDS)
def test_ticket_field_update_keeps_a_notepad_ticket(ws, kind):
    """update_ticket_fields rewrites the frontmatter of the ticket file (tickets/store.py:727, the
    bytes decode G26 did not see). On H a UTF-16 ticket was not found; a UTF-8-BOM one was."""
    from atlas_plus.tickets import store
    root = ws / "tickets"
    p = _write(root / "sextant" / "SEX-001.md", _ticket_text(), kind)
    t = store.get_ticket("SEX-001", root)
    assert t is not None and t.title == _TITLE
    store.update_ticket_fields("SEX-001", {"priority": "P1"}, root)
    text = p.read_bytes().decode("utf-8")
    assert "�" not in text and "\x00" not in text
    assert _FACT in text and _TITLE in text and "P1" in text


@pytest.mark.parametrize("kind", KINDS)
def test_ticket_status_update_keeps_a_notepad_ticket(ws, kind):
    """update_ticket_status: the sibling rewrite (tickets/store.py:780)."""
    from atlas_plus.tickets import store
    root = ws / "tickets"
    p = _write(root / "sextant" / "SEX-002.md", _ticket_text("SEX-002"), kind)
    store.update_ticket_status("SEX-002", "done", root)
    text = p.read_bytes().decode("utf-8")
    assert "�" not in text and "\x00" not in text
    assert _FACT in text and "done" in text


# ---------------------------------------------------------------------------------------------- inbox
@pytest.mark.parametrize("kind", KINDS)
def test_inbox_item_in_a_notepad_file_is_found(ws, kind):
    from atlas_plus.inbox import store
    root = ws / "inbox"
    _write(root / "INB-001.md",
           f"---\nid: INB-001\nsource: telegram\nstatus: new\ntitle: {_TITLE}\n---\n\n{_FACT}\n", kind)
    it = store.get_item("INB-001", root)
    assert it is not None and it.title == _TITLE and _FACT in it.body


# ---------------------------------------------------------------------------------------------- doctor
def test_doctor_scan_reads_a_notepad_note_as_text(ws):
    """`sextant doctor` reads every note once (scan_memory_files, doctor/cli.py:799): a UTF-16 note
    is still flagged not-UTF-8, but the text the curation checks get is the note's, not U+FFFD."""
    from atlas_plus.doctor import cli
    mem = ws / "mem"
    for k in KINDS:
        _write(mem / "reference" / f"{k}.md", _note_text(), k)
    scan = cli.scan_memory_files(mem)
    texts = {mf.name: mf.text for mf in scan if mf is not None}
    for k in KINDS:
        assert texts[f"{k}.md"] is not None
        assert "�" not in texts[f"{k}.md"] and _FACT in texts[f"{k}.md"], k
    read = cli.scan_reader(None, mem) or (lambda p: cli.read_note_text(p, "utf-8-sig"))
    assert _FACT in read(mem / "reference" / "u16le.md")


def test_doctor_research_quality_counts_a_notepad_report(ws, monkeypatch):
    """check_memory_quality reads through scan_reader; a UTF-16 note has its title and body."""
    from atlas_plus.doctor import cli
    mem = ws / "mem"
    for k in KINDS:
        _write(mem / "reference" / f"{k}.md", _note_text(fm="---\ntype: reference\n---\n"), k)
    scan = cli.scan_memory_files(mem)
    read = cli.scan_reader(scan, mem)
    for k in KINDS:
        assert _FACT in read(mem / "reference" / f"{k}.md")


@pytest.mark.parametrize("state", ["missing", "empty", "no_identity"])
def test_doctor_init_hint_names_this_installs_command(ws, monkeypatch, state):
    """doctor/cli.py:977-982 typed `atlas-init` into the hint: a public install has `sextant-init`
    (G18: every command a message names is built with _next_step)."""
    from atlas_plus import _next_step
    from atlas_plus.doctor import cli
    root = ws / "mem2"
    if state != "missing":
        root.mkdir()
    if state == "no_identity":
        (root / "reference").mkdir()
        (root / "reference" / "x.md").write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(cli, "MEMORY_ROOT", root)
    hint = cli.check_memory_corpus()["hint"]
    assert _next_step.script("init") in hint
    other = "atlas-init" if _next_step.umbrella() == "sextant" else "sextant-init"
    assert other not in hint


# ---------------------------------------------------------------------------------------------- import
def test_import_dedupes_against_a_corpus_note_notepad_resaved(ws):
    """`sextant import obsidian`: a vault note whose corpus copy the user re-saved in Notepad
    ("Unicode") must still be recognised as already imported (import_cmd._existing_bodies)."""
    from atlas_plus import import_cmd
    vault = ws / "vault"
    _write(vault / "note.md", _note_text(), "plain")
    (vault / ".obsidian").mkdir()
    first = import_cmd.import_obsidian(vault, "reference", execute=True)
    mem = ws / "mem"
    written = [p for p in (mem / "reference").rglob("*.md")]
    assert len(written) == 1, first
    copy = written[0]
    text = copy.read_bytes().decode("utf-8")
    _write(copy, text, "u16le")                      # Notepad: Save as Unicode
    import_cmd.import_obsidian(vault, "reference", execute=True)
    after = sorted(p.name for p in (mem / "reference").rglob("*.md"))
    assert len(after) == 1, after                    # no second copy of the same note


@pytest.mark.parametrize("kind", ["u16le", "u16be"])
def test_import_reads_a_utf16_vault_note_intact(ws, kind):
    """The source side: a UTF-16 vault note is imported with its text (it was already right on H)."""
    from atlas_plus import import_cmd
    vault = ws / "vault"
    _write(vault / "note.md", _note_text(), kind)
    (vault / ".obsidian").mkdir()
    import_cmd.import_obsidian(vault, "reference", execute=True)
    (copy,) = list((ws / "mem" / "reference").rglob("*.md"))
    text = copy.read_bytes().decode("utf-8")
    assert _FACT in text and "�" not in text


# ---------------------------------------------------------------------------------------------- curation passes
@pytest.mark.parametrize("kind", KINDS)
def test_tag_suggestions_see_a_notepad_note(ws, kind):
    """`sextant-review-memory suggest-tags` (curation/tag_suggest.py): the title words of a UTF-16
    note give the same suggestions as the plain note."""
    from atlas_plus.curation.tag_suggest import suggest_tags_for_file
    mem_a, mem_b = ws / "mem_a", ws / "mem_b"   # the same path in two corpora: only the bytes differ
    plain = _write(mem_a / "projects" / "note.md", _note_text(fm="---\ntype: reference\n---\n"), "plain")
    other = _write(mem_b / "projects" / "note.md", _note_text(fm="---\ntype: reference\n---\n"), kind)
    want = suggest_tags_for_file(plain, mem_a)
    got = suggest_tags_for_file(other, mem_b)
    assert got == want and got


@pytest.mark.parametrize("kind", KINDS)
def test_health_score_reads_a_notepad_note(ws, kind):
    """curation/health.py compute_file_health (the doctor health overview): the same score as plain."""
    from atlas_plus.curation.health import compute_file_health
    mem = ws / "mem"
    a = _write(mem / "reference" / "a.md", _note_text(fm="---\ntype: reference\ntags: [x]\n---\n"), "plain")
    b = _write(mem / "reference" / f"b-{kind}.md", _note_text(fm="---\ntype: reference\ntags: [x]\n---\n"), kind)
    ha, hb = compute_file_health(a), compute_file_health(b)
    da = ha if isinstance(ha, dict) else vars(ha)
    db = hb if isinstance(hb, dict) else vars(hb)
    for key in da:
        if key in ("path", "rel", "name", "file", "age_days", "mtime"):
            continue
        assert da[key] == db.get(key), (key, da[key], db.get(key))


# ---------------------------------------------------------------------------------------------- intake (a G27 hit)
@pytest.mark.parametrize("kind", KINDS)
def test_intake_routes_a_notepad_drop_by_its_frontmatter(tmp_path, kind):
    """`sextant-intake run` routes a dropped file by its frontmatter (intake/frontmatter.py): a drop
    saved by Notepad as "Unicode" lost its `project:` key, so it landed unsorted."""
    from atlas_plus.intake.frontmatter import read_frontmatter
    p = _write(tmp_path / "drop.md", f"---\nproject: demo-site\ntitle: {_TITLE}\n---\n\n{_FACT}\n", kind)
    fm = read_frontmatter(p)
    assert fm.get("project") == "demo-site" and fm.get("title") == _TITLE


# ---------------------------------------------------------------------------------------------- reverify (writes)
@pytest.mark.parametrize("kind", KINDS)
def test_reverify_clock_reset_rewrites_a_notepad_note_with_its_text(tmp_path, kind):
    """`sextant-reverify` resets a still-valid fact's decay clock by rewriting its frontmatter
    (curation/reverify.py reset_clock). On H a UTF-16 or UTF-8-BOM note was silently never reset
    (its text did not start with `---`); now it is reset and its text survives, saved as UTF-8."""
    from atlas_plus.curation.reverify import reset_clock
    p = _write(tmp_path / "fact.md", _note_text(fm="---\ntype: reference\nupdated: 2025-01-01\n---\n"), kind)
    assert reset_clock(p, today="2026-11-29", now_iso="2026-11-29T00:00:00Z") is True
    text = p.read_bytes().decode("utf-8")
    assert "�" not in text and "\x00" not in text
    assert "updated: 2026-11-29" in text and _FACT in text and _TITLE in text
