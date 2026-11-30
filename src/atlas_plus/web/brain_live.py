"""Brain, visible: the live Brain view of the dashboard (Helm).

One tab that answers at a glance, from real data only: is Brain alive, what is it doing this
second, what did it just finish, what is next, what is stuck, what does it want from the operator.

Where the data comes from (all of it read-only):

  * the job store ``<state>/state.sqlite`` (tables ``brain_tasks``, ``scheduler_runs``,
    ``brain_proposals``, ``pending_facts``, ``spend_log``), opened with ``mode=ro`` so this view can
    never write to it, change its schema or hold a write lock;
  * the task artifact folders ``<state>/brain/artifacts/<task_id>/`` (which files exist, how big,
    the last lines of a text file);
  * the newest digest, dream and supervisor report, as short excerpts;
  * two small HTTP probes: the Brain server (``/health`` and ``/scheduler/jobs``) and Ollama
    (``/api/ps``: which model is in memory now).

Nothing here is invented or smoothed. A value this view cannot know is ``None`` and the page says so.

Seam: ``collect_local`` (disk only, pure enough to test against a fixture store), ``RemoteProbe``
(the two HTTP probes, cached, remembers since when Brain stopped answering), ``assemble`` (one
state word and one plain sentence), ``build_router`` (the routes), ``tab_button`` / ``tab_html``
(the markup the dashboard shell includes). The drawing lives in ``static/brain-live.js``.
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import json
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

RIVER_HOURS = 48
QUEUE_STEP_SECONDS = 1800
SUCCESS_DAYS = 7
DEFAULT_LEASE_SECONDS = 300          # brain.tasks._DEFAULT_LEASE_SECONDS
STALE_LEDGER_SECONDS = 26 * 3600     # a daily job always exists (db-backup): a quieter ledger is not ticking
LONG_WAIT_SECONDS = 30 * 60
REPEATER_MAX_SECONDS = 6 * 3600      # a job that fires more often than this is housekeeping, not an event
_TERMINAL = ("done", "failed", "blocked")
_TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
_TEXT_SUFFIXES = (".log", ".txt", ".md", ".jsonl", ".out", ".json")


def heartbeat_interval_seconds() -> int:
    """The worker's heartbeat cadence (the same variable the worker reads; 60 s by default)."""
    try:
        return max(1, int(os.environ.get("ATLAS_WORKER_HEARTBEAT_INTERVAL", "60")))
    except ValueError:
        return 60


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except (ValueError, TypeError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _one_line(text: Any, limit: int = 160) -> str:
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[: limit - 3].rstrip() + "..."


def _seconds(a: Optional[datetime], b: Optional[datetime]) -> Optional[float]:
    if a is None or b is None:
        return None
    return round((b - a).total_seconds(), 1)


def _connect_ro(db_path: Path) -> sqlite3.Connection:
    """Open the job store read-only. ``mode=ro`` refuses every write, including a schema change."""
    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True, timeout=2.0)
    conn.row_factory = sqlite3.Row
    return conn


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


# ---------------------------------------------------------------------------
# NOW: the pulse and the artifact folder
# ---------------------------------------------------------------------------

def pulse_state(heartbeat_at: Optional[datetime], lease_owner: Optional[str],
                lease_expires_at: Optional[datetime], now: datetime,
                interval: Optional[int] = None, lease: int = DEFAULT_LEASE_SECONDS) -> dict:
    """How the lease heartbeat of a running task reads right now.

    on_time   a heartbeat arrived within one and a half intervals
    late      the heartbeat is overdue, the lease still holds (amber)
    lost      the lease has expired, or no heartbeat for a whole lease (red)
    unleased  no worker holds a lease: the task runs inside the Brain server, which records one
              heartbeat at the start and none after, so its age says nothing
    none      a lease without any heartbeat on record
    """
    interval = interval or heartbeat_interval_seconds()
    age = _seconds(heartbeat_at, now)
    late_after = round(interval * 1.5, 1)
    out = {"state": "none", "age_seconds": age, "interval_seconds": interval,
           "late_after_seconds": late_after, "lease_seconds": lease}
    if not lease_owner:
        out["state"] = "unleased"
    elif heartbeat_at is None:
        out["state"] = "none"
    elif (lease_expires_at is not None and lease_expires_at <= now) or (age is not None and age > lease):
        out["state"] = "lost"
    elif age is not None and age > late_after:
        out["state"] = "late"
    else:
        out["state"] = "on_time"
    return out


def _tail_lines(path: Path, max_bytes: int = 4096, max_lines: int = 6) -> list[str]:
    """The last lines of a file the product wrote (an artifact or a log), read as bytes."""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - max_bytes))
            raw = fh.read(max_bytes)
    except OSError:
        return []
    lines = [ln.rstrip() for ln in raw.decode("utf-8", "replace").splitlines() if ln.strip()]
    if size > max_bytes and lines:
        lines = lines[1:]  # the first line of the window is probably cut in half
    return [ln if len(ln) <= 200 else ln[:197] + "..." for ln in lines[-max_lines:]]


def artifact_view(artifacts_root: Path, task_id: str, now: datetime) -> dict:
    """What is honestly visible in a task's artifact folder: the files, their size and age, and the
    last lines of the newest text file. An executor that writes its artifact at the end shows an
    empty folder until then, and this says so instead of pretending progress."""
    out: dict = {"exists": False, "files": [], "tail": None, "total_bytes": 0}
    if not _TASK_ID_RE.match(task_id or ""):
        return out
    folder = artifacts_root / task_id
    try:
        if not folder.is_dir():
            return out
        entries = []
        for p in folder.iterdir():
            if p.is_symlink() or not p.is_file():
                continue
            st = p.stat()
            entries.append((st.st_mtime, st.st_size, p))
    except OSError:
        return out
    out["exists"] = True
    entries.sort(key=lambda e: e[0], reverse=True)
    out["total_bytes"] = sum(e[1] for e in entries)
    for mtime, size, p in entries[:12]:
        modified = datetime.fromtimestamp(mtime, tz=timezone.utc)
        out["files"].append({"name": p.name, "bytes": size, "modified_at": _iso(modified),
                             "age_seconds": _seconds(modified, now)})
    for _mtime, size, p in entries:
        if size > 0 and p.suffix.lower() in _TEXT_SUFFIXES:
            lines = _tail_lines(p)
            if lines:
                out["tail"] = {"file": p.name, "lines": lines}
            break
    return out


# ---------------------------------------------------------------------------
# JUST HAPPENED: failures grouped by cause
# ---------------------------------------------------------------------------

_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]+|\\\\|/)(?:[^\s'\"\\/,:;]+[\\/]+)+[^\s'\",:;]*")
_TASKID_RE = re.compile(r"\btask-[0-9a-f]{6,}\b")


def failure_cause(error: Any, result: Any = None) -> str:
    """One line that is the same for every failure with the same cause: paths, task ids and numbers
    are folded away, so twelve retries of one broken job read as one thing."""
    text = str(error or result or "").strip()
    first = text.splitlines()[0] if text else ""
    first = _TASKID_RE.sub("task-*", first)
    first = _PATH_RE.sub("<path>", first)
    first = re.sub(r"\d+(?:\.\d+)?", "N", first)
    first = " ".join(first.split())
    if not first:
        return "no error text recorded"
    return first if len(first) <= 120 else first[:117].rstrip() + "..."


def group_failures(tasks: list[dict]) -> list[dict]:
    groups: dict[str, dict] = {}
    for t in tasks:
        if t["status"] not in ("failed", "blocked"):
            continue
        g = groups.setdefault(t["cause"], {"cause": t["cause"], "count": 0, "attempts": 0, "kinds": [],
                                           "first_at": None, "last_at": None, "task_ids": [],
                                           "latest_task_id": None})
        g["count"] += 1
        g["attempts"] += int(t.get("attempts") or 0)
        if t["kind"] not in g["kinds"]:
            g["kinds"].append(t["kind"])
        when = t.get("finished_at") or t.get("started_at") or t.get("created_at")
        if when and (g["first_at"] is None or when < g["first_at"]):
            g["first_at"] = when
        if when and (g["last_at"] is None or when > g["last_at"]):
            g["last_at"] = when
            g["latest_task_id"] = t["task_id"]
        if len(g["task_ids"]) < 20:
            g["task_ids"].append(t["task_id"])
    newest_first = sorted(groups.values(), key=lambda g: g["last_at"] or "", reverse=True)
    return sorted(newest_first, key=lambda g: -g["count"])  # stable: biggest group first, then newest


# ---------------------------------------------------------------------------
# HEALTH: queue depth rebuilt from the task timestamps
# ---------------------------------------------------------------------------

def queue_series(rows: list[dict], now: datetime, hours: int = RIVER_HOURS,
                 step: int = QUEUE_STEP_SECONDS) -> dict:
    """Peak number of tasks waiting and running in each step of the window.

    The store keeps no history of the queue, so this is rebuilt from what it does keep: a task waits
    from created_at to started_at and runs from started_at to finished_at."""
    end = now.timestamp()
    start = end - hours * 3600
    n = (hours * 3600) // step
    waiting: list[tuple[float, float]] = []
    running: list[tuple[float, float]] = []
    for r in rows:
        c, s, f = _parse_ts(r.get("created_at")), _parse_ts(r.get("started_at")), _parse_ts(r.get("finished_at"))
        if c is None:
            continue
        terminal = r.get("status") in _TERMINAL
        c_ts = c.timestamp()
        s_ts = s.timestamp() if s else None
        f_ts = f.timestamp() if f else None
        wait_end = s_ts or f_ts or (c_ts if terminal else end)
        if wait_end > c_ts:
            waiting.append((c_ts, wait_end))
        if s_ts is not None:
            run_end = f_ts or (s_ts if terminal else end)
            if run_end > s_ts:
                running.append((s_ts, run_end))

    def peaks(intervals: list[tuple[float, float]]) -> list[int]:
        events: list[tuple[float, int]] = []
        for a, b in intervals:
            if b <= start or a >= end:
                continue
            events.append((max(a, start), 1))
            events.append((min(b, end), -1))
        events.sort()
        out, level, i = [0] * n, 0, 0
        for bucket in range(n):
            bucket_end = start + (bucket + 1) * step
            peak = level
            while i < len(events) and events[i][0] < bucket_end:
                level += events[i][1]
                peak = max(peak, level)
                i += 1
            out[bucket] = peak
        return out

    w, r_ = peaks(waiting), peaks(running)
    return {"start": _iso(datetime.fromtimestamp(start, tz=timezone.utc)), "step_seconds": step,
            "hours": hours, "waiting": w, "running": r_, "peak": max(w + r_ + [0])}


# ---------------------------------------------------------------------------
# NEXT: the scheduler ledger merged with what the Brain server says is registered
# ---------------------------------------------------------------------------

def _kind_matches_job(kind: str, job_id: str) -> bool:
    k = job_id.replace("-", "_")
    return kind == k or kind.startswith(k + "_") or k.startswith(kind + "_")


def merge_jobs(ledger: list[dict], remote_jobs: Optional[list[dict]], latest_by_kind: dict[str, dict],
               now: datetime) -> list[dict]:
    """One row per scheduler job: when it fires next (from the Brain server, when it answers) and
    how its last run went (from the ledger, and from the last task that run queued)."""
    by_id: dict[str, dict] = {}
    for row in ledger:
        by_id[row["job_id"]] = {
            "id": row["job_id"], "next_run": None, "registered": None,
            "last_run_at": row.get("last_run_at"), "last_outcome": row.get("outcome"),
            "last_error": _one_line(row.get("error"), 200) or None,
            "run_count": row.get("run_count"), "every_seconds": None, "last_task": None,
        }
    if remote_jobs is not None:
        for job in by_id.values():
            job["registered"] = False
        for rj in remote_jobs:
            jid = str(rj.get("id") or "")
            if not jid:
                continue
            job = by_id.setdefault(jid, {"id": jid, "next_run": None, "registered": True, "last_run_at": None,
                                         "last_outcome": None, "last_error": None, "run_count": 0,
                                         "every_seconds": None, "last_task": None})
            job["registered"] = True
            job["next_run"] = _iso(_parse_ts(rj.get("next_run")))
    for job in by_id.values():
        last, nxt = _parse_ts(job["last_run_at"]), _parse_ts(job["next_run"])
        if last and nxt:
            gap = (nxt - last).total_seconds()
            if 0 < gap < REPEATER_MAX_SECONDS:
                job["every_seconds"] = int(round(gap / 60.0) * 60) or int(gap)
        # The ledger says the run was started; the task it queued says how the work went.
        for kind, task in latest_by_kind.items():
            if task.get("job_id") == job["id"] or (task.get("job_id") is None and _kind_matches_job(kind, job["id"])):
                created = _parse_ts(task.get("created_at"))
                if last and created and created >= last - timedelta(seconds=90):
                    if job["last_task"] is None or (task.get("created_at") or "") > (job["last_task"].get("created_at") or ""):
                        job["last_task"] = {"task_id": task["task_id"], "kind": kind, "status": task["status"],
                                            "created_at": task.get("created_at"),
                                            "finished_at": task.get("finished_at")}
        task_status = (job["last_task"] or {}).get("status")
        if job["last_outcome"] is None:
            job["outcome"] = "never"
        elif task_status in ("failed", "blocked"):
            job["outcome"] = "failed"
        elif task_status in ("running", "pending"):
            job["outcome"] = "running"
        elif str(job["last_outcome"]).lower() in ("ok", "success", "done"):
            job["outcome"] = "ok"
        else:
            job["outcome"] = "failed"
    far = "9999"
    return sorted(by_id.values(), key=lambda j: (j["next_run"] or far, j["id"]))


# ---------------------------------------------------------------------------
# WANTS YOU: excerpts and the operator queue
# ---------------------------------------------------------------------------

def _strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4:].lstrip("\n")
    return text


def _excerpt(path: Optional[Path], limit: int = 1400) -> Optional[dict]:
    if path is None:
        return None
    try:
        from atlas_plus._readahead import read_note_text
        text = _strip_frontmatter(read_note_text(path)).strip()
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    except OSError:
        return None
    return {"name": path.name, "modified_at": _iso(modified),
            "excerpt": text[:limit].rstrip(), "truncated": len(text) > limit}


def _newest(paths: list[Path]) -> Optional[Path]:
    return sorted(paths, key=lambda p: p.name)[-1] if paths else None


def read_excerpts(state_dir: Path, memory_root: Optional[Path]) -> dict:
    out: dict = {"digest": None, "dream": None, "supervisor": None}
    try:
        out["digest"] = _excerpt(_newest(list((state_dir / "brain" / "digests").glob("????-??-??.md"))))
    except OSError:
        pass
    try:
        dreams = list(state_dir.glob("_dream-*.md"))
        if memory_root is not None:
            dreams += list((memory_root / "sessions").glob("_dream-*.md"))
        out["dream"] = _excerpt(_newest(dreams))
    except OSError:
        pass
    try:
        out["supervisor"] = _excerpt(_newest(list((state_dir / "reports").glob("supervisor-*.md"))))
    except OSError:
        pass
    return out


def operator_queue() -> Optional[dict]:
    """Open steps assigned to the human operator, counted the way the Operator tab counts them."""
    try:
        from atlas_plus.tickets.store import list_tickets
        human = list_tickets(assignee="human")
    except Exception:  # noqa: BLE001 - no ticket store here, or it is unreadable: the count is unknown
        return None
    queue = [t for t in human if getattr(t, "status", "") in ("todo", "in-progress", "blocked")]
    return {"count": len(queue), "ready": sum(1 for t in queue if getattr(t, "verified", None))}


# ---------------------------------------------------------------------------
# the local snapshot
# ---------------------------------------------------------------------------

def _task_row(row: sqlite3.Row, cols: set[str]) -> dict:
    d = dict(row)
    started, finished = _parse_ts(d.get("started_at")), _parse_ts(d.get("finished_at"))
    out = {
        "task_id": d["task_id"], "kind": d.get("kind") or "agent", "agent": d.get("agent"),
        "session_id": d.get("session_id"), "status": d.get("status"),
        "instruction": _one_line(d.get("instruction"), 180),
        "created_at": _iso(_parse_ts(d.get("created_at"))), "started_at": _iso(started),
        "finished_at": _iso(finished), "duration_seconds": _seconds(started, finished),
        "attempts": d.get("attempts") or 0, "max_attempts": d.get("max_attempts") or 0,
        "job_id": d.get("job_id") if "job_id" in cols else None,
    }
    if out["status"] in ("failed", "blocked"):
        out["cause"] = failure_cause(d.get("error"), d.get("result"))
    else:
        out["outcome_line"] = _one_line(d.get("result"), 160) or None
    return out


def collect_local(now: Optional[datetime] = None, state_dir: Optional[Path] = None,
                  db_path: Optional[Path] = None, memory_root: Optional[Path] = None,
                  slow: bool = True) -> dict:
    """Everything this view reads from disk, in one dict. Never raises and never writes.

    ``slow=False`` skips the parts that walk many files (the operator queue and the excerpts)."""
    now = now or datetime.now(timezone.utc)
    if state_dir is None:
        from atlas_plus import paths as atlas_paths
        state_dir = atlas_paths.state_dir()
        if memory_root is None:
            try:
                memory_root = atlas_paths.memory_root()
            except Exception:  # noqa: BLE001
                memory_root = None
    state_dir = Path(state_dir)
    db_path = Path(db_path) if db_path is not None else state_dir / "state.sqlite"
    artifacts_root = state_dir / "brain" / "artifacts"

    out: dict = {
        "store": {"ok": False, "exists": db_path.exists(), "error": None, "last_scheduler_write": None,
                  "last_task_change": None},
        "running": [], "pending": [], "pending_count": 0, "oldest_pending_seconds": None,
        "river": {"hours": RIVER_HOURS, "tasks": [], "failure_groups": []},
        "ledger": [], "latest_by_kind": {}, "stuck": [],
        "proposals": {"pending": None, "newest": []}, "pending_facts": None,
        "health": {"workers": [], "stale_leases": 0, "queue_series": None, "by_kind": [],
                   "success": None, "spend": None},
        "operator": None, "excerpts": {"digest": None, "dream": None, "supervisor": None},
    }
    if slow:
        out["operator"] = operator_queue()
        out["excerpts"] = read_excerpts(state_dir, memory_root)
    if not out["store"]["exists"]:
        return out

    conn = None
    try:
        conn = _connect_ro(db_path)
        tables = _tables(conn)
        if "brain_tasks" not in tables:
            out["store"]["error"] = "the job store has no task table yet"
            return out
        cols = _columns(conn, "brain_tasks")
        wanted = ["task_id", "session_id", "instruction", "kind", "priority", "agent", "status", "created_at",
                  "started_at", "finished_at", "result", "error", "attempts", "max_attempts", "lease_owner",
                  "lease_expires_at", "heartbeat_at", "artifact_path", "job_id"]
        select = ", ".join(c for c in wanted if c in cols)

        # NOW
        for row in conn.execute(f"SELECT {select} FROM brain_tasks WHERE status='running' "
                                "ORDER BY started_at ASC LIMIT 12"):
            d = dict(row)
            task = _task_row(row, cols)
            hb, lease_exp = _parse_ts(d.get("heartbeat_at")), _parse_ts(d.get("lease_expires_at"))
            task.update({
                "elapsed_seconds": _seconds(_parse_ts(d.get("started_at")), now),
                "lease_owner": d.get("lease_owner"), "lease_expires_at": _iso(lease_exp),
                "heartbeat_at": _iso(hb),
                "pulse": pulse_state(hb, d.get("lease_owner"), lease_exp, now),
                "artifact": artifact_view(artifacts_root, d["task_id"], now),
            })
            out["running"].append(task)
            if task["pulse"]["state"] == "lost":
                out["stuck"].append({"task_id": task["task_id"], "kind": task["kind"], "why": "heartbeat_lost",
                                     "since": task["heartbeat_at"]})
        pending = [_task_row(r, cols) for r in conn.execute(
            f"SELECT {select} FROM brain_tasks WHERE status='pending' ORDER BY priority ASC, created_at ASC LIMIT 8")]
        out["pending"] = pending
        out["pending_count"] = conn.execute("SELECT COUNT(*) FROM brain_tasks WHERE status='pending'").fetchone()[0]
        oldest = conn.execute("SELECT MIN(created_at) FROM brain_tasks WHERE status='pending'").fetchone()[0]
        out["oldest_pending_seconds"] = _seconds(_parse_ts(oldest), now)
        for t in pending:
            waited = _seconds(_parse_ts(t["created_at"]), now)
            if waited is not None and waited > LONG_WAIT_SECONDS:
                out["stuck"].append({"task_id": t["task_id"], "kind": t["kind"], "why": "waiting_long",
                                     "since": t["created_at"]})

        # JUST HAPPENED
        cutoff = _iso(now - timedelta(hours=RIVER_HOURS))
        river = [_task_row(r, cols) for r in conn.execute(
            f"SELECT {select} FROM brain_tasks WHERE COALESCE(finished_at, started_at, created_at) >= ? "
            "ORDER BY COALESCE(finished_at, started_at, created_at) DESC LIMIT 400", (cutoff,))]
        out["river"]["tasks"] = river
        out["river"]["failure_groups"] = group_failures(river)
        for t in river:
            if t["status"] == "blocked":
                out["stuck"].append({"task_id": t["task_id"], "kind": t["kind"], "why": "blocked",
                                     "since": t["finished_at"] or t["created_at"]})
            elif t["status"] == "failed" and t["max_attempts"] and t["attempts"] >= t["max_attempts"]:
                out["stuck"].append({"task_id": t["task_id"], "kind": t["kind"], "why": "retries_used_up",
                                     "since": t["finished_at"] or t["created_at"]})
        out["store"]["last_task_change"] = conn.execute(
            "SELECT MAX(COALESCE(finished_at, started_at, created_at)) FROM brain_tasks").fetchone()[0]

        # NEXT (the ledger half)
        if "scheduler_runs" in tables:
            out["ledger"] = [dict(r) for r in conn.execute("SELECT * FROM scheduler_runs")]
            stamps = [r.get("last_run_at") for r in out["ledger"] if r.get("last_run_at")]
            out["store"]["last_scheduler_write"] = _iso(_parse_ts(max(stamps))) if stamps else None
        recent = _iso(now - timedelta(days=14))
        job_col = ", job_id" if "job_id" in cols else ""
        for row in conn.execute(
                f"SELECT task_id, kind, status, created_at, finished_at{job_col} FROM brain_tasks "
                "WHERE created_at >= ? ORDER BY created_at ASC", (recent,)):
            d = dict(row)
            d["created_at"], d["finished_at"] = _iso(_parse_ts(d["created_at"])), _iso(_parse_ts(d["finished_at"]))
            d.setdefault("job_id", None)
            out["latest_by_kind"][d["kind"]] = d

        # WANTS YOU
        if "brain_proposals" in tables:
            out["proposals"]["pending"] = conn.execute(
                "SELECT COUNT(*) FROM brain_proposals WHERE status='pending'").fetchone()[0]
            for r in conn.execute("SELECT id, created_at, source, kind, title, substr(body, 1, 500) AS body "
                                  "FROM brain_proposals WHERE status='pending' "
                                  "ORDER BY created_at DESC, rowid DESC LIMIT 3"):
                body = " ".join(str(r["body"] or "").split())
                m = re.match(r"(.{20,220}?[.!?])(?:\s|$)", body)
                out["proposals"]["newest"].append({
                    "id": r["id"], "created_at": _iso(_parse_ts(r["created_at"])), "source": r["source"],
                    "kind": r["kind"], "title": _one_line(r["title"], 140),
                    "reason": m.group(1) if m else _one_line(body, 200)})
        if "pending_facts" in tables and "status" in _columns(conn, "pending_facts"):
            out["pending_facts"] = conn.execute(
                "SELECT COUNT(*) FROM pending_facts WHERE status='pending'").fetchone()[0]

        # HEALTH
        workers: dict[str, dict] = {}
        for t in out["running"]:
            if not t["lease_owner"]:
                continue
            w = workers.setdefault(t["lease_owner"], {"worker_id": t["lease_owner"], "running_tasks": 0,
                                                      "last_heartbeat": None})
            w["running_tasks"] += 1
            if t["heartbeat_at"] and (w["last_heartbeat"] is None or t["heartbeat_at"] > w["last_heartbeat"]):
                w["last_heartbeat"] = t["heartbeat_at"]
        out["health"]["workers"] = list(workers.values())
        out["health"]["stale_leases"] = sum(1 for t in out["running"] if t["pulse"]["state"] == "lost")
        series_rows = [dict(r) for r in conn.execute(
            "SELECT status, created_at, started_at, finished_at FROM brain_tasks "
            "WHERE COALESCE(finished_at, started_at, created_at) >= ? OR status IN ('pending', 'running')",
            (cutoff,))]
        out["health"]["queue_series"] = queue_series(series_rows, now)
        week = _iso(now - timedelta(days=SUCCESS_DAYS))
        kinds: dict[str, dict] = {}
        for r in conn.execute("SELECT kind, status, COUNT(*) AS n FROM brain_tasks WHERE created_at >= ? "
                              "GROUP BY kind, status", (week,)):
            k = kinds.setdefault(r["kind"] or "agent", {"kind": r["kind"] or "agent", "done": 0, "failed": 0,
                                                        "blocked": 0, "open": 0})
            k[r["status"] if r["status"] in _TERMINAL else "open"] += r["n"]
        done = failed = 0
        for k in kinds.values():
            settled = k["done"] + k["failed"] + k["blocked"]
            k["total"] = settled + k["open"]
            k["success_rate"] = round(k["done"] / settled, 4) if settled else None
            done += k["done"]
            failed += k["failed"] + k["blocked"]
        out["health"]["by_kind"] = sorted(kinds.values(), key=lambda k: (-(k["failed"] + k["blocked"]), -k["total"], k["kind"]))
        out["health"]["success"] = {"days": SUCCESS_DAYS, "done": done, "not_done": failed,
                                    "rate": round(done / (done + failed), 4) if (done + failed) else None}
        if "spend_log" in tables:
            days = []
            for r in conn.execute("SELECT day, SUM(prompt_tokens) AS p, SUM(completion_tokens) AS c, COUNT(*) AS turns "
                                  "FROM spend_log WHERE ts >= ? GROUP BY day ORDER BY day",
                                  (now.timestamp() - SUCCESS_DAYS * 86400,)):
                days.append({"day": r["day"], "prompt_tokens": int(r["p"] or 0),
                             "completion_tokens": int(r["c"] or 0), "turns": int(r["turns"] or 0)})
            out["health"]["spend"] = {
                "days": SUCCESS_DAYS, "by_day": days,
                "prompt_tokens": sum(d["prompt_tokens"] for d in days),
                "completion_tokens": sum(d["completion_tokens"] for d in days),
                "turns": sum(d["turns"] for d in days)}
        out["store"]["ok"] = True
    except sqlite3.Error as exc:
        out["store"]["error"] = f"the job store could not be read ({type(exc).__name__}: {_one_line(exc, 120)})"
    finally:
        if conn is not None:
            conn.close()
    return out


# ---------------------------------------------------------------------------
# the two HTTP probes
# ---------------------------------------------------------------------------

async def _probe_brain(brain_url: str, headers: dict) -> dict:
    """Ask the Brain server whether it is alive and which jobs are registered. Never raises."""
    out: dict = {"reachable": False, "status": None, "backend": None, "error": None,
                 "scheduler_running": None, "jobs": None}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.5)) as client:
            r = await client.get(f"{brain_url}/health")
            if r.status_code != 200:
                out["error"] = f"the Brain server answered HTTP {r.status_code}"
                return out
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            out.update({"reachable": True, "status": body.get("status"), "backend": body.get("backend")})
            try:
                j = await client.get(f"{brain_url}/scheduler/jobs", headers=headers)
                if j.status_code == 200:
                    data = j.json()
                    out["scheduler_running"] = bool(data.get("running"))
                    out["jobs"] = [x for x in (data.get("jobs") or []) if isinstance(x, dict)]
                else:
                    out["error"] = f"the schedule was refused (HTTP {j.status_code})"
            except (httpx.HTTPError, ValueError) as exc:
                out["error"] = f"the schedule did not load ({type(exc).__name__})"
    except (httpx.HTTPError, ValueError, OSError) as exc:
        out["error"] = f"no answer ({type(exc).__name__})"
    return out


async def _probe_ollama(ollama_url: str) -> dict:
    """Which model Ollama holds in memory right now (its ``/api/ps``). Never raises."""
    out: dict = {"reachable": False, "loaded": [], "error": None}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.5, connect=1.0)) as client:
            r = await client.get(f"{ollama_url}/api/ps")
        if r.status_code != 200:
            out["error"] = f"HTTP {r.status_code}"
            return out
        out["reachable"] = True
        for m in (r.json().get("models") or [])[:6]:
            if isinstance(m, dict):
                out["loaded"].append({"name": str(m.get("name") or m.get("model") or "?")[:80],
                                      "bytes": m.get("size"), "vram_bytes": m.get("size_vram"),
                                      "expires_at": _iso(_parse_ts(m.get("expires_at")))})
    except (httpx.HTTPError, ValueError, OSError) as exc:
        out["error"] = f"no answer ({type(exc).__name__})"
    return out


class RemoteProbe:
    """The Brain and Ollama probes, cached for a few seconds and shared by every open page.

    It also remembers, for as long as this dashboard process lives, when Brain last answered and
    since when it has not, so the page can say "unreachable since ..." with a real time."""

    def __init__(self, brain_url: str, brain_headers: Optional[dict] = None,
                 ollama_url: Optional[str] = None, ttl: float = 8.0):
        self.brain_url = brain_url.rstrip("/")
        self.brain_headers = dict(brain_headers or {})
        self.ollama_url = (ollama_url or os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")).rstrip("/")
        self.ttl = ttl
        self._lock = asyncio.Lock()
        self.reset()

    def reset(self) -> None:
        self._at = 0.0
        self._value: Optional[dict] = None
        self.last_ok_at: Optional[datetime] = None
        self.unreachable_since: Optional[datetime] = None
        self.first_checked_at: Optional[datetime] = None

    async def get(self, now: Optional[datetime] = None) -> dict:
        async with self._lock:
            if self._value is not None and (time.monotonic() - self._at) < self.ttl:
                return self._value
            brain, model = await asyncio.gather(_probe_brain(self.brain_url, self.brain_headers),
                                                _probe_ollama(self.ollama_url))
            checked = now or datetime.now(timezone.utc)
            if self.first_checked_at is None:
                self.first_checked_at = checked
            if brain["reachable"]:
                self.last_ok_at, self.unreachable_since = checked, None
            elif self.unreachable_since is None:
                self.unreachable_since = checked
            brain.update({"checked_at": _iso(checked), "last_ok_at": _iso(self.last_ok_at),
                          "unreachable_since": _iso(self.unreachable_since),
                          # true when Brain has not answered once since this dashboard started looking
                          "never_seen": self.last_ok_at is None})
            model["checked_at"] = _iso(checked)
            self._value = {"brain": brain, "model": model}
            self._at = time.monotonic()
            return self._value


# ---------------------------------------------------------------------------
# one state word, one plain sentence
# ---------------------------------------------------------------------------

def assemble(local: dict, remote: Optional[dict], now: datetime) -> dict:
    """Join the disk half and the probe half into the payload the page draws."""
    brain = (remote or {}).get("brain") or {"reachable": None, "checked_at": None, "last_ok_at": None,
                                             "unreachable_since": None, "never_seen": None, "status": None,
                                             "backend": None, "error": None, "scheduler_running": None,
                                             "jobs": None}
    model = (remote or {}).get("model") or {"reachable": None, "loaded": [], "error": None, "checked_at": None}
    jobs = merge_jobs(local["ledger"], brain.get("jobs"), local["latest_by_kind"], now)
    upcoming = [j for j in jobs if j["next_run"] and (_parse_ts(j["next_run"]) or now) >= now - timedelta(seconds=5)]
    events = [j for j in upcoming if not j["every_seconds"]]
    next_job = (events or upcoming or [None])[0]
    next_tick = (upcoming or [None])[0]

    store = local["store"]
    last_sched = _parse_ts(store.get("last_scheduler_write"))
    quiet = _seconds(last_sched, now)
    running = local["running"]
    if not store["exists"]:
        state, headline = "no_store", "No job store here yet. Brain has not run from this state folder."
    elif not store["ok"]:
        state, headline = "no_store", f"The job store is there, but {store['error'] or 'it could not be read'}."
    elif running:
        lost = sum(1 for t in running if t["pulse"]["state"] == "lost")
        n = len(running)
        headline = f"Brain is working on {n} task{'s' if n != 1 else ''}."
        if lost:
            headline = (f"Brain holds {n} running task{'s' if n != 1 else ''}; the heartbeat of {lost} "
                        "has stopped.")
        state = "working"
    elif brain["reachable"] is False:
        state = "unreachable"
        headline = "The Brain server does not answer. Nothing is running; the job store on disk is still read."
    elif brain["reachable"] and brain.get("scheduler_running") is False:
        state, headline = "stale", "The Brain server answers, but its scheduler is not running: no job will fire."
    elif quiet is not None and quiet > STALE_LEDGER_SECONDS:
        state = "stale"
        headline = "Nothing is running, and the scheduler has recorded no run for more than a day."
    else:
        state = "idle"
        if local["pending_count"]:
            n = local["pending_count"]
            headline = f"Nothing is running. {n} task{'s' if n != 1 else ''} wait{'s' if n == 1 else ''} for a worker."
        elif next_job:
            headline = f"Brain is idle and waits for its next scheduled job, {next_job['id']}."
        else:
            headline = "Brain is idle. No scheduled job is known."

    return {
        "generated_at": _iso(now),
        "state": state, "headline": headline,
        "store": {**store, "scheduler_quiet_seconds": quiet},
        "brain": {k: v for k, v in brain.items() if k != "jobs"},
        "model": model,
        "now": {"running": running, "pending": local["pending"], "pending_count": local["pending_count"],
                "oldest_pending_seconds": local["oldest_pending_seconds"],
                "next_job": next_job, "next_tick": next_tick, "stuck": local["stuck"]},
        "next": {"source": "brain" if brain.get("jobs") is not None else "ledger",
                 "scheduler_running": brain.get("scheduler_running"), "jobs": jobs},
        "river": local["river"],
        "wants": {"proposals": local["proposals"], "pending_facts": local["pending_facts"],
                  "operator": local["operator"], **local["excerpts"]},
        "health": local["health"],
    }


# ---------------------------------------------------------------------------
# snapshot cache (shared by every stream and every page)
# ---------------------------------------------------------------------------

_SLOW_TTL = 30.0
_FAST_TTL = 1.0
_cache: dict = {"fast_at": 0.0, "fast": None, "slow_at": 0.0, "slow": None, "key": None}
_cache_lock: Optional[asyncio.Lock] = None
_PROBES: list["RemoteProbe"] = []


def reset_cache() -> None:
    """Forget every cached read and what the probes remember (tests, and a state folder that
    changed under the process)."""
    global _cache_lock
    _cache.update({"fast_at": 0.0, "fast": None, "slow_at": 0.0, "slow": None, "key": None})
    _cache_lock = None
    for probe in _PROBES:
        probe.reset()
        probe._lock = asyncio.Lock()


def _collect_cached(now: datetime) -> dict:
    """The disk half, with the many-file parts (operator queue, excerpts) refreshed every 30 s."""
    from atlas_plus import paths as atlas_paths
    state_dir = atlas_paths.state_dir()
    key = str(state_dir)
    mono = time.monotonic()
    if _cache["key"] != key:
        _cache.update({"fast": None, "slow": None, "key": key})
    if _cache["slow"] is None or mono - _cache["slow_at"] > _SLOW_TTL:
        try:
            memory_root: Optional[Path] = atlas_paths.memory_root()
        except Exception:  # noqa: BLE001
            memory_root = None
        _cache["slow"] = {"operator": operator_queue(), "excerpts": read_excerpts(state_dir, memory_root)}
        _cache["slow_at"] = mono
    local = collect_local(now=now, state_dir=state_dir, slow=False)
    local["operator"] = _cache["slow"]["operator"]
    local["excerpts"] = _cache["slow"]["excerpts"]
    return local


async def build_snapshot(probe: Optional[RemoteProbe]) -> dict:
    global _cache_lock
    if _cache_lock is None:
        _cache_lock = asyncio.Lock()
    async with _cache_lock:
        mono = time.monotonic()
        if _cache["fast"] is not None and mono - _cache["fast_at"] < _FAST_TTL:
            return _cache["fast"]
        now = datetime.now(timezone.utc)
        local = await asyncio.to_thread(_collect_cached, now)
        remote = await probe.get(now) if probe is not None else None
        snap = assemble(local, remote, now)
        _cache["fast"], _cache["fast_at"] = snap, time.monotonic()
        return snap


# ---------------------------------------------------------------------------
# routes
# ---------------------------------------------------------------------------

_JS_NAME = "brain-live.js"
_js_bytes: Optional[bytes] = None


def _js() -> bytes:
    global _js_bytes
    if _js_bytes is None:
        from importlib import resources
        _js_bytes = (resources.files("atlas_plus.web") / "static" / _JS_NAME).read_bytes()
    return _js_bytes


def _js_version() -> str:
    try:
        return hashlib.sha256(_js()).hexdigest()[:12]
    except OSError:
        return "0"


def build_router(check_auth: Callable[[Request], None], brain_url: str,
                 brain_headers: Optional[dict] = None) -> APIRouter:
    """The view's routes. ``check_auth`` is the dashboard's own session check; every data route
    calls it first. The script is served without a session, like the dashboard's other static
    file: it holds no data."""
    router = APIRouter()
    probe = RemoteProbe(brain_url, brain_headers)
    _PROBES.append(probe)

    @router.get("/api/brain-live/snapshot")
    async def brain_live_snapshot(request: Request):
        """GET /api/brain-live/snapshot -- the whole view as JSON, built from live reads."""
        check_auth(request)
        return JSONResponse(await build_snapshot(probe), headers={"Cache-Control": "no-store"})

    @router.get("/api/brain-live/stream")
    async def brain_live_stream(request: Request, once: bool = False):
        """GET /api/brain-live/stream -- Server-Sent Events: one snapshot every 2 s while a task
        runs, every 5 s otherwise. ``?once=1`` sends one snapshot and ends (curl, tests)."""
        check_auth(request)

        async def generator():
            while True:
                if await request.is_disconnected():
                    break
                snap = await build_snapshot(probe)
                yield f"data: {json.dumps(snap, separators=(',', ':'))}\n\n"
                if once:
                    break
                await asyncio.sleep(2.0 if snap["now"]["running"] else 5.0)

        return StreamingResponse(generator(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @router.api_route("/static/" + _JS_NAME, methods=["GET", "HEAD"])
    async def brain_live_script():
        """The view's script: code only, no corpus data, so it needs no session."""
        try:
            body = _js()
        except OSError:
            return Response("/* brain-live.js is not installed */", media_type="text/javascript; charset=utf-8",
                            status_code=404)
        return Response(body, media_type="text/javascript; charset=utf-8",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})

    return router


# ---------------------------------------------------------------------------
# markup the dashboard shell includes
# ---------------------------------------------------------------------------

def tab_button() -> str:
    return ('<div class="tab" data-tab="brain" onclick="switchTab(\'brain\')" role="tab" id="tabbtn-brain" '
            'aria-controls="tab-brain" aria-selected="false" tabindex="-1">Brain</div>')


_CSS = """
#tab-brain{--bl-ok:#4ade80;--bl-run:#fbbf24;--bl-bad:#f87171;--bl-block:#fb923c;--bl-wait:#60a5fa;
  --bl-accent:#22d3ee;--bl-track:rgba(148,163,184,.16);--bl-glow:rgba(34,211,238,.35);--bl-ink:var(--text);
  --bl-quiet:var(--text-d);font-size:.72rem;line-height:1.45}
body.light #tab-brain{--bl-ok:#15803d;--bl-run:#a16207;--bl-bad:#b91c1c;--bl-block:#c2410c;--bl-wait:#1d4ed8;
  --bl-accent:#0e7490;--bl-track:rgba(15,23,42,.10);--bl-glow:rgba(14,116,144,.25)}
#tab-brain *{box-sizing:border-box}
.bl-root{display:flex;flex-direction:column;gap:.6rem;max-width:1500px;margin:0 auto;padding-bottom:1rem}
.bl-head{display:flex;align-items:center;gap:.75rem;flex-wrap:wrap;padding:.15rem .15rem 0}
.bl-orb{width:.8rem;height:.8rem;border-radius:50%;background:var(--bl-quiet);flex:none;position:relative}
.bl-orb::after{content:"";position:absolute;inset:-.3rem;border-radius:50%;border:1px solid currentColor;opacity:0}
.bl-root[data-state=working] .bl-orb{background:var(--bl-run);color:var(--bl-run)}
.bl-root[data-state=idle] .bl-orb{background:var(--bl-ok);color:var(--bl-ok)}
.bl-root[data-state=stale] .bl-orb{background:var(--bl-block);color:var(--bl-block)}
.bl-root[data-state=unreachable] .bl-orb,.bl-root[data-state=no_store] .bl-orb{background:transparent;border:2px solid var(--bl-bad);color:var(--bl-bad)}
.bl-root[data-state=working] .bl-orb::after{animation:bl-ring 2s ease-out infinite}
@keyframes bl-ring{0%{transform:scale(.6);opacity:.7}100%{transform:scale(1.5);opacity:0}}
.bl-stateword{font-weight:700;letter-spacing:.14em;text-transform:uppercase;font-size:.66rem;color:var(--text-s)}
.bl-headline{color:var(--text);font-size:.86rem;flex:1 1 18rem;min-width:0}
.bl-meta{display:flex;gap:.9rem;align-items:center;color:var(--text-m);font-variant-numeric:tabular-nums;font-size:.68rem}
.bl-link::before{content:"";display:inline-block;width:.45rem;height:.45rem;border-radius:50%;background:var(--bl-quiet);margin-right:.35rem;vertical-align:middle}
.bl-link[data-link=live]::before{background:var(--bl-ok)}
.bl-link[data-link=waiting]::before{background:var(--bl-run)}
.bl-link[data-link=off]::before{background:var(--bl-bad)}
.bl-banner{border:1px solid var(--bl-block);border-left-width:4px;border-radius:.4rem;padding:.45rem .7rem;color:var(--text);background:var(--bg-card)}
.bl-banner[data-level=bad]{border-color:var(--bl-bad)}
.bl-banner[hidden]{display:none}
.bl-grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:.6rem}
.bl-card{background:var(--bg-card);border:1px solid var(--border);border-radius:.6rem;padding:.8rem .9rem;min-width:0;display:flex;flex-direction:column;gap:.55rem}
.bl-now{grid-column:span 7}.bl-next{grid-column:span 5}.bl-river{grid-column:span 12}
.bl-wants{grid-column:span 5}.bl-health{grid-column:span 7}
.bl-h{display:flex;align-items:baseline;justify-content:space-between;gap:.75rem}
.bl-h h2{font-size:.62rem;letter-spacing:.2em;text-transform:uppercase;color:var(--text-m);font-weight:700}
.bl-h span{color:var(--text-m);font-size:.64rem;text-align:right;opacity:.85}
.bl-dim{color:var(--text-m)}.bl-faint{color:var(--text-m);opacity:.8}
.bl-num{font-variant-numeric:tabular-nums}
.bl-root.bl-old .bl-card{opacity:.55}
.bl-root.bl-old .bl-card canvas,.bl-root.bl-old .bl-card svg{filter:grayscale(1)}
/* NOW */
.bl-pulsewrap{position:relative;height:7rem;border-radius:.45rem;background:var(--bg);border:1px solid var(--border);overflow:hidden}
#bl-pulse{display:block;width:100%;height:100%}
.bl-pulsekey{display:flex;gap:1rem;flex-wrap:wrap;color:var(--text-m);font-size:.62rem}
.bl-pulsekey b{font-weight:700;color:var(--text-s)}
.bl-task{border-left:3px solid var(--bl-ok);padding:.1rem 0 .1rem .7rem;display:flex;flex-direction:column;gap:.25rem}
.bl-task[data-pulse=late]{border-color:var(--bl-run)}.bl-task[data-pulse=unleased],.bl-task[data-pulse=none]{border-color:var(--bl-accent)}.bl-task[data-pulse=lost]{border-color:var(--bl-bad)}
.bl-task-top{display:flex;gap:.6rem;align-items:baseline;flex-wrap:wrap}
.bl-kind{font-size:.95rem;font-weight:700;color:var(--text)}
.bl-elapsed{font-size:1.5rem;font-weight:700;font-variant-numeric:tabular-nums;color:var(--text);margin-left:auto;line-height:1}
.bl-instr{color:var(--text-s)}
.bl-facts{display:flex;flex-wrap:wrap;gap:.2rem 1.1rem;color:var(--text-m)}
.bl-facts b{font-weight:400;color:var(--text-m);opacity:.8;margin-right:.3rem}
.bl-beat[data-pulse=on_time]{color:var(--bl-ok)}.bl-beat[data-pulse=late]{color:var(--bl-run)}
.bl-beat[data-pulse=lost]{color:var(--bl-bad)}
.bl-files{display:flex;flex-direction:column;gap:.1rem;color:var(--text-m)}
.bl-file{display:flex;gap:.6rem;font-variant-numeric:tabular-nums}
.bl-file .bl-grew{color:var(--bl-ok)}
.bl-tail{background:var(--bg);border:1px solid var(--border);border-radius:.35rem;padding:.4rem .5rem;color:var(--text-m);white-space:pre-wrap;word-break:break-word;font-size:.64rem;max-height:7.5rem;overflow:auto}
.bl-idle-big{font-size:1.05rem;color:var(--text)}
.bl-idle-count{font-size:1.9rem;font-weight:700;font-variant-numeric:tabular-nums;color:var(--bl-accent);line-height:1.1}
/* NEXT */
.bl-nextbody{display:flex;gap:.9rem;align-items:flex-start;flex-wrap:wrap}
#bl-dial{width:min(100%,19rem);height:auto;flex:0 0 auto;margin:0 auto}
.bl-dial-track{fill:none;stroke:var(--bl-track);stroke-width:14}
.bl-dial-wait{fill:none;stroke:var(--bl-accent);stroke-width:3;stroke-linecap:round;opacity:.9}
.bl-dial-hour{stroke:var(--text-d);stroke-width:1}
.bl-dial-label{fill:var(--text-m);font-size:10px;text-anchor:middle;dominant-baseline:middle}
.bl-dial-hand{stroke:var(--bl-ink);stroke-width:3;stroke-linecap:round}
.bl-dial-hub{fill:var(--bl-ink)}
.bl-job-tick{stroke-width:2.6;stroke-linecap:round;stroke:var(--bl-quiet)}
.bl-job-tick[data-outcome=ok]{stroke:var(--bl-ok)}.bl-job-tick[data-outcome=failed]{stroke:var(--bl-bad)}
.bl-job-tick[data-outcome=running]{stroke:var(--bl-run)}
.bl-job-tick.bl-hot{stroke-width:5}
.bl-job-dot{fill:var(--bl-quiet)}
.bl-job-dot[data-outcome=ok]{fill:var(--bl-ok)}.bl-job-dot[data-outcome=failed]{fill:var(--bl-bad)}
.bl-job-last{stroke:var(--text-d);stroke-width:2;stroke-dasharray:2 2}
.bl-dial-c1{fill:var(--text-m);font-size:8.5px;text-anchor:middle;letter-spacing:.18em}
.bl-dial-c2{fill:var(--text);font-size:24px;font-weight:700;text-anchor:middle}
.bl-dial-c3{fill:var(--text-s);font-size:10px;text-anchor:middle}
.bl-dial-c4{fill:var(--text-m);font-size:9px;text-anchor:middle}
.bl-joblist{list-style:none;flex:1 1 13rem;min-width:0;max-height:19rem;overflow:auto;display:flex;flex-direction:column}
.bl-joblist li{display:grid;grid-template-columns:3.1rem minmax(0,1fr) auto;gap:.5rem;align-items:baseline;padding:.16rem .3rem;border-radius:.25rem;font-variant-numeric:tabular-nums}
.bl-joblist li:hover,.bl-joblist li:focus-visible,.bl-joblist li.bl-hot{background:var(--bl-track);outline:none}
.bl-joblist li:focus-visible{box-shadow:0 0 0 2px var(--bl-accent)}
.bl-joblist .bl-jt{color:var(--text-m)}
.bl-joblist .bl-jn{color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bl-joblist .bl-jn::before{content:"";display:inline-block;width:.42rem;height:.42rem;border-radius:50%;background:var(--bl-quiet);margin-right:.4rem}
.bl-joblist li[data-outcome=ok] .bl-jn::before{background:var(--bl-ok)}
.bl-joblist li[data-outcome=failed] .bl-jn::before{background:var(--bl-bad)}
.bl-joblist li[data-outcome=running] .bl-jn::before{background:var(--bl-run)}
.bl-joblist .bl-jc{color:var(--text-m);font-size:.64rem;opacity:.8}
.bl-joblist li.bl-first .bl-jc{color:var(--bl-accent)}
/* RIVER */
.bl-riverflow{display:flex;flex-wrap:wrap;align-items:center;gap:.28rem .2rem;padding:.2rem 0}
.bl-peb{height:1.35rem;min-width:.45rem;border:0;border-radius:.7rem;background:var(--bl-ok);cursor:pointer;padding:0;opacity:.88;flex:none}
.bl-peb[data-status=failed]{background:var(--bl-bad)}.bl-peb[data-status=blocked]{background:var(--bl-block)}
.bl-peb[data-status=pending]{background:var(--bl-wait)}
.bl-peb[data-status=running]{background:var(--bl-run);animation:bl-breathe 1.6s ease-in-out infinite}
@keyframes bl-breathe{0%,100%{opacity:.55}50%{opacity:1}}
.bl-peb:hover,.bl-peb:focus-visible,.bl-peb.bl-sel{opacity:1;outline:2px solid var(--bl-ink);outline-offset:1px}
.bl-gap{color:var(--text-m);font-size:.6rem;padding:0 .35rem;border-bottom:1px dashed var(--border);line-height:1.2;white-space:nowrap}
.bl-day{color:var(--text-m);font-size:.6rem;border:1px solid var(--border);border-radius:.3rem;padding:.05rem .35rem;white-space:nowrap}
.bl-nowmark{color:var(--bl-accent);font-size:.6rem;letter-spacing:.15em;text-transform:uppercase;padding-right:.2rem}
.bl-readout{min-height:1.2rem;color:var(--text-s)}
.bl-legend{display:flex;gap:.9rem;flex-wrap:wrap;color:var(--text-m);font-size:.62rem}
.bl-legend i{display:inline-block;width:.9rem;height:.5rem;border-radius:.3rem;margin-right:.3rem;vertical-align:middle}
.bl-fails{display:flex;flex-direction:column;gap:.25rem}
.bl-fail{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:.6rem;align-items:baseline;width:100%;text-align:left;background:transparent;border:1px solid var(--border);border-left:3px solid var(--bl-bad);border-radius:.35rem;padding:.3rem .55rem;color:var(--text);font-size:.7rem}
.bl-fail:hover,.bl-fail:focus-visible{background:var(--bl-track);outline:none}
.bl-fail:focus-visible{box-shadow:0 0 0 2px var(--bl-accent)}
.bl-fail .bl-x{color:var(--bl-bad);font-weight:700;font-variant-numeric:tabular-nums}
.bl-fail .bl-cause{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bl-fail .bl-when{color:var(--text-m);font-size:.64rem;white-space:nowrap}
.bl-detail:empty{display:none}
.bl-detail{border:1px solid var(--border);border-radius:.45rem;padding:.6rem;background:var(--bg);max-height:24rem;overflow:auto}
/* WANTS YOU */
.bl-asks{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.5rem}
.bl-ask{background:var(--bg);border:1px solid var(--border);border-radius:.45rem;padding:.5rem .6rem;text-align:left;color:var(--text-m);display:flex;flex-direction:column;gap:.1rem;font-size:.66rem}
button.bl-ask:hover,button.bl-ask:focus-visible{border-color:var(--bl-accent);outline:none}
.bl-ask strong{font-size:1.6rem;line-height:1.05;color:var(--text);font-variant-numeric:tabular-nums}
.bl-ask[data-hot=yes] strong{color:var(--bl-run)}
.bl-props{list-style:none;display:flex;flex-direction:column;gap:.45rem}
.bl-props li{border-left:2px solid var(--bl-run);padding-left:.6rem}
.bl-props .bl-pt{color:var(--text)}
.bl-props .bl-pr{color:var(--text-m)}
.bl-props .bl-pm{color:var(--text-m);opacity:.8;font-size:.62rem}
.bl-ex{border:1px solid var(--border);border-radius:.4rem;background:var(--bg)}
.bl-ex summary{cursor:pointer;padding:.35rem .6rem;color:var(--text-s);display:flex;justify-content:space-between;gap:.6rem}
.bl-ex summary:focus-visible{outline:2px solid var(--bl-accent);outline-offset:1px}
.bl-ex summary span{color:var(--text-m);opacity:.8;font-size:.62rem}
.bl-ex pre{white-space:pre-wrap;word-break:break-word;padding:.2rem .6rem .6rem;color:var(--text-m);font-family:inherit;font-size:.66rem;max-height:16rem;overflow:auto}
/* HEALTH */
.bl-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.5rem}
.bl-kpi{display:flex;flex-direction:column;gap:.05rem;color:var(--text-m);font-size:.64rem}
.bl-kpi strong{font-size:1.25rem;color:var(--text);font-variant-numeric:tabular-nums;line-height:1.1}
.bl-kpi[data-level=bad] strong{color:var(--bl-bad)}.bl-kpi[data-level=warn] strong{color:var(--bl-block)}
.bl-spark{width:100%;height:2.6rem;display:block}
.bl-spark .bl-s-wait{fill:var(--bl-wait);opacity:.75}.bl-spark .bl-s-run{fill:var(--bl-run);opacity:.85}
.bl-spark .bl-s-base{stroke:var(--border);stroke-width:1}
.bl-axis{display:flex;justify-content:space-between;color:var(--text-m);opacity:.85;font-size:.6rem}
.bl-kinds{display:flex;flex-direction:column;gap:.18rem}
.bl-krow{display:grid;grid-template-columns:minmax(0,11rem) minmax(0,1fr) 5.6rem;gap:.6rem;align-items:center}
.bl-krow .bl-kn{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text-s)}
.bl-kbar{display:flex;height:.5rem;border-radius:.25rem;overflow:hidden;background:var(--bl-track)}
.bl-kbar i{display:block;height:100%}
.bl-kbar .bl-b-done{background:var(--bl-ok)}.bl-kbar .bl-b-failed{background:var(--bl-bad)}
.bl-kbar .bl-b-blocked{background:var(--bl-block)}.bl-kbar .bl-b-open{background:var(--bl-wait)}
.bl-krow .bl-kv{text-align:right;color:var(--text-m);font-variant-numeric:tabular-nums;font-size:.64rem}
.bl-spend{display:flex;align-items:flex-end;gap:.25rem;height:2.2rem}
.bl-spend i{flex:0 1 2.4rem;background:var(--bl-accent);opacity:.7;border-radius:.15rem .15rem 0 0;min-height:1px}
.bl-sub{font-size:.6rem;letter-spacing:.16em;text-transform:uppercase;color:var(--text-m);opacity:.85;margin-top:.5rem}
@media(max-width:1439px){#bl-dial{width:min(100%,15.5rem)}}
@media(max-width:1023px){
  #bl-dial{width:min(100%,19rem)}
  .bl-now,.bl-next,.bl-wants,.bl-health{grid-column:span 12}
}
@media(max-width:640px){
  .bl-card{padding:.65rem .65rem}
  .bl-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
  .bl-elapsed{font-size:1.25rem}
  .bl-krow{grid-template-columns:minmax(0,7rem) minmax(0,1fr) 4.6rem}
  .bl-meta{width:100%;justify-content:space-between}
  .bl-joblist{max-height:13rem;flex-basis:100%}
  .bl-pulsewrap{height:5.5rem}
  .bl-axis{flex-wrap:wrap}.bl-axis span:nth-child(2){order:3;flex-basis:100%}
  .bl-fail{grid-template-columns:auto minmax(0,1fr)}.bl-fail .bl-when{grid-column:2}
  .bl-fail .bl-cause{white-space:normal}
}
@media(prefers-reduced-motion:reduce){
  .bl-root *{animation:none!important;transition:none!important}
}
"""


def tab_html() -> str:
    """The Brain tab's panel: a designed shell with loading text; the script fills it from the stream."""
    v = _html.escape(_js_version())
    return f"""
<!-- BRAIN TAB (live view) -->
<div id="tab-brain" role="tabpanel" aria-labelledby="tabbtn-brain" class="tab-content block-tab h-full overflow-y-auto">
<style>{_CSS}</style>
<div class="bl-root" id="bl-root" data-state="loading">
  <div class="bl-head">
    <span class="bl-orb" aria-hidden="true"></span>
    <span class="bl-stateword" id="bl-stateword">connecting</span>
    <span class="bl-headline" id="bl-headline" role="status" aria-live="polite">Reading the job store...</span>
    <span class="bl-meta"><span id="bl-clock" class="bl-num"></span><span id="bl-link" class="bl-link" data-link="waiting">connecting</span></span>
  </div>
  <div class="bl-banner" id="bl-banner" role="alert" hidden></div>
  <noscript><div class="bl-banner">This view draws itself with JavaScript, which is turned off here. The same data is at /api/brain-live/snapshot.</div></noscript>
  <div class="bl-grid">
    <section class="bl-card bl-now" aria-labelledby="bl-h-now">
      <div class="bl-h"><h2 id="bl-h-now">Now</h2><span id="bl-now-sub">the lease heartbeat, as it arrives</span></div>
      <div class="bl-pulsewrap"><canvas id="bl-pulse" role="img" aria-label="Heartbeat trace, last five minutes"></canvas></div>
      <div class="bl-pulsekey" aria-hidden="true"><span><b>tall beat</b> a worker renewed its lease on the task</span><span><b>small tick</b> the Brain server answered</span><span><b>gap in the line</b> it did not answer</span></div>
      <div id="bl-now-body"><p class="bl-dim">Looking for a running task...</p></div>
    </section>
    <section class="bl-card bl-next" aria-labelledby="bl-h-next">
      <div class="bl-h"><h2 id="bl-h-next">Next</h2><span id="bl-next-sub">the next 24 hours, your local time</span></div>
      <div class="bl-nextbody">
        <svg id="bl-dial" viewBox="0 0 300 300" role="img" aria-label="Scheduler dial"></svg>
        <ol class="bl-joblist" id="bl-joblist" aria-label="Scheduled jobs, soonest first"><li class="bl-dim">Reading the schedule...</li></ol>
      </div>
      <div id="bl-next-foot" class="bl-faint"></div>
    </section>
    <section class="bl-card bl-river" aria-labelledby="bl-h-river">
      <div class="bl-h"><h2 id="bl-h-river">Just happened</h2><span id="bl-river-sub">the last 48 hours, newest first; longer pill, longer run</span></div>
      <div class="bl-riverflow" id="bl-river"><span class="bl-dim">Reading the last 48 hours...</span></div>
      <div class="bl-readout" id="bl-readout" aria-live="off"></div>
      <div class="bl-legend" aria-hidden="true"><span><i style="background:var(--bl-ok)"></i>done</span><span><i style="background:var(--bl-bad)"></i>failed</span><span><i style="background:var(--bl-block)"></i>blocked</span><span><i style="background:var(--bl-run)"></i>running</span><span><i style="background:var(--bl-wait)"></i>waiting</span></div>
      <div class="bl-fails" id="bl-fails"></div>
      <div class="bl-detail" id="bl-detail" tabindex="-1"></div>
    </section>
    <section class="bl-card bl-wants" aria-labelledby="bl-h-wants">
      <div class="bl-h"><h2 id="bl-h-wants">Wants you</h2><span>what waits for a decision</span></div>
      <div id="bl-wants-body"><p class="bl-dim">Counting what waits...</p></div>
    </section>
    <section class="bl-card bl-health" aria-labelledby="bl-h-health">
      <div class="bl-h"><h2 id="bl-h-health">Health</h2><span>seven days of outcomes, 48 hours of queue</span></div>
      <div id="bl-health-body"><p class="bl-dim">Adding up the week...</p></div>
    </section>
  </div>
</div>
<script src="/static/{_JS_NAME}?v={v}" defer></script>
</div>
"""
