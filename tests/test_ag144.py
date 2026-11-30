"""AG144 (sweep 43, SEX-053): what a second machine found, made true.

1. doctor called a UTF-16 note WITH a byte-order mark "not UTF-8 (search shows them as garbage and writes to
   them are refused)" while search found it with a clean snippet and a write converted it. Such a note (and a
   UTF-8 note with a mark) is now an information line, never a problem line; a note nothing can decode keeps
   a problem line that is true for it. Sibling found on the way: confirm, the contradiction mark, the anti
   flag and the confidence downgrade read a cp1252 note with replacement characters and wrote them back (the
   accented letters were lost); they now refuse it the way remember does.

Bytes are written explicitly, so every case is the same on Windows, Linux and macOS.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

FM = "---\ntitle: Kettle\ntype: reference\nsource: human\n---\n\n# Kettle\n\nthe {w} word l{o}ves here\n"

ENC = {
    "u16le": lambda t: b"\xff\xfe" + t.replace("\n", "\r\n").encode("utf-16-le"),
    "u16be": lambda t: b"\xfe\xff" + t.replace("\n", "\r\n").encode("utf-16-be"),
    "u8bom": lambda t: b"\xef\xbb\xbf" + t.encode("utf-8"),
    "u8": lambda t: t.encode("utf-8"),
    "cp1252": lambda t: t.encode("cp1252"),
}


@pytest.fixture
def mem(tmp_path, monkeypatch):
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("ATLAS_INTERACTIVE_WRITES", raising=False)
    from atlas_plus.doctor import cli as doctor
    from atlas_plus.mcp.memory_server import routing
    from atlas_plus.mcp.memory_server.tools import list as list_mod, read
    monkeypatch.setattr(doctor, "MEMORY_ROOT", root)
    monkeypatch.setattr(read, "MEMORY_ROOT", root)
    monkeypatch.setattr(routing, "MEMORY_ROOT", root)
    monkeypatch.setattr(list_mod, "MEMORY_ROOT", root)
    monkeypatch.setattr(list_mod, "_cache", {})
    monkeypatch.setattr(list_mod, "_cache_ts", {})
    return root


def _put(root: Path, kind: str) -> Path:
    p = root / "reference" / f"{kind}.md"
    p.write_bytes(ENC[kind](FM.format(w="zq" + kind, o="ø")))
    return p


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---- 1. doctor says only what is true per encoding --------------------------------------------------

@pytest.mark.parametrize("kind", ["u16le", "u16be", "u8bom"])
def test_doctor_lists_a_marked_note_as_information_not_as_unreadable(mem, kind):
    from atlas_plus.doctor import cli as doctor
    _put(mem, kind)
    _put(mem, "u8")
    r = doctor.check_memory_corpus()
    assert "not_utf8" not in r and "not_utf8_hint" not in r, r
    assert r["converted_on_write"] == [f"reference/{kind}.md"], r
    info = r["converted_on_write_info"]
    assert "Search reads them" in info and "versions/" in info and f"reference/{kind}.md" in info
    assert "garbage" not in info and "refused" not in info
    out = doctor.render_text({"ts": "2026-11-29T00:00:00", "memory_corpus": r})
    assert "Search reads them" in out and "not UTF-8" not in out


def test_doctor_keeps_a_true_problem_line_for_a_note_nothing_can_read(mem):
    from atlas_plus.doctor import cli as doctor
    _put(mem, "cp1252")
    _put(mem, "u16le")
    r = doctor.check_memory_corpus()
    assert r["not_utf8"] == ["reference/cp1252.md"], r
    hint = r["not_utf8_hint"]
    assert "neither UTF-8 nor UTF-16" in hint and "Encoding to UTF-8" in hint and "reference/cp1252.md" in hint  # AG150 wording
    assert "u16le" not in hint
    assert r["converted_on_write"] == ["reference/u16le.md"]


def test_a_marked_note_alone_does_not_fail_doctor_strict(mem, monkeypatch, capsys):
    from atlas_plus.doctor import cli as doctor
    _put(mem, "u16le")
    r = doctor.check_memory_corpus()
    # the strict gate's corpus rule: only markers, unmerged paths and duplicate keys count
    assert not (r.get("conflict_markers") or r.get("unmerged") or r.get("duplicate_keys") or r.get("no_corpus"))
    assert not any(k.endswith("_hint") for k in r), r


@pytest.mark.parametrize("kind", ["u16le", "u16be"])
def test_search_finds_a_marked_note_with_a_clean_snippet(tmp_path, monkeypatch, kind):
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    _put(root, kind)
    from atlas_plus.mcp.memory_server import fts
    monkeypatch.setattr(fts, "MEMORY_ROOT", root, raising=False)
    monkeypatch.setattr(fts, "FTS_DB", tmp_path / "state" / "search.sqlite", raising=False)
    (tmp_path / "state").mkdir()
    fts.rebuild()
    hits = fts.search("zq" + kind, limit=3)
    res = hits.get("results", hits) if isinstance(hits, dict) else hits
    assert res, hits
    snip = res[0].get("snippet") or ""
    assert "\x00" not in snip and "�" not in snip and "ø" in snip, snip


# ---- 1, sibling: no writer saves replacement characters over a note it cannot decode ----------------

def test_confirm_refuses_a_cp1252_note_and_keeps_its_bytes(mem):
    from atlas_plus.mcp.memory_server import server
    p = _put(mem, "cp1252")
    before = _sha(p)
    r = server.memory_confirm_tool("reference/cp1252.md", source="human-direct")
    assert r.get("ok") is False and "not UTF-8" in (r.get("error") or ""), r
    assert _sha(p) == before


def test_remember_still_refuses_a_cp1252_note(mem):
    from atlas_plus.mcp.memory_server import server
    p = _put(mem, "cp1252")
    before = _sha(p)
    r = server.memory_remember_tool("reference:cp1252", "one more fact")
    assert r.get("ok") is False and "not UTF-8" in (r.get("error") or ""), r
    assert _sha(p) == before


def test_contradiction_mark_leaves_a_cp1252_note_alone(mem):
    from atlas_plus.mcp.memory_server import routing
    a = _put(mem, "cp1252")
    b = _put(mem, "u8")
    before = _sha(a)
    ua, ub = routing.mark_contradiction("reference/cp1252.md", "reference/u8.md")
    assert ua is False and ub is True
    assert _sha(a) == before
    assert "reference/cp1252.md" in b.read_text(encoding="utf-8")


@pytest.mark.parametrize("kind", ["u16le", "u8bom"])
def test_confirm_still_converts_a_marked_note(mem, kind):
    from atlas_plus.mcp.memory_server import server
    p = _put(mem, kind)
    r = server.memory_confirm_tool(f"reference/{kind}.md", source="human-direct")
    assert r.get("ok") is True and "became UTF-8" in (r.get("converted") or ""), r
    assert "ø" in p.read_text(encoding="utf-8")


# ---- 2. uninstall and its neighbours name a setting the way the user spelled it -------------------

def _sextant(monkeypatch, name: str, value: str) -> None:
    """Set a setting the way a user who types SEXTANT_ does; the package adopts it into ATLAS_ at import."""
    from atlas_plus import _envnames
    monkeypatch.setenv("SEXTANT_" + name, value)
    monkeypatch.delenv("ATLAS_" + name, raising=False)
    _envnames.adopt_one("ATLAS_" + name)


def test_uninstall_refusals_name_the_sextant_spelling(tmp_path, monkeypatch):
    from atlas_plus import uninstall_cmd as un
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", staticmethod(lambda: home))
    st = tmp_path / "st"
    (st / "x").mkdir(parents=True)
    corpus = tmp_path / "notes"
    (corpus / "stuff").mkdir(parents=True)
    _sextant(monkeypatch, "STATE_DIR", str(st))
    _sextant(monkeypatch, "MEMORY_ROOT", str(corpus))
    r_state = un.validate_destructive_target("state", st)
    r_corpus = un.validate_destructive_target("corpus", corpus)
    assert "SEXTANT_STATE_DIR pointing at it" in r_state and "ATLAS_" not in r_state, r_state
    assert "mistyped SEXTANT_MEMORY_ROOT" in r_corpus and "ATLAS_" not in r_corpus, r_corpus


def test_uninstall_refusals_keep_atlas_when_the_user_typed_atlas(tmp_path, monkeypatch):
    from atlas_plus import uninstall_cmd as un
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", staticmethod(lambda: home))
    for k in [k for k in __import__("os").environ if k.startswith("SEXTANT_")]:
        monkeypatch.delenv(k)
    st = tmp_path / "st"
    (st / "x").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(st))
    assert "ATLAS_STATE_DIR pointing at it" in un.validate_destructive_target("state", st)


@pytest.mark.parametrize("kind", ["corpus", "state"])
def test_uninstall_report_names_a_stray_default_in_the_sextant_spelling(tmp_path, monkeypatch, capsys, kind):
    from atlas_plus import uninstall_cmd as un
    home = tmp_path / "home"
    stray = home / (".memory" if kind == "corpus" else ".atlas")
    (stray / "reference").mkdir(parents=True)
    (stray / "reference" / "a.md").write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(Path, "home", staticmethod(lambda: home))
    _sextant(monkeypatch, "MEMORY_ROOT", str(tmp_path / "ws" / ".memory"))
    _sextant(monkeypatch, "STATE_DIR", str(tmp_path / "ws" / ".atlas"))
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setattr("sys.argv", ["sextant-uninstall"])
    try:
        un._main()  # a report only: it returns, or exits 0
    except SystemExit as e:
        assert e.code in (0, None)
    out = capsys.readouterr().out
    want = "SEXTANT_MEMORY_ROOT" if kind == "corpus" else "SEXTANT_STATE_DIR"
    assert f"(with {want} pointing at it)" in out, out
    assert "with ATLAS_" not in out, out


def test_workspace_root_errors_name_the_sextant_spelling(monkeypatch):
    from atlas_plus import paths
    _sextant(monkeypatch, "WORKSPACE_ROOT", "relative/folder")
    with pytest.raises(SystemExit) as e:
        paths.workspace_root()
    assert str(e.value).startswith("SEXTANT_WORKSPACE_ROOT must be an absolute path"), e.value
    _sextant(monkeypatch, "WORKSPACE_ROOT", "<your workspace>")
    with pytest.raises(SystemExit) as e:
        paths.workspace_root()
    assert str(e.value).startswith("SEXTANT_WORKSPACE_ROOT is set to"), e.value


def test_init_refusal_names_the_sextant_spelling(tmp_path, monkeypatch):
    from atlas_plus import init_cmd
    st = tmp_path / "Documents"
    st.mkdir()
    (st / "taxes.pdf").write_bytes(b"x")
    _sextant(monkeypatch, "MEMORY_ROOT", str(tmp_path / "mem"))
    _sextant(monkeypatch, "STATE_DIR", str(st))
    with pytest.raises(SystemExit) as e:
        init_cmd.run_init()
    msg = str(e.value)
    assert "REFUSED: SEXTANT_STATE_DIR=" in msg and "SEXTANT_STATE_DIR at a new or empty" in msg, msg
    assert "ATLAS_" not in msg


def test_overview_day_two_hint_names_the_sextant_spelling(tmp_path, monkeypatch):
    from typer.testing import CliRunner
    from atlas_plus.cli import app
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", staticmethod(lambda: home))
    for v in ("ATLAS_WORKSPACE_ROOT", "ATLAS_MEMORY_ROOT", "SEXTANT_WORKSPACE_ROOT", "SEXTANT_MEMORY_ROOT"):
        monkeypatch.delenv(v, raising=False)
    _sextant(monkeypatch, "STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("COLUMNS", "300")
    r = CliRunner().invoke(app, [])
    assert "A corpus made with SEXTANT_WORKSPACE_ROOT set" in r.output, r.output


# ---- 3. sync leftovers: what denied counts, the pair example's port, the check-in sentence ------------

@pytest.fixture
def sync_world(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from atlas_plus.sync import api, devices
    from atlas_plus.sync import client as client_mod
    hub_root = tmp_path / "hub-mem"
    spoke_root = tmp_path / "spoke-mem"
    (hub_root / "notes").mkdir(parents=True)
    (spoke_root / "notes").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(hub_root))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_SYNC_MANIFEST_TTL", "0")
    monkeypatch.delenv("ATLAS_SYNC_HUB", raising=False)
    monkeypatch.delenv("ATLAS_SYNC_PORT", raising=False)
    monkeypatch.setattr(api, "_corpus_root", lambda: hub_root)
    _, token = devices.pair("spoke")
    real = client_mod.SyncClient

    def client():
        return real(token=token, http_client=TestClient(api.create_app(), raise_server_exceptions=False))

    monkeypatch.setattr(client_mod, "SyncClient", lambda hub, tok, *a, **k: client())
    return hub_root, spoke_root


def _sync_cli(monkeypatch, capsys, argv, memory_root=None):
    import sys
    from atlas_plus.sync import cli
    if memory_root is not None:
        monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(memory_root))
    monkeypatch.setattr(sys, "argv", ["sextant-sync", *argv])
    with pytest.raises(SystemExit) as info:
        cli.main()
    out = capsys.readouterr()
    return info.value.code, out.out, out.err


_HUB = ["--hub", "http://127.0.0.1:9", "--token", "x"]


def test_the_sync_summary_says_what_denied_counts(sync_world, monkeypatch, capsys):
    hub_root, spoke_root = sync_world
    (spoke_root / "notes" / "a.md").write_text("a\n", encoding="utf-8")
    code, out, _ = _sync_cli(monkeypatch, capsys, ["sync", *_HUB], memory_root=spoke_root)
    assert code == 0, out
    assert "denied 0 (files the hub refused for this device)" in out, out


@pytest.mark.parametrize("port", [None, "10147"])
def test_pair_example_prints_the_hubs_real_port(tmp_path, monkeypatch, capsys, port):
    from atlas_plus.sync.api import DEFAULT_PORT
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    (tmp_path / "mem").mkdir()
    if port:
        monkeypatch.setenv("ATLAS_SYNC_PORT", port)
    else:
        monkeypatch.delenv("ATLAS_SYNC_PORT", raising=False)
    code, out, _ = _sync_cli(monkeypatch, capsys, ["pair", "laptop"])
    assert code == 0, out
    want = port or str(DEFAULT_PORT)
    assert f"http://<this hub>:{want}" in out and "<port>" not in out, out


def test_checkin_with_parked_conflicts_says_who_holds_what_and_the_command(sync_world, monkeypatch, capsys):
    hub_root, spoke_root = sync_world
    (hub_root / "notes" / "a.md").write_text("hub side\n", encoding="utf-8")
    (spoke_root / "notes" / "a.md").write_text("spoke side\n", encoding="utf-8")
    _sync_cli(monkeypatch, capsys, ["sync", *_HUB], memory_root=spoke_root)  # parks the hub's copy
    assert any((spoke_root / "_atlas" / "sync-conflicts").rglob("a.md"))
    code, out, _ = _sync_cli(monkeypatch, capsys, ["checkin", *_HUB], memory_root=spoke_root)
    assert code == 1, out
    assert "1 unresolved conflict(s). Your copy of each file is in your notes" in out, out
    assert "parked under _atlas/sync-conflicts/" in out and "then run: " in out and " sync (" in out, out
    assert "keep it different" not in out
