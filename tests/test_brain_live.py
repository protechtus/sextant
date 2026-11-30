"""The live Brain view (web/brain_live.py): what its routes answer in each state.

Every test drives the real routes of the dashboard against a job store built in a temp folder and
checks the outcome a reader of the page would see: running, idle, a late and a lost heartbeat,
Brain unreachable, a scheduler that is not ticking, no store at all. The two HTTP probes are the
only thing replaced (no Brain or Ollama runs in a test). Nothing here pins source text.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

# Mirror test_web_app.py env EXACTLY so the app's auth constant matches no matter which test module
# imports the app first.
_TEST_KEY = "test-key-abc"
os.environ.setdefault("ATLAS_WEB_API_KEY", _TEST_KEY)
os.environ.setdefault("ATLAS_BRAIN_URL", "http://127.0.0.1:9999")
os.environ.setdefault("ATLAS_BRAIN_API_KEY", "brain-key")
os.environ.setdefault("ATLAS_MCP_TOKEN", "mcp-token")
AUTH = {"Authorization": f"Bearer {_TEST_KEY}"}

from fastapi.testclient import TestClient  # noqa: E402

from atlas_plus.web import brain_live  # noqa: E402
from atlas_plus.web.app import app  # noqa: E402


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _ago(**kw) -> str:
    return _iso(datetime.now(timezone.utc) - timedelta(**kw))


def _ahead(**kw) -> str:
    return _iso(datetime.now(timezone.utc) + timedelta(**kw))


# The store as an install that predates the newest columns has it (no job_id, no run_started_at):
# the view must read that one too.
_SCHEMA = """
CREATE TABLE brain_tasks (
    task_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, instruction TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
    result TEXT, error TEXT, kind TEXT NOT NULL DEFAULT 'agent', priority INTEGER NOT NULL DEFAULT 5,
    agent TEXT, attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 3,
    lease_owner TEXT, lease_expires_at TEXT, heartbeat_at TEXT, artifact_path TEXT);
CREATE TABLE scheduler_runs (job_id TEXT PRIMARY KEY, last_run_at TEXT NOT NULL, outcome TEXT NOT NULL,
    error TEXT, run_count INTEGER NOT NULL DEFAULT 1);
CREATE TABLE brain_proposals (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, source TEXT NOT NULL,
    kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, payload TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending', reviewed_at TEXT, result TEXT);
CREATE TABLE spend_log (ts REAL NOT NULL, day TEXT NOT NULL, session_id TEXT, model TEXT,
    prompt_tokens INTEGER NOT NULL DEFAULT 0, completion_tokens INTEGER NOT NULL DEFAULT 0);
"""


class Store:
    def __init__(self, state: Path):
        self.state = state
        self.db = state / "state.sqlite"
        con = sqlite3.connect(self.db)
        con.executescript(_SCHEMA)
        con.commit()
        con.close()

    def task(self, task_id: str, kind: str = "dream", status: str = "done", **cols) -> None:
        row = {"task_id": task_id, "session_id": "s", "instruction": f"Run the {kind} job.", "kind": kind,
               "status": status, "created_at": _ago(minutes=30), "attempts": 1, "max_attempts": 3}
        row.update(cols)
        con = sqlite3.connect(self.db)
        con.execute(f"INSERT INTO brain_tasks ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
        con.commit()
        con.close()

    def job(self, job_id: str, last_run_at: str, outcome: str = "ok") -> None:
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO scheduler_runs (job_id, last_run_at, outcome) VALUES (?,?,?)", (job_id, last_run_at, outcome))
        con.commit()
        con.close()

    def proposal(self, pid: str, title: str, body: str, created_at: str) -> None:
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO brain_proposals (id, created_at, source, kind, title, body) VALUES (?,?,?,?,?,?)",
                    (pid, created_at, "supervisor-test", "ticket", title, body))
        con.commit()
        con.close()


class Remote:
    """What the two probes would have found; a test sets it and the routes read it."""

    def __init__(self):
        self.brain = {"reachable": True, "status": "ok", "backend": "ok", "error": None,
                      "scheduler_running": True, "jobs": []}
        self.model = {"reachable": True, "loaded": [{"name": "test-model:7b", "bytes": 1, "vram_bytes": 1,
                                                     "expires_at": None}], "error": None}

    def down(self) -> None:
        self.brain = {"reachable": False, "status": None, "backend": None, "error": "no answer (ConnectError)",
                      "scheduler_running": None, "jobs": None}


@pytest.fixture()
def world(tmp_path, monkeypatch):
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.setenv("ATLAS_STATE_DIR", str(state))
    remote = Remote()

    async def fake_brain(url, headers):
        return dict(remote.brain)

    async def fake_ollama(url):
        return dict(remote.model)

    monkeypatch.setattr(brain_live, "_probe_brain", fake_brain)
    monkeypatch.setattr(brain_live, "_probe_ollama", fake_ollama)
    monkeypatch.setattr(brain_live, "operator_queue", lambda: {"count": 2, "ready": 1})
    brain_live.reset_cache()
    client = TestClient(app, raise_server_exceptions=False)

    def snapshot() -> dict:
        brain_live._cache["fast"] = None   # each call is a fresh read, as after the one second cache
        for probe in brain_live._PROBES:
            probe._value = None            # and a fresh probe; what the probe remembers stays
        r = client.get("/api/brain-live/snapshot", headers=AUTH)
        assert r.status_code == 200, r.text
        return r.json()

    yield type("World", (), {"state": state, "remote": remote, "client": client, "snapshot": staticmethod(snapshot),
                             "new_store": staticmethod(lambda: Store(state))})
    brain_live.reset_cache()


# ---------------------------------------------------------------------------
# the states of the page
# ---------------------------------------------------------------------------

def test_idle_names_the_next_job_and_what_just_happened(world):
    st = world.new_store()
    st.task("task-aaa111", kind="dream", status="done", started_at=_ago(minutes=20), finished_at=_ago(minutes=18),
            result="Dream written.")
    st.job("dream", _ago(minutes=31))
    st.job("sla-check", _ago(minutes=3))
    world.remote.brain["jobs"] = [{"id": "dream", "next_run": _ahead(hours=23, minutes=29)},
                                  {"id": "sla-check", "next_run": _ahead(minutes=2)}]
    d = world.snapshot()
    assert d["state"] == "idle"
    assert d["now"]["running"] == []
    # the housekeeping job fires sooner, but the event the reader waits for is the dream
    assert d["now"]["next_job"]["id"] == "dream"
    assert d["now"]["next_tick"]["id"] == "sla-check"
    assert d["now"]["next_tick"]["every_seconds"] == 300
    assert "dream" in d["headline"]
    assert [t["task_id"] for t in d["river"]["tasks"]] == ["task-aaa111"]
    assert d["river"]["tasks"][0]["duration_seconds"] == pytest.approx(120, abs=2)
    assert d["model"]["loaded"][0]["name"] == "test-model:7b"
    assert d["next"]["source"] == "brain"
    job = next(j for j in d["next"]["jobs"] if j["id"] == "dream")
    assert job["outcome"] == "ok" and job["last_task"]["task_id"] == "task-aaa111"


def test_running_task_shows_its_pulse_and_its_artifact_folder(world):
    st = world.new_store()
    st.task("task-run001", kind="temporal_build", status="running", agent="local", started_at=_ago(seconds=75),
            heartbeat_at=_ago(seconds=12), lease_owner="worker-1", lease_expires_at=_ahead(seconds=288),
            instruction="Rebuild the temporal graph.\nSecond line that must not show.")
    folder = world.state / "brain" / "artifacts" / "task-run001"
    folder.mkdir(parents=True)
    (folder / "progress.log").write_text("pass 1\npass 2\npass 3\n", encoding="utf-8")
    d = world.snapshot()
    assert d["state"] == "working"
    assert "1 task" in d["headline"]
    (t,) = d["now"]["running"]
    assert t["kind"] == "temporal_build" and t["agent"] == "local"
    assert t["attempts"] == 1 and t["max_attempts"] == 3
    assert "\n" not in t["instruction"] and t["instruction"].startswith("Rebuild the temporal graph.")
    assert 70 <= t["elapsed_seconds"] <= 90
    assert t["pulse"]["state"] == "on_time" and 10 <= t["pulse"]["age_seconds"] <= 20
    assert t["artifact"]["files"][0]["name"] == "progress.log"
    assert t["artifact"]["tail"]["lines"][-1] == "pass 3"
    assert d["health"]["workers"] == [{"worker_id": "worker-1", "running_tasks": 1, "last_heartbeat": t["heartbeat_at"]}]
    assert d["now"]["stuck"] == []


def test_a_job_that_writes_its_artifact_at_the_end_shows_an_empty_folder_not_progress(world):
    st = world.new_store()
    st.task("task-run002", status="running", started_at=_ago(seconds=30), heartbeat_at=_ago(seconds=5),
            lease_owner="worker-1", lease_expires_at=_ahead(seconds=295))
    (t,) = world.snapshot()["now"]["running"]
    assert t["artifact"] == {"exists": False, "files": [], "tail": None, "total_bytes": 0}


def test_late_heartbeat_reads_late_while_the_lease_still_holds(world):
    st = world.new_store()
    st.task("task-late01", status="running", started_at=_ago(minutes=5), heartbeat_at=_ago(seconds=140),
            lease_owner="worker-1", lease_expires_at=_ahead(seconds=160))
    d = world.snapshot()
    (t,) = d["now"]["running"]
    assert t["pulse"]["state"] == "late"
    assert t["pulse"]["late_after_seconds"] == 90.0     # one and a half heartbeats of 60 s
    assert d["state"] == "working" and d["now"]["stuck"] == []
    assert d["health"]["stale_leases"] == 0


def test_lost_heartbeat_is_named_as_stuck(world):
    st = world.new_store()
    st.task("task-lost01", kind="reflexion_loop", status="running", started_at=_ago(minutes=20),
            heartbeat_at=_ago(minutes=9), lease_owner="worker-1", lease_expires_at=_ago(minutes=4))
    d = world.snapshot()
    assert d["now"]["running"][0]["pulse"]["state"] == "lost"
    assert "heartbeat" in d["headline"] and "stopped" in d["headline"]
    assert d["now"]["stuck"][0] == {"task_id": "task-lost01", "kind": "reflexion_loop", "why": "heartbeat_lost",
                                    "since": d["now"]["running"][0]["heartbeat_at"]}
    assert d["health"]["stale_leases"] == 1


def test_a_task_without_a_lease_is_not_called_late(world):
    """A task that runs inside the Brain server records one heartbeat at the start and none after."""
    st = world.new_store()
    st.task("task-inline1", status="running", started_at=_ago(minutes=10), heartbeat_at=_ago(minutes=10))
    d = world.snapshot()
    assert d["now"]["running"][0]["pulse"]["state"] == "unleased"
    assert d["now"]["stuck"] == [] and d["health"]["stale_leases"] == 0


def test_brain_unreachable_says_since_when_and_keeps_reading_the_store(world):
    st = world.new_store()
    st.task("task-bbb222", status="done", started_at=_ago(hours=2), finished_at=_ago(hours=2))
    st.job("dream", _ago(hours=2))
    world.remote.brain["jobs"] = [{"id": "dream", "next_run": _ahead(hours=22)}]
    up = world.snapshot()
    assert up["brain"]["reachable"] is True and up["brain"]["unreachable_since"] is None

    world.remote.down()
    first = world.snapshot()
    assert first["state"] == "unreachable"
    assert first["brain"]["reachable"] is False
    assert first["brain"]["unreachable_since"] is not None
    assert first["brain"]["last_ok_at"] == up["brain"]["checked_at"]
    assert first["brain"]["never_seen"] is False
    # the store is still read, and the schedule falls back to the ledger: no next run is invented
    assert [t["task_id"] for t in first["river"]["tasks"]] == ["task-bbb222"]
    assert first["next"]["source"] == "ledger"
    assert first["now"]["next_job"] is None
    assert all(j["next_run"] is None for j in first["next"]["jobs"])

    second = world.snapshot()
    assert second["brain"]["unreachable_since"] == first["brain"]["unreachable_since"]   # "since" does not move

    world.remote.__init__()
    back = world.snapshot()
    assert back["state"] == "idle" and back["brain"]["unreachable_since"] is None


def test_brain_never_seen_is_said_as_such(world):
    world.new_store()
    world.remote.down()
    d = world.snapshot()
    assert d["state"] == "unreachable" and d["brain"]["never_seen"] is True and d["brain"]["last_ok_at"] is None


def test_stale_when_the_scheduler_is_not_running(world):
    st = world.new_store()
    st.job("dream", _ago(hours=3))
    world.remote.brain.update({"scheduler_running": False, "jobs": []})
    d = world.snapshot()
    assert d["state"] == "stale" and "scheduler is not running" in d["headline"]


def test_stale_when_the_ledger_has_been_quiet_for_more_than_a_day(world):
    st = world.new_store()
    st.job("db-backup", _ago(hours=40))
    d = world.snapshot()
    assert d["state"] == "stale"
    assert d["store"]["scheduler_quiet_seconds"] > 26 * 3600
    assert d["store"]["last_scheduler_write"] is not None


def test_no_store_is_a_designed_answer_not_an_error(world):
    d = world.snapshot()
    assert d["state"] == "no_store"
    assert d["store"] == {"ok": False, "exists": False, "error": None, "last_scheduler_write": None,
                          "last_task_change": None, "scheduler_quiet_seconds": None}
    assert d["river"]["tasks"] == [] and d["now"]["running"] == []


def test_a_file_that_is_not_a_job_store_reads_as_no_store(world):
    (world.state / "state.sqlite").write_bytes(b"this is not a database at all, " * 40)
    d = world.snapshot()
    assert d["state"] == "no_store" and d["store"]["exists"] is True and d["store"]["ok"] is False
    assert "could not be read" in d["store"]["error"]


# ---------------------------------------------------------------------------
# just happened, wants you, health
# ---------------------------------------------------------------------------

def test_a_retry_storm_reads_as_one_cause(world):
    st = world.new_store()
    for i in range(4):
        st.task(f"task-f00d{i:04d}", kind="curation_report", status="failed", attempts=3,
                started_at=_ago(hours=5 - i), finished_at=_ago(hours=5 - i),
                error=f"Curation failed: C:\\state\\brain\\artifacts\\task-f00d{i:04d}\\curation.md after {30 + i}s")
    st.task("task-other001", kind="dream", status="failed", started_at=_ago(hours=1), finished_at=_ago(hours=1),
            error="git clone failed: timed out after 300s")
    st.task("task-fine0001", kind="dream", status="done", started_at=_ago(minutes=50), finished_at=_ago(minutes=49))
    d = world.snapshot()
    groups = d["river"]["failure_groups"]
    assert [g["count"] for g in groups] == [4, 1]
    assert groups[0]["kinds"] == ["curation_report"] and groups[0]["attempts"] == 12
    assert groups[0]["latest_task_id"] == "task-f00d0003"
    assert "task-f00d" not in groups[0]["cause"] and "<path>" in groups[0]["cause"]
    # every one of the four used all its attempts: each is named as stuck
    assert sum(1 for s in d["now"]["stuck"] if s["why"] == "retries_used_up") == 4


def test_wants_you_counts_and_newest_three(world):
    st = world.new_store()
    for i in range(5):
        st.proposal(f"p{i}", f"Proposal number {i}", f"Reason sentence number {i} is right here. A second sentence.",
                    _ago(hours=10 - i))
    (world.state / "brain" / "digests").mkdir(parents=True)
    (world.state / "brain" / "digests" / "2026-11-26.md").write_text("---\ntitle: d\n---\n# Digest\nNineteen entries.\n", encoding="utf-8")
    (world.state / "_dream-2026-11-28.md").write_text("# Dream\n" + "word " * 900, encoding="utf-8")
    d = world.snapshot()
    w = d["wants"]
    assert w["proposals"]["pending"] == 5
    assert [p["id"] for p in w["proposals"]["newest"]] == ["p4", "p3", "p2"]
    assert w["proposals"]["newest"][0]["reason"] == "Reason sentence number 4 is right here."
    assert w["operator"] == {"count": 2, "ready": 1}
    assert w["pending_facts"] is None           # this store has no such table: unknown, not zero
    assert w["digest"]["excerpt"].startswith("# Digest") and w["digest"]["truncated"] is False
    assert w["dream"]["name"] == "_dream-2026-11-28.md" and w["dream"]["truncated"] is True
    assert w["supervisor"] is None


def test_health_adds_up_the_week_and_rebuilds_the_queue(world):
    st = world.new_store()
    for i in range(3):
        st.task(f"task-ok{i}", kind="dream", status="done", created_at=_ago(hours=3, minutes=10),
                started_at=_ago(hours=3), finished_at=_ago(hours=2, minutes=50))
    st.task("task-bad", kind="dream", status="failed", created_at=_ago(hours=3), started_at=_ago(hours=3),
            finished_at=_ago(hours=3), error="boom")
    st.task("task-wait", kind="agent", status="pending", created_at=_ago(minutes=45))
    con = sqlite3.connect(st.db)
    con.execute("INSERT INTO spend_log VALUES (?,?,?,?,?,?)", (datetime.now(timezone.utc).timestamp() - 60, "2026-11-29", "s", "m", 1000, 200))
    con.commit()
    con.close()
    d = world.snapshot()
    h = d["health"]
    assert h["success"] == {"days": 7, "done": 3, "not_done": 1, "rate": 0.75}
    dream = next(k for k in h["by_kind"] if k["kind"] == "dream")
    assert (dream["done"], dream["failed"], dream["total"], dream["success_rate"]) == (3, 1, 4, 0.75)
    q = h["queue_series"]
    assert len(q["waiting"]) == len(q["running"]) == 96
    assert max(q["running"]) == 3                 # the three ran side by side
    assert q["waiting"][-1] == 1 and q["running"][-1] == 0   # one task still waits now, none runs
    assert h["spend"]["prompt_tokens"] == 1000 and h["spend"]["turns"] == 1
    # the task that has waited more than half an hour is named
    assert {"task_id": "task-wait", "kind": "agent", "why": "waiting_long"}.items() <= d["now"]["stuck"][0].items()
    assert d["state"] == "idle" and "wait" in d["headline"]


# ---------------------------------------------------------------------------
# the view never writes, and its routes are guarded like the rest
# ---------------------------------------------------------------------------

def test_the_view_cannot_write_to_the_job_store(world):
    st = world.new_store()
    st.task("task-ccc333", status="running", started_at=_ago(seconds=20), heartbeat_at=_ago(seconds=3),
            lease_owner="w", lease_expires_at=_ahead(seconds=297))
    before = (st.db.read_bytes(), sorted(p.name for p in world.state.iterdir()))
    world.snapshot()
    world.snapshot()
    assert (st.db.read_bytes(), sorted(p.name for p in world.state.iterdir())) == before
    con = brain_live._connect_ro(st.db)
    try:
        with pytest.raises(sqlite3.OperationalError):
            con.execute("UPDATE brain_tasks SET status='done'")
    finally:
        con.close()


def test_data_routes_need_the_session_and_the_script_does_not(world):
    world.new_store()
    assert world.client.get("/api/brain-live/snapshot").status_code == 401
    assert world.client.get("/api/brain-live/stream?once=1").status_code == 401
    js = world.client.get("/static/brain-live.js")
    assert js.status_code == 200 and js.headers["content-type"].startswith("text/javascript")
    assert b"EventSource" in js.content


def test_stream_sends_a_snapshot_as_one_event(world):
    st = world.new_store()
    st.task("task-ddd444", status="done", started_at=_ago(minutes=5), finished_at=_ago(minutes=4))
    r = world.client.get("/api/brain-live/stream?once=1", headers=AUTH)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = [ln for ln in r.text.splitlines() if ln.startswith("data: ")]
    assert len(events) == 1
    d = json.loads(events[0][6:])
    assert d["river"]["tasks"][0]["task_id"] == "task-ddd444"


def test_the_dashboard_page_carries_the_tab_once_and_the_csp_allows_its_script(world):
    r = world.client.get("/", headers=AUTH)
    assert r.status_code == 200
    page = r.text
    assert page.count('id="tabbtn-brain"') == 1 and page.count('id="tab-brain"') == 1
    assert page.index('id="tabbtn-brain"') < page.index('id="tabbtn-chat"')
    assert '<script src="/static/brain-live.js?v=' in page
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "connect-src 'self'" in csp   # same origin only: nothing new is allowed in
    # the shell is a designed loading state, and it carries no data of its own
    assert "Reading the job store..." in page


# ---------------------------------------------------------------------------
# the pure parts
# ---------------------------------------------------------------------------

def test_pulse_thresholds():
    now = datetime(2026, 11, 29, 8, 0, 0, tzinfo=timezone.utc)
    hb = lambda s: now - timedelta(seconds=s)   # noqa: E731
    lease = now + timedelta(seconds=120)
    assert brain_live.pulse_state(hb(89), "w", lease, now, interval=60)["state"] == "on_time"
    assert brain_live.pulse_state(hb(91), "w", lease, now, interval=60)["state"] == "late"
    assert brain_live.pulse_state(hb(91), "w", now - timedelta(seconds=1), now, interval=60)["state"] == "lost"
    assert brain_live.pulse_state(hb(301), "w", None, now, interval=60)["state"] == "lost"
    assert brain_live.pulse_state(None, "w", lease, now, interval=60)["state"] == "none"
    assert brain_live.pulse_state(hb(900), None, None, now, interval=60)["state"] == "unleased"


def test_failure_cause_folds_paths_ids_and_numbers():
    a = brain_live.failure_cause("Dream failed: D:\\work\\state\\brain\\artifacts\\task-58c1283f8fe0\\dream.md")
    b = brain_live.failure_cause("Dream failed: /home/u/.atlas/brain/artifacts/task-1dd240503052/dream.md")
    assert a == b == "Dream failed: <path>"
    assert brain_live.failure_cause("git clone failed: timed out after 300s") == \
        brain_live.failure_cause("git clone failed: timed out after 15s")
    assert brain_live.failure_cause(None, None) == "no error text recorded"
    assert brain_live.failure_cause("first line\nsecond line") == "first line"


def test_artifact_view_refuses_a_task_id_that_is_a_path(tmp_path):
    outside = tmp_path / "secret"
    outside.mkdir()
    (outside / "x.log").write_text("do not show", encoding="utf-8")
    root = tmp_path / "artifacts"
    root.mkdir()
    now = datetime.now(timezone.utc)
    for bad in ("../secret", "..\\secret", "", "a/b"):
        assert brain_live.artifact_view(root, bad, now)["exists"] is False
