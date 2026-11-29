"""AG146: every read-modify-write of a note reads it strictly.

A writer that read a note with errors="replace" and saved the text back turned every accented letter of a
cp1252 note into a replacement character (AG144 F2, fixed there for confirm, the marks and the anti flag).
The same shape sat in the decay-clock reset, the ticket field and status rewrites, the anti-memory append, the
updates.txt prepend of the session summary, the weekly draft's archive copy and the two log trims. Each test
plants a cp1252 file with an accented letter, runs the real writer, and compares the bytes before and after.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

ACCENT = "Café crème, løves"


def _cp1252(p: Path, text: str) -> bytes:
    p.parent.mkdir(parents=True, exist_ok=True)
    raw = text.replace("\n", "\r\n").encode("cp1252")
    p.write_bytes(raw)
    return raw


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_AUTONOMOUS", "on")
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    return tmp_path


# --- curation/reverify.py reset_clock -------------------------------------------------------------------

def test_reset_clock_refuses_a_cp1252_note_and_keeps_its_bytes(env, caplog):
    from atlas_plus.curation.reverify import reset_clock
    p = env / "mem" / "reference" / "old.md"
    before = _cp1252(p, f"---\nid: old\nupdated: 2020-01-01\n---\n\n{ACCENT}\n")
    with caplog.at_level("WARNING"):
        assert reset_clock(p, today="2026-11-29", now_iso="2026-11-29T00:00:00Z") is False
    assert p.read_bytes() == before
    assert "old.md" in caplog.text and "not UTF-8" in caplog.text


@pytest.mark.parametrize("bom,codec", [(b"\xff\xfe", "utf-16-le"), (b"\xef\xbb\xbf", "utf-8")])
def test_reset_clock_still_rewrites_a_marked_note(env, bom, codec):
    from atlas_plus.curation.reverify import reset_clock
    p = env / "mem" / "reference" / "marked.md"
    p.parent.mkdir(parents=True)
    p.write_bytes(bom + f"---\nid: m\nupdated: 2020-01-01\n---\n\n{ACCENT}\n".encode(codec))
    assert reset_clock(p, today="2026-11-29", now_iso="2026-11-29T00:00:00Z") is True
    text = p.read_bytes().decode("utf-8")
    assert "updated: 2026-11-29" in text and ACCENT in text


# --- tickets/store.py update_ticket_fields / update_ticket_status ----------------------------------------

def _ticket(env):
    from atlas_plus.tickets.store import create_ticket
    root = env / "tickets"
    root.mkdir(exist_ok=True)
    t = create_ticket("Accent ticket", "demo", tickets_root=root)
    text = t.path.read_text(encoding="utf-8") + f"\n{ACCENT}\n"
    return root, t, _cp1252(t.path, text)


def test_ticket_status_refuses_a_cp1252_ticket_and_keeps_its_bytes(env):
    from atlas_plus.tickets.store import update_ticket_status
    root, t, before = _ticket(env)
    with pytest.raises(ValueError, match="not UTF-8"):
        update_ticket_status(t.id, "done", tickets_root=root)
    assert t.path.read_bytes() == before


def test_ticket_fields_refuses_a_cp1252_ticket_and_keeps_its_bytes(env):
    from atlas_plus.tickets.store import update_ticket_fields
    root, t, before = _ticket(env)
    with pytest.raises(ValueError, match=t.path.name):
        update_ticket_fields(t.id, {"priority": "high"}, tickets_root=root)
    assert t.path.read_bytes() == before


def test_ticket_status_still_rewrites_a_utf16_ticket_with_a_mark(env):
    from atlas_plus.tickets.store import create_ticket, update_ticket_status
    root = env / "tickets"
    root.mkdir()
    t = create_ticket("Unicode ticket", "demo", tickets_root=root)
    t.path.write_bytes(b"\xff\xfe" + (t.path.read_text(encoding="utf-8") + ACCENT + "\n").encode("utf-16-le"))
    update_ticket_status(t.id, "done", tickets_root=root)
    text = t.path.read_bytes().decode("utf-8")
    assert "status: done" in text and ACCENT in text


# --- mcp/memory_server/tools/anti.py anti_remember -------------------------------------------------------

def _anti(anti_root, **kw):
    import atlas_plus.mcp.memory_server.tools.anti as mod
    with patch.object(mod, "ANTI_ROOT", anti_root), \
         patch("atlas_plus.autonomous.require_autonomous_writes", lambda *a, **k: None), \
         patch.object(mod, "propagate_anti_rejection", lambda **k: {"flagged": 0}):
        return mod.anti_remember(**kw)


def test_anti_remember_refuses_a_cp1252_anti_file_and_keeps_its_bytes(env):
    anti_root = env / "mem" / "anti"
    p = anti_root / "libs.md"
    before = _cp1252(p, f"---\nid: anti-libs\ntype: anti\n---\n\n# Do not suggest\n\n---\nreject_pattern: {ACCENT}\n")
    r = _anti(anti_root, scope="libs", reject_pattern="Never suggest left-pad.", interactive=True)
    assert r["ok"] is False and "not UTF-8" in r["error"] and "libs.md" in r["error"], r
    assert p.read_bytes() == before


def test_anti_remember_still_appends_to_a_utf8_bom_anti_file(env):
    anti_root = env / "mem" / "anti"
    anti_root.mkdir(parents=True)
    p = anti_root / "libs.md"
    p.write_bytes(b"\xef\xbb\xbf" + f"---\nid: anti-libs\ntype: anti\n---\n\n---\nreject_pattern: {ACCENT}\n".encode())
    r = _anti(anti_root, scope="libs", reject_pattern="Never suggest left-pad.", interactive=True)
    assert r["ok"] is True, r
    text = p.read_bytes().decode("utf-8-sig")
    assert ACCENT in text and "left-pad" in text


# --- summarizer/renderer.py write_outputs -> _write_locked (updates.txt) ---------------------------------

def _render(env, updates_bytes):
    import atlas_plus.summarizer.renderer as mod
    sessions, updates, versions = env / "sessions", env / "updates.txt", env / "versions"
    sessions.mkdir()
    updates.write_bytes(updates_bytes)
    with patch.object(mod, "MEMORY_SESSIONS_DIR", sessions), patch.object(mod, "UPDATES_TXT", updates), \
         patch.object(mod, "VERSIONS_DIR", versions), patch.object(mod, "is_session_autonomous", lambda: True):
        try:
            return mod.write_outputs("## Session\n\nDid things.\n", "2026-11-29 did things\n", "2026-11-29"), sessions, updates
        except RuntimeError as exc:
            return exc, sessions, updates


def test_summary_refuses_a_cp1252_updates_txt_and_keeps_both_files(env):
    before = ("Updates\n=======\n\n" + ACCENT + "\n").replace("\n", "\r\n").encode("cp1252")
    r, sessions, updates = _render(env, before)
    assert isinstance(r, RuntimeError) and "not UTF-8" in str(r) and "updates.txt" in str(r), r
    assert updates.read_bytes() == before
    assert not (sessions / "2026-11-29.md").exists()  # the day log went back with it (AG64)


def test_summary_still_prepends_to_a_utf16_updates_txt_with_a_mark(env):
    r, sessions, updates = _render(env, b"\xff\xfe" + ("Updates\n=======\n\n" + ACCENT + "\n").encode("utf-16-le"))
    assert isinstance(r, dict), r
    text = updates.read_bytes().decode("utf-8")
    assert ACCENT in text and "did things" in text


# --- curation/weekly_synthesis.py: the draft's archive copy ----------------------------------------------

def test_weekly_draft_archive_keeps_the_drafts_bytes(env, monkeypatch):
    import atlas_plus.curation.weekly_synthesis as mod
    monkeypatch.setattr(mod, "_week_str", lambda: "2026-W48")
    monkeypatch.setattr(mod, "_date_str", lambda: "2026-11-29")
    monkeypatch.setattr(mod, "STATE_DIR", env, raising=False)
    draft = env / "weekly-draft.md"
    before = _cp1252(draft, f"## 2026-11-28\n\n{ACCENT}\n")
    (env / "sessions").mkdir()
    mod.run_weekly_synthesis(draft_file=draft, output_dir=env / "sessions", suggest_facts=False,
                             _call_llm_fn=lambda p: "Focus: one thing.")
    assert (env / "weekly-draft-2026-W48.md").read_bytes() == before


# --- activity.py _trim and sync/store.py _trim_audit -----------------------------------------------------

def _log_bytes(n):
    return b"".join(b'{"n": %d, "w": "caf\xe9"}\n' % i for i in range(n))  # a cp1252 byte in every line


def test_activity_trim_keeps_the_kept_lines_bytes(env, monkeypatch):
    from atlas_plus import activity
    monkeypatch.setattr(activity, "ACTIVITY_MAX_BYTES", 100)
    monkeypatch.setattr(activity, "ACTIVITY_KEEP_LINES", 3)
    p = env / "activity.ndjson"
    raw = _log_bytes(20)
    p.write_bytes(raw)
    activity._trim(p)
    assert p.read_bytes() == b"".join(raw.splitlines(True)[-3:])


def test_sync_audit_trim_keeps_the_kept_lines_bytes(env, monkeypatch):
    from atlas_plus.sync import store
    monkeypatch.setattr(store, "AUDIT_MAX_BYTES", 100)
    monkeypatch.setattr(store, "AUDIT_KEEP_LINES", 3)
    p = env / "audit.jsonl"
    raw = _log_bytes(20)
    p.write_bytes(raw)
    store._trim_audit(p)
    assert p.read_bytes() == b"".join(raw.splitlines(True)[-3:])
