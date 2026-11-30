"""AG153: the note readers and writers that were locked (SEX-053, SEX-043; G26, G27, G28, G29).

A writer that reads a note leniently and writes it back turns every byte that is not UTF-8 into a
replacement character on disk (data loss); a reader that skips the UTF-16 decode misses every word
of a note saved as Notepad's "Unicode". Each test runs the REAL function on a real file.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _cp1252(text: str) -> bytes:
    return text.encode("cp1252")


def _utf16(text: str) -> bytes:
    return text.encode("utf-16")   # with its byte-order mark, as Notepad saves "Unicode"


# --------------------------------------------------------------------------------------------
# G29: brain/research.py _apply_quality_gate rewrites the report it read
# --------------------------------------------------------------------------------------------

def test_quality_gate_refuses_a_cp1252_report_and_keeps_its_bytes(tmp_path, caplog):
    from atlas_plus.brain import research
    rep = tmp_path / "report.md"
    rep.write_bytes(_cp1252("---\ntitle: caf\xe9\nreferences: []\n---\nr\xe9sum\xe9 body\n"))
    before = _sha(rep)
    with caplog.at_level(logging.WARNING, logger=research.log.name):
        research._apply_quality_gate(rep, "")
    assert _sha(rep) == before, "the cp1252 report was rewritten (its accents became replacement characters)"
    assert any("not UTF-8" in r.getMessage() for r in caplog.records)


def test_quality_gate_still_stamps_a_utf8_report(tmp_path):
    from atlas_plus.brain import research
    rep = tmp_path / "report.md"
    rep.write_text("---\ntitle: caf\xe9\nreferences: []\n---\nr\xe9sum\xe9 body\n", encoding="utf-8")
    research._apply_quality_gate(rep, "")
    text = rep.read_text(encoding="utf-8")
    assert "quality_gate_passed: false" in text and "caf\xe9" in text and "�" not in text


def test_quality_gate_reads_a_utf16_report_without_loss(tmp_path):
    from atlas_plus.brain import research
    rep = tmp_path / "report.md"
    rep.write_bytes(_utf16("---\ntitle: caf\xe9\nreferences: []\n---\nr\xe9sum\xe9 body\n"))
    research._apply_quality_gate(rep, "")
    text = rep.read_text(encoding="utf-8")
    assert "quality_gate_passed: false" in text and "caf\xe9" in text and "�" not in text


def test_quality_gate_warning_names_the_users_spelling(tmp_path, caplog, monkeypatch):
    from atlas_plus.brain import research
    monkeypatch.setenv("SEXTANT_RESEARCH_MIN_WORDS", "200")
    rep = tmp_path / "report.md"
    rep.write_text("---\ntitle: t\nreferences: [a]\n---\nshort\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger=research.log.name):
        research._apply_quality_gate(rep, "")
    msgs = [r.getMessage() for r in caplog.records if "word count" in r.getMessage()]
    assert msgs and "SEXTANT_RESEARCH_MIN_WORDS" in msgs[0] and "ATLAS_RESEARCH_MIN_WORDS" not in msgs[0]


# --------------------------------------------------------------------------------------------
# G26: brain/research.py readers (find_similar_research_reports, inject_cross_refs)
# --------------------------------------------------------------------------------------------

def test_inject_cross_refs_finds_the_url_in_a_utf16_reference_note(tmp_path):
    from atlas_plus.brain import research
    mem = tmp_path / "mem"
    (mem / "reference").mkdir(parents=True)
    url = "https://example-org.test/paper"
    (mem / "reference" / "paper.md").write_bytes(_utf16(f"---\ntitle: p\n---\nsee {url}\n"))
    rep = tmp_path / "report.md"
    rep.write_text(f"---\ntitle: r\nreferences:\n  - {url}\n---\nbody\n", encoding="utf-8")
    assert research.inject_cross_refs(rep, memory_root=mem) == 1
    assert "reference/paper.md" in rep.read_text(encoding="utf-8")


def test_find_similar_reports_reads_a_utf16_report(tmp_path, monkeypatch):
    from atlas_plus.brain import research
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "old.md").write_bytes(_utf16(
        "---\ntitle: kubernetes ingress controllers\n---\nbody\n"))
    monkeypatch.setattr(research, "_ATLAS_DIR", tmp_path)
    found = research.find_similar_research_reports("kubernetes ingress controllers")
    assert found, "the UTF-16 report was read as replacement characters and never matched"


# --------------------------------------------------------------------------------------------
# G29: telegram/job_poller.py _write_result appends the Brain result to the ticket it read
# --------------------------------------------------------------------------------------------

def _captured_write_result(jp, tickets=None):
    """The real inner _write_result of _poll_brain_task, taken from its to_thread call on a 'done' reply."""
    resp = MagicMock(status_code=200)
    resp.json = MagicMock(return_value={"status": "done", "result": "the answer"})
    client = MagicMock()

    async def _ret(value):
        return value

    client.get = lambda *a, **k: _ret(resp)
    client.__aenter__ = lambda *a, **k: _ret(client)
    client.__aexit__ = lambda *a, **k: _ret(None)
    captured = {}

    async def capture_to_thread(fn, *args):
        captured["fn"], captured["args"] = fn, args

    async def no_sleep(*a, **k):
        return None

    import asyncio
    import contextlib
    listed = patch("atlas_plus.tickets.store.list_tickets", return_value=tickets) if tickets is not None         else contextlib.nullcontext()   # _poll_brain_task binds list_tickets when it starts
    with listed, patch("httpx.AsyncClient", return_value=client), \
            patch.object(jp.asyncio, "sleep", no_sleep), \
            patch.object(jp.asyncio, "to_thread", capture_to_thread):
        asyncio.run(jp._poll_brain_task("ATL-9", "task-0123456789abcdef", timeout=600))
    return captured["fn"], captured["args"]


def _ticket(mem: Path, raw: bytes) -> Path:
    d = mem / "tickets" / "atl"
    d.mkdir(parents=True)
    f = d / "ATL-9.md"
    f.write_bytes(raw)
    return f


def test_write_result_refuses_a_cp1252_ticket_and_keeps_its_bytes(tmp_path, monkeypatch):
    from atlas_plus.telegram import job_poller as jp
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    f = _ticket(tmp_path / "mem", _cp1252("---\nid: ATL-9\nstatus: todo\n---\n\nr\xe9sum\xe9 du ticket\n"))
    before = _sha(f)
    fn, args = _captured_write_result(jp, [MagicMock(id="ATL-9", body="b")])
    # the status rewrite ahead of it already refuses cp1252; stub it so the append's own read is the one tested
    with patch("atlas_plus.tickets.store.update_ticket_status"):
        fn(*args)
    assert _sha(f) == before, "the cp1252 ticket was rewritten with replacement characters"


def test_write_result_appends_to_a_utf8_ticket_and_keeps_its_line_ends(tmp_path, monkeypatch):
    from atlas_plus.telegram import job_poller as jp
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    f = _ticket(tmp_path / "mem", "---\r\nid: ATL-9\r\nstatus: todo\r\n---\r\n\r\nr\xe9sum\xe9\r\n".encode("utf-8"))
    fn, args = _captured_write_result(jp, [MagicMock(id="ATL-9", body="b")])
    with patch("atlas_plus.tickets.store.update_ticket_status"):
        fn(*args)
    raw = f.read_bytes()
    assert "r\xe9sum\xe9".encode("utf-8") in raw and b"the answer" in raw
    assert b"\r\r\n" not in raw and raw.count(b"\n") == raw.count(b"\r\n")


def test_write_result_end_to_end_leaves_a_cp1252_ticket_untouched(tmp_path, monkeypatch):
    from atlas_plus.telegram import job_poller as jp
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    f = _ticket(tmp_path / "mem", _cp1252("---\nid: ATL-9\ntitle: t\nstatus: todo\n---\n\nr\xe9sum\xe9\n"))
    before = _sha(f)
    fn, args = _captured_write_result(jp)
    fn(*args)   # the real status write and the real append
    assert _sha(f) == before


# --------------------------------------------------------------------------------------------
# G26 item 3: each reader hands back the real text of a UTF-16 note (Notepad's "Unicode")
# --------------------------------------------------------------------------------------------

_NOTE = "---\ntitle: Kestrel plan\nupdated: 2099-01-01\n---\nkestrel body words\n"


def _u16(path: Path, text: str = _NOTE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_utf16(text))
    return path


def test_brain_context_read_head_reads_utf16(tmp_path):
    from atlas_plus.brain import context
    assert "kestrel body words" in context._read_head(_u16(tmp_path / "n.md"), 500)


def test_brain_learning_readers_read_utf16(tmp_path):
    from atlas_plus.brain import learning
    assert "kestrel body words" in learning._read(_u16(tmp_path / "n.md"))
    notes = learning.notes_path(tmp_path)
    _u16(notes, '{"date": "2099-01-01", "title": "kestrel", "text": "t"}\n')
    assert learning._notes_for("2099-01-01", tmp_path) == [{"title": "kestrel", "text": "t", "project": None}]


def test_brain_system_prompt_read_stripped_reads_utf16(tmp_path):
    from atlas_plus.brain import system_prompt
    assert system_prompt._read_stripped(_u16(tmp_path / "n.md")) == "kestrel body words"


def test_dream_mode_readers_read_utf16(tmp_path, monkeypatch):
    from atlas_plus.curation import dream_mode
    note = _u16(tmp_path / "n.md")
    assert dream_mode._read_stripped(note, 200) == "kestrel body words"
    assert dream_mode._parse_frontmatter_title(note) == "Kestrel plan"
    monkeypatch.setattr(dream_mode, "STATE_DIR", tmp_path / "state")
    _u16(tmp_path / "sessions" / "_dream-2099-01-01.md", "---\ncorpus_hash: abc123\n---\n")
    assert dream_mode._previous_corpus_hash(tmp_path) == "abc123"


def test_session_patterns_reads_a_utf16_history(tmp_path, monkeypatch):
    from atlas_plus import session_patterns
    hist = _u16(tmp_path / "_history.md", "## 2099-01-01 - kestrel: a session\n\nbody\n")
    monkeypatch.setattr(session_patterns, "_extract_project_from_title", lambda title: title.split(":")[0])
    assert session_patterns._parse_session_history(hist) == [("2099-01-01", "kestrel")]


def test_session_start_readers_read_utf16(tmp_path, monkeypatch):
    from atlas_plus.hooks import session_start
    assert "kestrel body words" in session_start._read_file(_u16(tmp_path / "n.md"))
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(tmp_path / "mem"))
    _u16(tmp_path / "mem" / "identity" / "house-rules.md", "---\ntitle: r\n---\n- kestrel rule one\n")
    assert "kestrel rule one" in session_start._house_rules()
    monkeypatch.setattr(session_start, "STATE_DIR", tmp_path / "state")
    _u16(tmp_path / "state" / "reports" / "supervisor-2099-01-01.md",
         "# s\n\n## 3. Recommendations\n\n1. kestrel advice\n")
    assert "kestrel advice" in session_start._brain_notes()


def test_memory_agent_readers_read_utf16(tmp_path, monkeypatch):
    from atlas_plus import memory_agent
    monkeypatch.setattr(memory_agent, "MEMORY_ROOT", tmp_path)
    _u16(tmp_path / "decisions" / "d.md",
         "---\ntitle: kestrel decision\nstatus: active\nmade: 2000-01-01\nrevisit_if:\n  - x\n---\nbody\n")
    found = memory_agent.scan_decisions_to_revisit()
    assert len(found) == 1, found


def test_memory_agent_history_and_stale_projects_read_utf16(tmp_path, monkeypatch):
    from datetime import date
    from atlas_plus import memory_agent, project_registry
    monkeypatch.setattr(memory_agent, "MEMORY_ROOT", tmp_path)
    monkeypatch.setattr(project_registry, "known_folder_names", lambda root: ["kestrel"])
    monkeypatch.setattr(project_registry, "load_projects", lambda *a, **k: [])
    monkeypatch.setattr(project_registry, "find_project", lambda *a, **k: None)
    today = date.today().isoformat()
    _u16(tmp_path / "sessions" / "_history.md", f"## {today} - kestrel work\n\nbody\n")
    assert memory_agent._recent_projects_from_history(days=14) == ["kestrel"]
    _u16(tmp_path / "projects" / "kestrel.md", "---\ntitle: k\nupdated: 2000-01-01\n---\nbody\n")
    stale = memory_agent.scan_stale_projects(since_days=14)
    assert [s["project"] for s in stale] == ["kestrel"] and stale[0]["days_old"]


def test_scheduler_quality_backfill_reads_utf16_and_goes_on(tmp_path, monkeypatch, caplog):
    import asyncio
    from atlas_plus.brain import scheduler
    reports = tmp_path / "reports"
    _u16(reports / "a-utf16.md", "---\ntitle: a\nquality_gate_passed: false\n---\nbody\n")
    (reports / "b-utf8.md").write_text("---\ntitle: b\n---\nbody words here\n", encoding="utf-8")
    monkeypatch.setattr(scheduler.atlas_paths, "state_dir", lambda: tmp_path)
    with caplog.at_level(logging.INFO):
        asyncio.run(scheduler._research_quality_daily())
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "scored 1 report(s)" in text, text          # the UTF-8 report after the UTF-16 one is still scored
    assert "1 report(s) have quality_gate_passed=false" in text, text   # the UTF-16 gate flag is seen
    assert "quality_score" in (reports / "b-utf8.md").read_text(encoding="utf-8")


def _review(args, monkeypatch, mem: Path):
    from typer.testing import CliRunner
    from atlas_plus.curation import cli as ccli
    from atlas_plus.mcp.memory_server import config
    monkeypatch.setattr(ccli, "MEMORY_ROOT", mem)
    monkeypatch.setattr(config, "MEMORY_ROOT", mem)
    monkeypatch.setenv("COLUMNS", "200")
    res = CliRunner().invoke(ccli.app, args)
    assert res.exit_code == 0, res.output
    return res.output


def test_review_memory_age_stats_reads_utf16(tmp_path, monkeypatch):
    import json
    _u16(tmp_path / "reference" / "k.md", "---\ntitle: k\nupdated: 2000-01-01\n---\nbody\n")
    out = json.loads(_review(["age-stats", "--json"], monkeypatch, tmp_path))
    assert out["files"]["180d+"] == ["reference/k.md"], out   # not "no-date": its updated: field was read


def test_review_memory_decisions_reads_utf16(tmp_path, monkeypatch):
    _u16(tmp_path / "decisions" / "d.md",
         "---\ntitle: kestrel decision\nstatus: active\nmade: 2000-01-01\nrevisit_if:\n  - x\n---\nbody\n")
    assert "kestrel decision" in _review(["decisions", "--json"], monkeypatch, tmp_path)


def test_review_memory_convergence_reads_utf16(tmp_path, monkeypatch):
    _u16(tmp_path / "reference" / "k.md", "---\ntitle: kestrel\ncontradictions:\n  - other.md\n---\nbody\n")
    assert "other.md" in _review(["convergence", "--json"], monkeypatch, tmp_path)


def test_review_memory_research_index_reads_utf16(tmp_path, monkeypatch):
    _u16(tmp_path / "reports" / "r.md", "---\ntitle: kestrel report\ndate: 2099-01-01\n---\nbody\n")
    out = _review(["research-index", "--dir", str(tmp_path / "reports"), "--json"], monkeypatch, tmp_path)
    assert "kestrel report" in out


def _brain_cli(monkeypatch, tmp_path):
    import io
    from rich.console import Console
    from atlas_plus.brain import cli as bcli
    buf = io.StringIO()
    monkeypatch.setattr(bcli, "console", Console(file=buf, width=200, color_system=None))
    monkeypatch.setattr(bcli.atlas_paths, "state_dir", lambda: tmp_path)
    return bcli, buf


def test_brain_cli_research_index_reads_utf16(tmp_path, monkeypatch):
    bcli, buf = _brain_cli(monkeypatch, tmp_path)
    _u16(tmp_path / "reports" / "r.md", "---\ntitle: kestrel report\ndate: 2099-01-01\n---\nbody\n")
    bcli._show_research_index("")
    assert "kestrel report" in buf.getvalue()


def test_brain_cli_quality_reads_utf16(tmp_path, monkeypatch):
    bcli, buf = _brain_cli(monkeypatch, tmp_path)
    _u16(tmp_path / "reports" / "r.md", "---\ntitle: r\ntopic: kestrel\nquality_score: 0.2\n---\nbody\n")
    bcli._show_quality("kestrel")
    assert "(1 reports)" in buf.getvalue(), buf.getvalue()


def test_brain_cli_queue_research_reads_a_utf16_topics_file(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from atlas_plus.brain import tasks
    bcli, buf = _brain_cli(monkeypatch, tmp_path)
    made = []
    monkeypatch.setattr(tasks, "create_task",
                        lambda **kw: made.append(kw["instruction"]) or SimpleNamespace(task_id=f"t{len(made)}"))
    topics = _u16(tmp_path / "topics.txt", "# a comment\nkestrel nesting\nfalcon flight\n")
    bcli._queue_research_bulk(str(topics))
    assert made == ["Research gap: kestrel nesting", "Research gap: falcon flight"]


def _tg(fn_name, args, monkeypatch, tmp_path):
    import asyncio
    from unittest.mock import AsyncMock
    pytest.importorskip("telegram")   # the optional [telegram] extra
    from atlas_plus.telegram import commands
    from atlas_plus.curation import cli as ccli
    monkeypatch.setattr(commands.atlas_paths, "state_dir", lambda: tmp_path)
    monkeypatch.setattr(ccli, "MEMORY_ROOT", tmp_path)
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    update.effective_user.id = 1
    context = MagicMock()
    context.args = args
    asyncio.run(getattr(commands, fn_name)(update, context))
    return " ".join(str(c.args[0]) for c in update.message.reply_text.call_args_list if c.args)


def test_telegram_decisions_reads_utf16(tmp_path, monkeypatch):
    _u16(tmp_path / "decisions" / "d.md", "---\ntitle: kestrel decision\nmade: 2000-01-01\n---\nbody\n")
    assert "kestrel decision" in _tg("cmd_decisions", [], monkeypatch, tmp_path)


def test_telegram_research_index_reads_utf16(tmp_path, monkeypatch):
    _u16(tmp_path / "reports" / "r.md", "---\ntitle: kestrel report\ndate: 2099-01-01\n---\nbody\n")
    assert "kestrel report" in _tg("cmd_research_index", [], monkeypatch, tmp_path)


def test_telegram_research_quality_reads_utf16(tmp_path, monkeypatch):
    _u16(tmp_path / "reports" / "kestrel-r.md", "---\ntitle: r\ntopic: kestrel\nquality_score: 0.2\n---\nbody\n")
    out = _tg("cmd_research_quality", ["kestrel"], monkeypatch, tmp_path)
    assert "kestrel" in out and "No reports" not in out and "0.2" in out, out


# --------------------------------------------------------------------------------------------
# G27: web/app.py, the editor's "is this an edit?" compare of a UTF-16 note
# --------------------------------------------------------------------------------------------

def _web(monkeypatch, mem):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from atlas_plus.web import app as webapp
    monkeypatch.setattr(webapp, "_ALLOW_NO_AUTH", True, raising=False)
    monkeypatch.setattr(webapp, "API_KEY", "", raising=False)
    monkeypatch.setattr(webapp, "BRAIN_URL", "http://127.0.0.1:9", raising=False)
    monkeypatch.setattr(webapp, "MEMORY_ROOT", mem)
    monkeypatch.setattr(webapp, "_PANEL_CACHE", {}, raising=False)
    return webapp, TestClient(webapp.app)   # without `with`: the MCP session manager starts once per process


def test_editor_save_of_an_unchanged_utf16_note_is_no_change(tmp_path, monkeypatch):
    mem = tmp_path / "mem"
    note = mem / "reference" / "notepad.md"
    note.parent.mkdir(parents=True)
    note.write_bytes(_utf16("# Notepad note\r\n\r\nkestrel fact\r\n"))
    before = _sha(note)
    webapp, c = _web(monkeypatch, mem)
    # the editor's raw load refuses a UTF-16 note (415, MN29); an API caller posts the note's own text
    shown = "# Notepad note\n\nkestrel fact\n"
    assert "kestrel fact" in c.get("/api/memory/file", params={"path": "reference/notepad.md"}).text
    assert webapp._same_bytes_as_disk(shown, "reference/notepad.md")
    r = c.post("/api/memory/file", json={"path": "reference/notepad.md", "content": shown})
    assert r.status_code == 200, r.text
    assert r.json().get("unchanged") is True, r.json()
    assert _sha(note) == before, "an unedited UTF-16 note was rewritten as UTF-8"


# --------------------------------------------------------------------------------------------
# G28 item 4: a message that names a setting uses the spelling the user typed (SEX-043)
# --------------------------------------------------------------------------------------------

def _sextant(monkeypatch, name: str, value: str) -> None:
    """The user typed SEXTANT_<NAME>; the product adopts it as it does at import."""
    from atlas_plus import _envnames
    monkeypatch.setenv("SEXTANT_" + name, value)
    monkeypatch.delenv("ATLAS_" + name, raising=False)
    _envnames.adopt_one("ATLAS_" + name)


def test_spend_price_warning_names_the_sextant_spelling(monkeypatch, caplog):
    from atlas_plus.brain import spend
    _sextant(monkeypatch, "MODEL_PRICES", "not json")
    with caplog.at_level(logging.WARNING, logger=spend.log.name):
        spend.price_table()
    msgs = [r.getMessage() for r in caplog.records if "price data" in r.getMessage()]
    assert msgs and "SEXTANT_MODEL_PRICES" in msgs[0] and "ATLAS_MODEL_PRICES" not in msgs[0], msgs


def test_scheduler_catchup_off_names_the_sextant_spelling(monkeypatch, caplog):
    from atlas_plus.brain import scheduler
    _sextant(monkeypatch, "SCHEDULER_CATCHUP", "off")
    with caplog.at_level(logging.INFO, logger=scheduler.log.name):
        assert scheduler._schedule_catchup(MagicMock(), {}) == []
    msgs = [r.getMessage() for r in caplog.records if "catch-up disabled" in r.getMessage()]
    assert msgs and "SEXTANT_SCHEDULER_CATCHUP=off" in msgs[0] and "ATLAS_" not in msgs[0], msgs


@pytest.mark.parametrize("missing,typed", [("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_USERS"),
                                           ("TELEGRAM_ALLOWED_USERS", "TELEGRAM_BOT_TOKEN")])
def test_telegram_bot_missing_setting_names_the_sextant_spelling(monkeypatch, capsys, missing, typed):
    from atlas_plus.telegram import bot
    _sextant(monkeypatch, typed, "12345")
    monkeypatch.setattr(bot, "BOT_TOKEN", "" if missing == "TELEGRAM_BOT_TOKEN" else "x")
    monkeypatch.setattr(bot, "ALLOWED_USERS", set() if missing == "TELEGRAM_ALLOWED_USERS" else {1})
    monkeypatch.setattr(bot.sys, "argv", ["sextant-telegram-bot"])
    with pytest.raises(SystemExit) as exc:
        bot.main()
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert f"SEXTANT_{missing} is not set" in err and f"export SEXTANT_{missing}=" in err, err
    assert f"ATLAS_{missing}" not in err, err


def test_brain_cli_autonomous_off_names_the_sextant_spelling(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from atlas_plus.brain import task_facts
    from atlas_plus.mcp.memory_server.tools import remember
    bcli, buf = _brain_cli(monkeypatch, tmp_path)
    _sextant(monkeypatch, "AUTONOMOUS", "off")
    fact = SimpleNamespace(id="abcdef123456", scope_hint="feedback", fact_text="t")
    monkeypatch.setattr(task_facts, "list_pending_facts", lambda limit=100: [fact])
    monkeypatch.setattr(task_facts, "approve_fact", lambda **kw: {"ok": False, "error": "autonomous mode is off"})
    bcli._approve_fact("abcdef")
    monkeypatch.setattr(remember, "memory_remember", lambda **kw: {"ok": False, "error": "autonomous mode is off"})
    bcli._save_fact("feedback a fact")
    out = buf.getvalue()
    assert out.count("SEXTANT_AUTONOMOUS is off") == 2 and "ATLAS_AUTONOMOUS" not in out, out


def test_brain_cli_digest_and_plan_name_the_sextant_spelling(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from atlas_plus.brain import tasks, dispatcher
    from atlas_plus.tickets import store
    bcli, buf = _brain_cli(monkeypatch, tmp_path)
    _sextant(monkeypatch, "DIGEST_RESULTS", "off")
    monkeypatch.setattr(tasks, "get_task", lambda tid: SimpleNamespace(status="done", result_digest=None, result="r"))
    bcli._show_digest("task-1")
    eligible = SimpleNamespace(id="ATL-1", title="t", priority="high", assignee="claude-code", status="todo")
    monkeypatch.setattr(store, "list_tickets", lambda *a, **k: [eligible])
    monkeypatch.setattr(dispatcher, "is_dispatch_enabled", lambda: False)
    bcli._show_plan(10)
    out = buf.getvalue()
    assert "SEXTANT_DIGEST_RESULTS=on" in out and "SEXTANT_TICKET_DISPATCH=on" in out, out
    assert "ATLAS_" not in out, out
