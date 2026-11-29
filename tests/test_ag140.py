"""AG140 (sweep 42, SEX-053): what the laptop found on a real machine.

1. memory_confirm on a note with NO frontmatter answered ok with a confirmed date, rewrote the file (a Notepad
   "Unicode" note became UTF-8) and recorded nothing: the note was absent from memory_list_confirmed. It now
   refuses with the reason BEFORE the version copy and the rewrite, the way the anti flag and the decision
   reader leave such a note alone (no writer invents a frontmatter block on a user's existing note). The
   sibling contradiction mark no longer reports a mark it could not record.
2. A confirm or a remember that rewrote a UTF-16 / UTF-8-BOM / CRLF note as UTF-8 with LF said nothing: the
   result now carries `converted` (what changed, where the original is), only when something changed.
3. confirm's `source` argument was never stored; memory_list_confirmed showed the note's writer as "source".
   It is now stored as `confirmed_by` and listed beside `source`.

Bytes are written explicitly, so every case is the same on Windows, Linux and macOS.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

FM = "---\ntitle: Kettle note\ntype: reference\nsource: human\n---\n\n# Kettle\n\npinecone harbor kettle\n"
PLAIN = "# Kettle\n\npinecone harbor kettle\n"

ENC = {
    "u16le": lambda t: b"\xff\xfe" + t.replace("\n", "\r\n").encode("utf-16-le"),
    "u8bom": lambda t: b"\xef\xbb\xbf" + t.replace("\n", "\r\n").encode("utf-8"),
    "u8crlf": lambda t: t.replace("\n", "\r\n").encode("utf-8"),
    "u8": lambda t: t.encode("utf-8"),
}


@pytest.fixture
def mem(tmp_path, monkeypatch):
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("ATLAS_INTERACTIVE_WRITES", raising=False)
    from atlas_plus.mcp.memory_server import routing
    from atlas_plus.mcp.memory_server.tools import list as list_mod, read
    monkeypatch.setattr(read, "MEMORY_ROOT", root)
    monkeypatch.setattr(routing, "MEMORY_ROOT", root)
    monkeypatch.setattr(list_mod, "MEMORY_ROOT", root)
    monkeypatch.setattr(list_mod, "_cache", {})
    monkeypatch.setattr(list_mod, "_cache_ts", {})
    return root


def _put(root: Path, name: str, kind: str, text: str) -> Path:
    p = root / "reference" / name
    p.write_bytes(ENC[kind](text))
    return p


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.mark.parametrize("kind", ["u8", "u16le"])
def test_confirm_refuses_a_note_without_frontmatter_and_writes_nothing(mem, kind):
    from atlas_plus.mcp.memory_server.tools.remember import memory_confirm
    from atlas_plus.mcp.memory_server.tools.list import memory_list_confirmed
    p = _put(mem, "plain.md", kind, PLAIN)
    before = _sha(p)
    r = memory_confirm("reference/plain.md", interactive=True)
    assert r["ok"] is False and r["confirmed"] is None, r
    assert "no frontmatter" in r["error"] and "nothing was written" in r["error"], r
    assert _sha(p) == before                                   # the file was not rewritten
    assert not (mem / "versions").exists()                     # and no version copy was taken
    assert all(x["path"] != "reference/plain.md" for x in memory_list_confirmed(since_days=3650))


def test_contradiction_mark_does_not_report_a_note_it_could_not_mark(mem):
    from atlas_plus.mcp.memory_server import routing
    a = _put(mem, "a.md", "u8", FM)
    b = _put(mem, "b.md", "u8", PLAIN)
    before_b = _sha(b)
    ua, ub = routing.mark_contradiction("reference/a.md", "reference/b.md")
    assert ua is True and ub is False
    assert "contradictions" in a.read_text(encoding="utf-8")
    assert _sha(b) == before_b


@pytest.mark.parametrize("kind,words", [("u16le", ("UTF-16 LE became UTF-8", "CRLF line ends became LF")),
                                         ("u8bom", ("UTF-8 with BOM became UTF-8", "CRLF line ends became LF")),
                                         ("u8crlf", ("CRLF line ends became LF",))])
def test_confirm_says_when_it_converted_the_note(mem, kind, words):
    from atlas_plus.mcp.memory_server.tools.remember import memory_confirm
    p = _put(mem, "n.md", kind, FM)
    r = memory_confirm("reference/n.md", interactive=True)
    assert r["ok"], r
    conv = r.get("converted") or ""
    for w in words:
        assert w in conv, conv
    assert "versions" in conv, conv
    assert p.read_bytes().startswith(b"---\n")                 # what is written is unchanged: UTF-8, LF


def test_confirm_of_a_plain_utf8_note_has_no_converted_field(mem):
    from atlas_plus.mcp.memory_server.tools.remember import memory_confirm
    _put(mem, "n.md", "u8", FM)
    r = memory_confirm("reference/n.md", interactive=True)
    assert r["ok"] and "converted" not in r, r


def test_remember_into_an_existing_utf16_note_says_it_converted(mem):
    from atlas_plus.mcp.memory_server.tools.remember import memory_remember
    p = mem / "reference" / "kettle.md"
    p.write_bytes(ENC["u16le"](FM))
    r = memory_remember("reference:kettle", "the kettle sits on the left shelf", interactive=True)
    assert r["ok"], r
    if Path(r["file"]).resolve() != p.resolve():
        pytest.skip("routing chose another file for this scope: " + str(r["file"]))
    assert "UTF-16 LE became UTF-8" in (r.get("converted") or ""), r


def test_confirm_stores_its_source_and_the_list_shows_it(mem):
    from atlas_plus.mcp.memory_server.tools.remember import memory_confirm
    from atlas_plus.mcp.memory_server.tools.list import memory_list_confirmed
    p = _put(mem, "n.md", "u8", FM)
    assert memory_confirm("reference/n.md", source="review-bot", interactive=True)["ok"]
    assert "confirmed_by: review-bot" in p.read_text(encoding="utf-8")
    rows = [x for x in memory_list_confirmed(since_days=3) if x["path"] == "reference/n.md"]
    assert rows and rows[0]["confirmed_by"] == "review-bot" and rows[0]["source"] == "human", rows


# ---- 6. verify --skip-remember writes nothing ----------------------------------------------------------

def test_verify_skip_remember_creates_no_state_folder(tmp_path, monkeypatch, capsys):
    """`--skip-remember` says "write nothing": on a fresh install it created the state folder (logs, an
    empty index) through the server it started. A real child server runs here, so this is the fixed path."""
    ws = tmp_path / "ws"
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(ws))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(ws / ".memory"))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(ws / ".atlas"))
    monkeypatch.setenv("ATLAS_VERIFY_TIMEOUT", "60")
    monkeypatch.setenv("ATLAS_OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ATLAS_EMBED_URL", "http://127.0.0.1:9")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(scratch))
    from atlas_plus import roundtrip
    rc = roundtrip.main(["--skip-remember"])
    out = capsys.readouterr().out
    assert rc == 1 and out.rstrip().splitlines()[-1] == "ROUND-TRIP: FAILED"   # the corpus is missing
    assert not ws.exists(), sorted(str(p) for p in ws.rglob("*"))
    assert [p for p in scratch.iterdir() if p.name.startswith("sextant-verify-state-")] == []


def test_verify_skip_remember_uses_an_existing_state_folder(tmp_path, monkeypatch):
    from atlas_plus import roundtrip
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.setenv("ATLAS_STATE_DIR", str(state))
    assert roundtrip._scratch_state_for({}) is None
    made = roundtrip._scratch_state_for({"SEXTANT_STATE_DIR": str(tmp_path / "absent")})
    try:
        assert made and Path(made).is_dir() and Path(made) != tmp_path / "absent"
    finally:
        if made:
            Path(made).rmdir()


# ---- 7. sync's first-timer wording; 8. a doc a pip install can open --------------------------------

@pytest.fixture
def hubenv(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "ws"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "ws" / ".memory"))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "ws" / ".atlas"))
    monkeypatch.delenv("ATLAS_SYNC_DEVICE_TOKEN", raising=False)
    (tmp_path / "ws" / ".memory" / "reference").mkdir(parents=True)
    (tmp_path / "ws" / ".memory" / "reference" / "a.md").write_text("---\ntitle: A\n---\nalpha\n", encoding="utf-8")
    return tmp_path


def _ns(**kw):
    import argparse
    base = {"name": "devA", "kind": "device", "scope": "rw", "prefix": [], "json": False, "all": False}
    base.update(kw)
    return argparse.Namespace(**base)


def test_pair_says_how_to_set_the_token_and_the_hub_in_both_shells(hubenv, capsys):
    from atlas_plus.sync import cli
    assert cli.cmd_pair(_ns()) == 0
    out = capsys.readouterr().out
    assert "ATLAS_SYNC_HUB" in out and "PowerShell:" in out and "setx ATLAS_SYNC_DEVICE_TOKEN" in out
    assert "export ATLAS_SYNC_DEVICE_TOKEN=" in out


def test_devices_table_has_headers_and_says_what_rw_means(hubenv, capsys):
    from atlas_plus.sync import cli
    assert cli.cmd_pair(_ns()) == 0
    capsys.readouterr()
    assert cli.cmd_devices(_ns()) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["NAME", "KIND", "SCOPE", "LAST", "CHECK-IN"], lines
    assert any("rw: reads and writes" in ln for ln in lines), lines


def test_status_explains_its_lines_on_a_hub_whose_shell_names_a_hub(hubenv, monkeypatch, capsys):
    from atlas_plus.sync import cli
    assert cli.cmd_pair(_ns()) == 0
    capsys.readouterr()
    monkeypatch.setenv("ATLAS_SYNC_HUB", "http://127.0.0.1:9")
    assert cli.cmd_status(_ns()) == 0
    out = capsys.readouterr().out
    assert "principal" not in out and "last sync base" not in out, out
    assert "a fingerprint of these files" in out
    assert "1 active device(s) or peer(s) (this machine is a hub)" in out
    assert "last completed sync with it: never" in out and "also a device of that hub" in out


def test_a_package_install_is_pointed_at_the_published_doc(hubenv, monkeypatch, capsys):
    from atlas_plus import _next_step, setup_cmd
    from atlas_plus.sync import cli
    monkeypatch.setattr(_next_step, "_docs_dir", lambda: None)          # a pip install: no docs/ folder
    assert _next_step.doc("HOWTO-sync.md") == _next_step.DOCS_BASE + "HOWTO-sync.md"
    assert _next_step.DOCS_BASE.startswith("https://") and _next_step.DOCS_BASE.endswith("/docs/")
    assert setup_cmd._self_hosting_doc() == _next_step.DOCS_BASE + "HOWTO-self-hosting.md"
    monkeypatch.setenv("ATLAS_SYNC_HUB", "http://example-org.invalid:9")   # plain http to another machine
    assert cli.cmd_status(_ns()) == 0
    out = capsys.readouterr().out
    assert _next_step.DOCS_BASE + "HOWTO-sync.md" in out, out
    assert " docs/HOWTO-sync.md" not in out and "; docs/" not in out, out


def test_a_clone_keeps_the_relative_doc_path(tmp_path, monkeypatch):
    from atlas_plus import _next_step
    (tmp_path / "HOWTO-sync.md").write_text("x", encoding="utf-8")
    monkeypatch.setattr(_next_step, "_docs_dir", lambda: tmp_path)
    assert _next_step.doc("HOWTO-sync.md") == "docs/HOWTO-sync.md"
    assert _next_step.doc("NOT-THERE.md") == _next_step.DOCS_BASE + "NOT-THERE.md"


# ---- 4. doctor names a UTF-16 note saved without a byte-order mark -------------------------------

def test_doctor_names_utf16_notes_without_a_bom_and_only_those(tmp_path, monkeypatch):
    from atlas_plus.doctor import cli as doctor
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    text = "---\ntitle: Quokka\n---\nquokkaword lives here\n"
    (root / "reference" / "nobom.md").write_bytes(text.replace("\n", "\r\n").encode("utf-16-le"))
    (root / "reference" / "bom.md").write_bytes(text.replace("\n", "\r\n").encode("utf-16"))
    (root / "reference" / "latin.md").write_bytes("---\ntitle: R\n---\nrødgrød med fløde\n".encode("utf-8"))
    (root / "reference" / "nul.md").write_bytes(b"---\ntitle: N\n---\none stray \x00 byte in a long UTF-8 note\n")
    monkeypatch.setattr(doctor, "MEMORY_ROOT", root)
    r = doctor.check_memory_corpus()
    assert r.get("utf16_no_bom") == ["reference/nobom.md"], r
    assert "save it as UTF-8" in r["utf16_no_bom_hint"] and "reference/nobom.md" in r["utf16_no_bom_hint"]
    out = doctor.render_text({"ts": "2026-11-23T00:00:00", "memory_corpus": r})
    assert "UTF-16 without a byte-order mark" in out
