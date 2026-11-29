"""AG137 (sweep 41, SEX-053, lesson LES-100, guardrail G26).

A note saved by Windows Notepad as "Unicode" is UTF-16 with a byte-order mark. The index and the dashboard
read it through ``atlas_plus._readahead.read_note_text``; the MCP tools and the prime hook kept their own
``read_text(..., errors="replace")`` and handed the client replacement characters. Worse, the tools that
WRITE a note back (memory_confirm, the contradiction and stale-confirmation marks, anti_remember) re-wrote
that note as UTF-8 holding U+FFFD: every character of the user's text was lost. They now read through
``read_note_text`` (and ``utf-8-sig``, so a UTF-8 BOM no longer hides the frontmatter); a write-back lands
the real text as UTF-8, the encoding every other writer of the product uses.

The corpus holds one UTF-16 LE note with a BOM, one UTF-16 BE with a BOM (both with CRLF line ends), one
UTF-8 with a BOM and one plain UTF-8 note, all with CJK and Danish text. The bytes are written explicitly
and decoded by the product, so every assertion is the same on Windows, Linux and macOS. No clock: the
confirmation window is wide enough to hold the fixed dates the notes carry.
"""
from __future__ import annotations

from pathlib import Path

import pytest

TITLE = "Notepad 東京 blåbærgrød"          # Notepad 東京 blåbærgrød
BODY = "nøglen ligger i den blå mappe 鍵は青い"  # nøglen ... 鍵は青い
WORD = "zebrakode"

ENCODINGS = {
    "le": lambda t: b"\xff\xfe" + t.replace("\n", "\r\n").encode("utf-16-le"),
    "be": lambda t: b"\xfe\xff" + t.replace("\n", "\r\n").encode("utf-16-be"),
    "u8bom": lambda t: b"\xef\xbb\xbf" + t.encode("utf-8"),
    "plain": lambda t: t.encode("utf-8"),
}


def _note_text(extra_fm: str = "") -> str:
    return (f"---\ntitle: {TITLE}\ntype: reference\nupdated: 2026-01-02\nlast_confirmed: 2026-01-02\n"
            f"{extra_fm}---\n\n# {TITLE}\n\n{BODY} {WORD}\n")


def _write(path: Path, kind: str, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(ENCODINGS[kind](text))
    return path


def _decode(path: Path) -> str:
    from atlas_plus._readahead import read_note_text
    return read_note_text(path, "utf-8-sig")


def _clean(text: str) -> None:
    assert "�" not in text and "\x00" not in text, text[:300]


@pytest.fixture
def mem(tmp_path, monkeypatch):
    root = tmp_path / "mem"
    for kind in ENCODINGS:
        _write(root / "reference" / f"{kind}.md", kind, _note_text())
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("ATLAS_INTERACTIVE_WRITES", raising=False)
    from atlas_plus.mcp.memory_server import routing
    from atlas_plus.mcp.memory_server.tools import frontmatter, list as list_mod, read
    monkeypatch.setattr(read, "MEMORY_ROOT", root)
    monkeypatch.setattr(routing, "MEMORY_ROOT", root)
    monkeypatch.setattr(list_mod, "MEMORY_ROOT", root)
    monkeypatch.setattr(list_mod, "_cache", {})
    monkeypatch.setattr(list_mod, "_cache_ts", {})
    if hasattr(frontmatter, "MEMORY_ROOT"):
        monkeypatch.setattr(frontmatter, "MEMORY_ROOT", root)
    return root


# ---- read-only tools ---------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", list(ENCODINGS))
def test_memory_read_returns_the_text_of_every_encoding(mem, kind):
    from atlas_plus.mcp.memory_server.tools.read import memory_read
    r = memory_read(f"reference/{kind}.md")
    assert not r.get("error"), r
    assert BODY in r["body"], r["body"][:200]
    _clean(r["body"])
    assert r["frontmatter"].get("title") == TITLE, r["frontmatter"]


@pytest.mark.parametrize("kind", list(ENCODINGS))
def test_memory_frontmatter_reads_every_encoding(mem, kind):
    from atlas_plus.mcp.memory_server.tools.frontmatter import memory_frontmatter
    r = memory_frontmatter(f"reference/{kind}.md")
    assert not r["error"], r
    assert r["frontmatter"].get("title") == TITLE, r


def test_memory_list_and_list_confirmed_show_the_real_titles(mem):
    from atlas_plus.mcp.memory_server.tools.list import memory_list, memory_list_confirmed
    rows = {r["path"]: r for r in memory_list("reference")}
    assert {f"reference/{k}.md" for k in ENCODINGS} <= set(rows), rows
    for k in ENCODINGS:
        assert rows[f"reference/{k}.md"]["title"] == TITLE, rows[f"reference/{k}.md"]
    confirmed = {r["path"]: r for r in memory_list_confirmed(since_days=36500)}
    for k in ENCODINGS:
        assert confirmed[f"reference/{k}.md"]["title"] == TITLE, confirmed


def test_list_decisions_reads_a_utf16_decision(mem, monkeypatch):
    from atlas_plus.mcp.memory_server.tools import decision
    monkeypatch.setattr(decision, "MEMORY_ROOT", mem)
    for kind in ENCODINGS:
        _write(mem / "decisions" / f"{kind}.md", kind,
               f"---\ntitle: {TITLE}\nproject: demo\nmade: 2026-01-02\nstatus: active\n---\n\n{BODY}\n")
    rows = {r["slug"]: r for r in decision.list_decisions(project="demo")}
    assert set(rows) == set(ENCODINGS), rows
    for r in rows.values():
        assert r["title"] == TITLE, r


def test_skills_and_personas_read_utf16_files(tmp_path):
    from atlas_plus.mcp.memory_server.tools.personas import personas_adopt, personas_list
    from atlas_plus.mcp.memory_server.tools.skills import skills_invoke, skills_list
    root = tmp_path / "mem"
    for kind in ENCODINGS:
        _write(root / "runbooks" / f"rb-{kind}.md", kind, f"---\ntitle: {TITLE}\n---\n\n# Steps\n\n{BODY}\n")
        _write(root / "personas" / f"p-{kind}.md", kind, f"---\ntitle: {TITLE}\nstatus: active\n---\n\n{BODY}\n")
    skills = {s["name"]: s for s in skills_list(memory_root=root)}
    personas = {p["name"]: p for p in personas_list(memory_root=root)}
    for kind in ENCODINGS:
        s = skills[f"rb-{kind}"]
        assert s["title"] == TITLE and s["description"] == BODY, s
        inv = skills_invoke(f"rb-{kind}", memory_root=root)
        assert BODY in str(inv) and "�" not in str(inv), inv
        assert personas[f"p-{kind}"]["title"] == TITLE, personas
        ad = personas_adopt(f"p-{kind}", memory_root=root)
        assert ad.get("title") == TITLE and BODY in ad.get("identity", ""), ad


def test_list_anti_reads_a_utf16_anti_file(tmp_path, monkeypatch):
    from atlas_plus.mcp.memory_server.tools import anti
    monkeypatch.setattr(anti, "ANTI_ROOT", tmp_path / "anti")
    _write(tmp_path / "anti" / "libs.md", "le",
           f"---\nreject_pattern: '{BODY}'\napplies_to: workspace\nadded: '2026-01-02'\n---\n")
    rows = anti.list_anti()
    assert [r.get("reject_pattern") for r in rows] == [BODY], rows


def test_embeddings_body_of_a_utf16_note(mem):
    # _body_of is the embedder's one note reader (rebuild_index embeds what it returns).
    from atlas_plus.mcp.memory_server.embeddings import _body_of
    for kind in ENCODINGS:
        body = _body_of(mem / "reference" / f"{kind}.md")
        assert BODY in body, (kind, body[:200])
        _clean(body)


# ---- tools that write the note back --------------------------------------------------------------------

@pytest.mark.parametrize("kind", list(ENCODINGS))
def test_memory_confirm_keeps_the_text_of_a_utf16_note(mem, kind):
    from atlas_plus.mcp.memory_server.tools.remember import memory_confirm
    path = mem / "reference" / f"{kind}.md"
    r = memory_confirm(f"reference/{kind}.md", interactive=True)
    assert r["ok"], r
    after = _decode(path)
    _clean(after)
    assert BODY in after and TITLE in after, after[:300]
    assert "last_confirmed: 2026-01-02" not in after, after[:300]
    if kind in ("le", "be"):
        # rewritten as UTF-8 (LF), the encoding every writer of the product lands
        assert path.read_bytes().startswith(b"---\n"), path.read_bytes()[:20]


def test_mark_contradiction_and_downgrade_keep_a_utf16_note(mem):
    from atlas_plus.mcp.memory_server import routing
    a, b = routing.mark_contradiction("reference/le.md", "reference/be.md")
    assert a and b
    for kind in ("le", "be"):
        after = _decode(mem / "reference" / f"{kind}.md")
        _clean(after)
        assert BODY in after and "contradictions" in after, after[:300]
    _write(mem / "reference" / "le.md", "le", _note_text("confidence: high\n"))
    routing.downgrade_stale_confirmations(threshold_days=1, memory_root=mem)
    after = _decode(mem / "reference" / "le.md")
    _clean(after)
    assert BODY in after, after[:300]


def test_anti_remember_appends_to_a_utf16_anti_file_without_loss(tmp_path, monkeypatch):
    from atlas_plus.mcp.memory_server.tools import anti
    monkeypatch.setattr(anti, "ANTI_ROOT", tmp_path / "anti")
    monkeypatch.setattr(anti, "_MEMORY_ROOT", tmp_path / "mem")
    monkeypatch.setattr(anti, "propagate_anti_rejection", lambda *a, **k: {"flagged": 0, "skipped": 0, "paths": []})
    monkeypatch.delenv("ATLAS_INTERACTIVE_WRITES", raising=False)
    target = _write(tmp_path / "anti" / "libs.md", "le",
                    f"---\nreject_pattern: '{BODY}'\napplies_to: workspace\nadded: '2026-01-02'\n---\n")
    r = anti.anti_remember("libs", "never propose leftpad again", interactive=True)
    assert r["ok"], r
    after = _decode(target)
    _clean(after)
    assert BODY in after and "leftpad" in after, after
    # and the same rejection a second time is seen as already recorded (it reads the real text)
    r2 = anti.anti_remember("libs", BODY, interactive=True)
    assert r2["ok"], r2
    assert _decode(target).count(BODY) == 1


def test_propagate_anti_rejection_flags_a_utf16_note_and_keeps_it(mem):
    from atlas_plus.mcp.memory_server.tools.anti import propagate_anti_rejection
    n = propagate_anti_rejection(f"{WORD} ligger mappe", "libs", memory_root=mem)["flagged"]
    after = _decode(mem / "reference" / "le.md")
    _clean(after)
    assert BODY in after
    assert n >= 4 and "anti_flagged" in after, (n, after[:300])


# ---- the prime hook and identity -----------------------------------------------------------------------

def test_prime_context_reads_utf16_identity_rules_notes_and_dreams(tmp_path, monkeypatch):
    from atlas_plus.hooks import prime
    monkeypatch.setattr(prime, "_related_facts", lambda *a, **k: [])
    monkeypatch.setattr(prime, "_temporal_facts", lambda *a, **k: [])
    monkeypatch.setattr(prime, "_open_tickets", lambda *a, **k: [])
    monkeypatch.delenv("ATLAS_IDENTITY_PATH", raising=False)
    root = tmp_path / "mem"
    _write(root / "identity" / "user.md", "le", f"---\ntitle: Bjørn 東京\n---\n\nBjørn writes {BODY}\n")
    _write(root / "identity" / "house-rules.md", "be", f"- {BODY}\n")
    _write(root / "reference" / "zebra.md", "le", f"---\ntitle: Zebra\n---\n\n{WORD} {BODY}\n")
    _write(root / "sessions" / "_dream-2026-01-02.md", "le", f"dream\n\nQUESTIONS:\n1. {BODY}?\n")
    out = prime.build_prime_context(f"{WORD} task", memory_root=root)
    _clean(out)
    assert "Bjørn writes" in out, out
    assert out.count(BODY) >= 2, out
    assert prime._latest_dream_questions(root).startswith(f"1. {BODY}")
    scored = prime._score_memory_files({WORD}, root)
    assert [p.name for _s, p in scored] == ["zebra.md"], scored


def test_user_display_name_from_a_utf16_identity(tmp_path, monkeypatch):
    from atlas_plus.identity import user_display_name
    monkeypatch.delenv("ATLAS_USER_NAME", raising=False)
    monkeypatch.delenv("ATLAS_IDENTITY_PATH", raising=False)
    for kind in ENCODINGS:
        root = tmp_path / kind
        _write(root / "identity" / "user.md", kind, "---\ntitle: Bjørn 東京 -- Identity\n---\n\nx\n")
        assert user_display_name(root) == "Bjørn 東京", kind

