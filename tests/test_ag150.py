"""AG150 (sweep 44, ticket SEX-053, laptop round 6): what a refused write leaves and says, two readers.

1. A write refused because the note is neither UTF-8 nor marked UTF-16 still left a copy under versions/ (and the
   refused remember result named it): the version copy ran BEFORE the decode check. Every writer now reads and
   refuses first; a refused write changes nothing in the corpus (no copy, no empty folder).

The notes are written as explicit bytes, so every assertion is the same on Windows, Linux and macOS. No clock,
no network, no terminal width.
"""
from __future__ import annotations

from pathlib import Path

import pytest

FM = "---\nid: {0}\ntitle: {0}\ntype: reference\n---\n\n## 2026-11-01\n\nThe zeppelin pilot was {1}.\nSecond line.\n"

KINDS = {
    "cp1252": lambda n: FM.format(n, "naïve café").replace("\n", "\r\n").encode("cp1252"),
    "utf16-accented": lambda n: FM.format(n, "naïve").replace("\n", "\r\n").encode("utf-16-le"),
    "utf16-ascii": lambda n: FM.format(n, "plain").replace("\n", "\r\n").encode("utf-16-le"),
}


@pytest.fixture
def mem(tmp_path, monkeypatch):
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(root))
    monkeypatch.delenv("ATLAS_INTERACTIVE_WRITES", raising=False)
    monkeypatch.setenv("ATLAS_MEMORY_AUTOCOMMIT", "off")
    from atlas_plus.mcp.memory_server import routing, versioning
    from atlas_plus.mcp.memory_server.tools import read, remember
    for mod in (routing, read, remember, versioning):
        if hasattr(mod, "MEMORY_ROOT"):
            monkeypatch.setattr(mod, "MEMORY_ROOT", root)
    return root


def _tree(root: Path) -> list[str]:
    # `_atlas/.locks` is the write lock's own folder (an initialised corpus has `_atlas/` already): not a note
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if "_atlas" not in p.relative_to(root).parts)


def _put(root: Path, kind: str) -> tuple[Path, bytes]:
    p = root / "reference" / f"{kind}.md"
    raw = KINDS[kind](kind)
    p.write_bytes(raw)
    return p, raw


# ---- 1. a refused write changes nothing in the corpus ---------------------------------------------------

@pytest.mark.parametrize("kind", list(KINDS))
@pytest.mark.parametrize("tool", ["memory_remember_tool", "memory_remember_tool_v2"])
def test_a_refused_remember_leaves_no_version_copy(mem, kind, tool):
    from atlas_plus.mcp.memory_server import server
    p, raw = _put(mem, kind)
    before = _tree(mem)
    r = getattr(server, tool)(f"reference:{kind}", "one more fact")
    assert r.get("ok") is False and r.get("error"), r
    assert r.get("version_copy") is None, r
    assert p.read_bytes() == raw
    assert _tree(mem) == before, _tree(mem)


@pytest.mark.parametrize("kind", list(KINDS))
def test_a_refused_confirm_leaves_no_version_copy(mem, kind):
    from atlas_plus.mcp.memory_server import server
    p, raw = _put(mem, kind)
    before = _tree(mem)
    r = server.memory_confirm_tool(f"reference/{kind}.md")
    assert r.get("ok") is False and r.get("error"), r
    assert p.read_bytes() == raw
    assert _tree(mem) == before, _tree(mem)


def test_an_accepted_write_still_keeps_its_version_copy(mem):
    from atlas_plus.mcp.memory_server import server
    p = mem / "reference" / "good.md"
    p.write_bytes(FM.format("good", "fine").encode("utf-8"))
    r = server.memory_remember_tool("reference:good", "one more fact")
    assert r.get("ok") is True and r.get("version_copy"), r
    assert Path(r["version_copy"]).read_bytes() == FM.format("good", "fine").encode("utf-8")
    c = server.memory_confirm_tool("reference/good.md")
    assert c.get("ok") is True, c
    assert len(list((mem / "versions" / "reference").glob("good*"))) == 2


def test_a_refused_ticket_status_change_leaves_no_version_copy(mem):
    from atlas_plus.tickets.store import create_ticket, update_ticket_status
    troot = mem / "tickets"
    troot.mkdir()
    t = create_ticket("Accent ticket", "demo", tickets_root=troot)
    raw = (t.path.read_text(encoding="utf-8") + "Café note.\n").encode("cp1252")
    t.path.write_bytes(raw)
    before = _tree(mem)
    with pytest.raises(ValueError):
        update_ticket_status(t.id, "done", tickets_root=troot)
    assert t.path.read_bytes() == raw
    assert _tree(mem) == before, _tree(mem)
    # an accepted status change is still versioned first
    t.path.write_bytes(raw.decode("cp1252").encode("utf-8"))
    update_ticket_status(t.id, "done", tickets_root=troot)
    assert list((mem / "versions" / "tickets").rglob("*.md"))


# ---- 2. one plain refusal per cause, no byte offset, the Notepad step -----------------------------------

_CAUSE = {"cp1252": "older Windows encoding", "utf16-accented": "saved as UTF-16 without a byte-order mark",
          "utf16-ascii": "saved as UTF-16 without a byte-order mark"}


def _assert_plain(msg: str, cause: str, name: str) -> None:
    import re
    assert cause in msg, msg
    assert name in msg and "nothing was written" in msg, msg
    assert "Notepad" in msg and "Save As" in msg and "UTF-8" in msg, msg
    assert not re.search(r"\(byte \d+\)", msg) and "NUL" not in msg and "?" not in msg, msg
    assert msg.isascii(), msg


@pytest.mark.parametrize("kind", list(KINDS))
def test_every_writer_gives_one_plain_refusal_per_cause(mem, kind):
    from atlas_plus.mcp.memory_server import routing, server
    p, _ = _put(mem, kind)
    msgs = [server.memory_remember_tool(f"reference:{kind}", "one more fact")["error"],
            server.memory_confirm_tool(f"reference/{kind}.md")["error"]]
    for fn in (routing.read_note_for_rewrite, lambda t: routing.locked_atomic_rewrite(t, lambda s: s + "x")):
        with pytest.raises(ValueError) as info:
            fn(p)
        msgs.append(str(info.value))
    for m in msgs:
        _assert_plain(m, _CAUSE[kind], f"{kind}.md")
    assert len(set(msgs)) == 1, msgs  # the same sentence from every writer


@pytest.mark.parametrize("kind", ["cp1252", "utf16-accented", "utf16-ascii"])
def test_the_anti_append_refuses_with_the_same_words(mem, kind):
    from unittest.mock import patch
    import atlas_plus.mcp.memory_server.tools.anti as mod
    anti_root = mem / "anti"
    anti_root.mkdir()
    p = anti_root / "libs.md"
    raw = KINDS[kind]("anti-libs")
    p.write_bytes(raw)
    with patch.object(mod, "ANTI_ROOT", anti_root), \
         patch.object(mod, "propagate_anti_rejection", lambda **k: {"flagged": 0}):
        r = mod.anti_remember(scope="libs", reject_pattern="Never suggest left-pad.", interactive=True)
    assert r["ok"] is False, r
    _assert_plain(r["error"], _CAUSE[kind], "libs.md")
    assert p.read_bytes() == raw


def test_a_ticket_refusal_names_the_ticket_in_plain_words(mem):
    from atlas_plus.tickets.store import create_ticket, update_ticket_fields, update_ticket_status
    troot = mem / "tickets"
    troot.mkdir()
    t = create_ticket("Accent ticket", "demo", tickets_root=troot)
    raw = (t.path.read_text(encoding="utf-8") + "Caf\u00e9 note.\n").encode("cp1252")
    t.path.write_bytes(raw)
    for call in (lambda: update_ticket_status(t.id, "done", tickets_root=troot),
                 lambda: update_ticket_fields(t.id, {"priority": "high"}, tickets_root=troot)):
        with pytest.raises(ValueError) as info:
            call()
        _assert_plain(str(info.value), "older Windows encoding", t.path.name)
        assert "open the ticket" in str(info.value)
    assert t.path.read_bytes() == raw


def test_a_utf16_ticket_without_a_mark_is_still_rewritten(mem):
    from atlas_plus.tickets.store import create_ticket, update_ticket_status
    troot = mem / "tickets"
    troot.mkdir()
    t = create_ticket("Plain ticket", "demo", tickets_root=troot)
    t.path.write_bytes((t.path.read_text(encoding="utf-8") + "Caf\u00e9 note.\n").encode("utf-16-le"))
    update_ticket_status(t.id, "done", tickets_root=troot)
    text = t.path.read_bytes().decode("utf-8")
    assert "status: done" in text and "Caf\u00e9 note." in text


# ---- 3. doctor's line for a note that is neither UTF-8 nor UTF-16 says what search and the writers do ------

_DOC = "---\ntitle: Quokka\n---\n\nThe quokkabravo word lives here, with caf\u00e9 and na\u00efve.\n"


@pytest.mark.parametrize("codec", ["cp1252", "latin-1"])
def test_doctors_line_for_a_legacy_note_agrees_with_search_and_the_writers(mem, tmp_path, monkeypatch, codec):
    from atlas_plus.doctor import cli as doctor
    from atlas_plus.mcp.memory_server import fts, routing
    monkeypatch.setattr(doctor, "MEMORY_ROOT", mem)
    monkeypatch.setattr(fts, "MEMORY_ROOT", mem, raising=False)
    monkeypatch.setattr(fts, "FTS_DB", tmp_path / "state" / "search.sqlite", raising=False)
    (tmp_path / "state").mkdir(exist_ok=True)
    p = mem / "reference" / "legacy.md"
    p.write_bytes(_DOC.encode(codec))
    hint = doctor.check_memory_corpus()["not_utf8_hint"]
    assert hint.startswith("1 note is neither UTF-8 nor UTF-16.") and "reference/legacy.md" in hint, hint
    assert "cannot read" not in hint and "note(s)" not in hint, hint
    # "Search finds its plain letters and shows each other letter as a replacement symbol."
    assert "Search finds its plain letters" in hint and "replacement symbol" in hint
    fts.rebuild()
    hits = fts.search("quokkabravo", limit=3)
    res = hits.get("results", hits) if isinstance(hits, dict) else hits
    assert res and res[0]["path"].endswith("legacy.md"), hits
    assert "\ufffd" in (res[0].get("snippet") or "") or "\ufffd" in __import__(
        "atlas_plus._readahead", fromlist=["x"]).read_note_text(p, "utf-8-sig")
    acc = fts.search("caf\u00e9", limit=3)
    assert not (acc.get("results") if isinstance(acc, dict) else acc), "an accented word is not found"
    # "Writes to it are refused."
    with pytest.raises(ValueError):
        routing.read_note_for_rewrite(p)
    # the plural is chosen from the count
    (mem / "reference" / "legacy2.md").write_bytes(_DOC.encode(codec))
    hint2 = doctor.check_memory_corpus()["not_utf8_hint"]
    assert hint2.startswith("2 notes are neither UTF-8 nor UTF-16.") and "their plain letters" in hint2, hint2


# ---- 4. the read tool returns one newline convention (LF) for every note ---------------------------------

_READ = "---\nid: r\ntitle: r\n---\n\n## 2026-11-01\n\nFirst line.\nSecond line.\n"
_SAVED = {
    "utf8-lf": lambda t: t.encode("utf-8"),
    "utf8-crlf": lambda t: t.replace("\n", "\r\n").encode("utf-8"),
    "utf8-cr": lambda t: t.replace("\n", "\r").encode("utf-8"),
    "utf16-mark-crlf": lambda t: b"\xff\xfe" + t.replace("\n", "\r\n").encode("utf-16-le"),
    "utf16-nomark-crlf": lambda t: t.replace("\n", "\r\n").encode("utf-16-le"),
    "utf16be-nomark-crlf": lambda t: t.replace("\n", "\r\n").encode("utf-16-be"),
}


def test_the_read_tool_returns_lf_for_every_note(mem):
    from atlas_plus.mcp.memory_server import server
    bodies = {}
    for name, enc in _SAVED.items():
        (mem / "reference" / f"{name}.md").write_bytes(enc(_READ))
        r = server.memory_read_tool(f"reference/{name}.md")
        assert not r.get("error") and r["frontmatter"].get("id") == "r", (name, r)
        assert "\r" not in r["body"], (name, r["body"])
        bodies[name] = r["body"]
    assert len(set(bodies.values())) == 1, bodies
    assert "First line.\nSecond line." in bodies["utf8-lf"]


# ---- 5. one hand-added line in an anti-memory file no longer hides its entries -------------------------

_ANTI = ("---\nid: anti-libraries\nstatus: active\ntitle: 'Anti-memory: libraries'\ntype: anti\n---\n\n"
         "# Do not suggest\n\n---\nadded: '2026-11-01'\napplies_to: workspace\nreject_pattern: Never suggest lodash\n"
         "\n---\nadded: '2026-11-02'\napplies_to: workspace\nreject_pattern: Never suggest moment\n")


@pytest.mark.parametrize("codec", ["utf-8", "cp1252"])
@pytest.mark.parametrize("where", ["end", "middle"])
def test_the_anti_list_keeps_every_entry_it_can_read_and_names_the_skipped_line(mem, monkeypatch, codec, where):
    import atlas_plus.mcp.memory_server.tools.anti as mod
    anti_root = mem / "anti"
    anti_root.mkdir()
    monkeypatch.setattr(mod, "ANTI_ROOT", anti_root)
    extra = "- Do not suggest the caf\u00e9 library.\n"
    text = _ANTI + extra if where == "end" else _ANTI.replace("reject_pattern: Never suggest lodash\n",
                                                             "reject_pattern: Never suggest lodash\n" + extra)
    (anti_root / "libraries.md").write_bytes(text.encode(codec))
    got = mod.list_anti()
    assert [e["reject_pattern"] for e in got] == ["Never suggest lodash", "Never suggest moment"], got
    hit = got[1] if where == "end" else got[0]
    other = got[0] if where == "end" else got[1]
    assert len(hit["skipped_lines"]) == 1 and "anti/libraries.md" in hit["skipped_lines"][0], hit
    assert "Do not suggest the caf" in hit["skipped_lines"][0], hit
    assert "skipped_lines" not in other, other


def test_a_clean_anti_file_lists_as_before(mem, monkeypatch):
    import atlas_plus.mcp.memory_server.tools.anti as mod
    anti_root = mem / "anti"
    anti_root.mkdir()
    monkeypatch.setattr(mod, "ANTI_ROOT", anti_root)
    (anti_root / "libraries.md").write_bytes(_ANTI.encode("utf-8"))
    got = mod.list_anti()
    assert [sorted(e) for e in got] == [["added", "applies_to", "project", "reject_pattern", "scope"]] * 2, got
