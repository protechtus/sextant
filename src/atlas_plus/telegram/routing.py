"""Two-way Telegram: the store that remembers who sent which message, and what was asked.

The bot used to be send-only for agents: a job pinged the chat and a reply to that ping went to the
local chat model, never to the job. This module is the memory that closes the loop:

* `sent`      one row per outbound message: Telegram's message id -> the sender (a session or job
              name), its kind, project, reference and text. A reply to that message can be routed.
* `questions` what an agent asked and is waiting on (`ask.py`), with the answer when it comes.
* `routed`    a log line for every message delivered to an agent: who, when, to whom, how.
* `senders`   when each sender last sent something, and whether it said it was done.
* `settings`  a small registry: the steward session's name, the board file, mutes, quiet hours.
* `outlog`    what was sent when, for the flood limit and the duplicate check (`outbound.py`).

Why its own SQLite file beside the claims board (`<state dir>/telegram/routing.sqlite`) and not
tables inside `coord/claims.sqlite`: the claims board drops notes after two weeks and every one of
its transactions sweeps expired claims; a question that timed out must stay listed until somebody
answers or dismisses it, and the bot should be able to write a message id without taking the lock
two editing sessions are racing for. Delivery to an agent still uses the claims board's notes
(`coord.store.note`), so an agent has ONE inbox whoever wrote to it.

Everything stored here is text. Nothing in this module runs a command, and an answer is returned
to its asker verbatim: it answers that question and approves nothing else.

A local process that runs as you can write this file directly. The allowlist protects the remote
door (who may talk to the bot); it does not make local code trustworthy.
"""

from __future__ import annotations

import json
import secrets
import socket
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ALIVE_S = 30 * 60               # a sender that sent something this recently is taken to be alive
POLL_FRESH_S = 90               # an asker that polled its question this recently is still waiting
MAX_TEXT = 3500                 # kept text per message (Telegram's own limit is 4096)
MAX_NAME = 120
KEEP_SENT_S = 30 * 24 * 3600    # message ids older than this are dropped on the next write
KEEP_OUTLOG_S = 24 * 3600

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sent (
    chat_id     TEXT NOT NULL,
    message_id  INTEGER NOT NULL,
    sender      TEXT NOT NULL,
    kind        TEXT NOT NULL,
    project     TEXT NOT NULL,
    ref         TEXT NOT NULL,
    host        TEXT NOT NULL,
    body        TEXT NOT NULL,
    question_id TEXT NOT NULL DEFAULT '',
    created     REAL NOT NULL,
    PRIMARY KEY (chat_id, message_id)
);
CREATE TABLE IF NOT EXISTS questions (
    id          TEXT PRIMARY KEY,
    sender      TEXT NOT NULL,
    host        TEXT NOT NULL,
    project     TEXT NOT NULL,
    ref         TEXT NOT NULL,
    question    TEXT NOT NULL,
    choices     TEXT NOT NULL,      -- JSON list of strings
    created     REAL NOT NULL,
    deadline    REAL NOT NULL,
    polled      REAL NOT NULL,
    status      TEXT NOT NULL,      -- open | answered | unanswered | dismissed
    answer      TEXT NOT NULL DEFAULT '',
    answered_by TEXT NOT NULL DEFAULT '',
    answered_at REAL NOT NULL DEFAULT 0,
    via         TEXT NOT NULL DEFAULT '',
    late        INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS routed (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    at        REAL NOT NULL,
    by_user   TEXT NOT NULL,
    recipient TEXT NOT NULL,
    how       TEXT NOT NULL,        -- reply | to | steward | answer | button
    body      TEXT NOT NULL,
    note_id   TEXT NOT NULL DEFAULT '',
    chat_id   TEXT NOT NULL DEFAULT '',
    state     TEXT NOT NULL DEFAULT '',
    ack_told  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS senders (
    name      TEXT PRIMARY KEY,
    host      TEXT NOT NULL,
    last_seen REAL NOT NULL,
    ended     REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    at    REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS outlog (
    sender TEXT NOT NULL,
    bucket TEXT NOT NULL,
    digest TEXT NOT NULL,
    at     REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS outlog_sender ON outlog(sender, at);
"""


# ---- small helpers --------------------------------------------------------------------------------

def db_path() -> Path:
    """Where the store lives: `<state dir>/telegram/routing.sqlite`, read at call time.
    ATLAS_TELEGRAM_ROUTING_DB (an absolute path) names another file; only this function reads it."""
    from atlas_plus import paths as _paths

    return _paths._env_path("ATLAS_TELEGRAM_ROUTING_DB", _paths.state_dir() / "telegram" / "routing.sqlite")


def clean(text: object, limit: int = MAX_TEXT) -> str:
    """Printable text with its line breaks kept; other control characters become spaces."""
    s = "".join(c if (c == "\n" or (c >= " " and not ("\x7f" <= c <= "\x9f"))) else " " for c in str(text or ""))
    lines = [" ".join(line.split()) for line in s.split("\n")]
    return "\n".join(lines).strip()[:limit]


def name(text: object) -> str:
    """A sender or session name: one line, capped (the same shape the claims board keeps)."""
    return " ".join(clean(text, MAX_NAME * 2).split())[:MAX_NAME]


def host_name() -> str:
    try:
        return name(socket.gethostname()) or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def clock(ts: float) -> str:
    """Local wall-clock time a person reads: `14:05`, with the date when it is not today."""
    then = datetime.fromtimestamp(ts)
    if then.date() == datetime.now().date():
        return then.strftime("%H:%M")
    return then.strftime("%Y-%m-%d %H:%M")


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def ago(seconds: float) -> str:
    m = int(max(0, seconds)) // 60
    if m < 1:
        return "under a minute"
    if m < 120:
        return "1 minute" if m == 1 else f"{m} minutes"
    h = m // 60
    return f"{h} hours" if h < 48 else f"{h // 24} days"


def redact(text: str) -> tuple[str, bool]:
    """The text with anything shaped like a secret masked, and whether anything was masked.
    Uses the product's one redaction helper; if it cannot be loaded the text is refused, not sent."""
    from atlas_plus import redaction

    out = redaction.redact(text) or ""
    return out, out != (text or "")


@contextmanager
def _tx(db: Path | None = None):
    """One write transaction (the same pattern as the claims board: lock at BEGIN, short, rolls back
    whole when the process dies in the middle)."""
    path = Path(db) if db is not None else db_path()
    from atlas_plus._fsutil import make_private_dir

    make_private_dir(path.parent)
    conn = sqlite3.connect(str(path), timeout=15.0, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _SCHEMA.split(";"):
                if stmt.strip():
                    conn.execute(stmt)
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
    finally:
        conn.close()


def _absent(db: Path | None) -> bool:
    try:
        return not (Path(db) if db is not None else db_path()).exists()
    except OSError:
        return False


# ---- message id -> sender -------------------------------------------------------------------------

def record_sent(chat_id: object, message_id: int, sender: str, *, kind: str = "info", project: str = "",
                ref: str = "", host: str | None = None, text: str = "", question_id: str = "",
                touch: bool = True, now: float | None = None, db: Path | None = None) -> None:
    """Remember that this Telegram message came from this sender, so a reply can find its way back.
    `touch=False` when the bot re-posts a sender's message itself (the sender did nothing just now)."""
    now = time.time() if now is None else now
    with _tx(db) as conn:
        conn.execute("DELETE FROM sent WHERE created <= ?", (now - KEEP_SENT_S,))
        conn.execute(
            "INSERT OR REPLACE INTO sent (chat_id, message_id, sender, kind, project, ref, host, body, "
            "question_id, created) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (str(chat_id), int(message_id), name(sender), name(kind), name(project), name(ref),
             name(host) or host_name(), clean(text), question_id, now))
        if touch:
            _touch(conn, sender, host, now)


def lookup_sent(chat_id: object, message_id: object, *, db: Path | None = None) -> dict | None:
    """Who sent this message, or None when nobody recorded it (then a reply behaves as before)."""
    if _absent(db):
        return None
    try:
        mid = int(message_id)
    except (TypeError, ValueError):
        return None
    with _tx(db) as conn:
        row = conn.execute("SELECT * FROM sent WHERE chat_id = ? AND message_id = ?", (str(chat_id), mid)).fetchone()
    if row is None:
        return None
    return {"chat_id": row["chat_id"], "message_id": row["message_id"], "sender": row["sender"],
            "kind": row["kind"], "project": row["project"], "ref": row["ref"], "host": row["host"],
            "text": row["body"], "question_id": row["question_id"], "created": iso(row["created"])}


# ---- senders: who is still there ------------------------------------------------------------------

def _touch(conn: sqlite3.Connection, sender: str, host: str | None, now: float, *, ended: bool = False) -> None:
    who = name(sender)
    if not who:
        return
    conn.execute(
        "INSERT INTO senders (name, host, last_seen, ended) VALUES (?,?,?,?) "
        "ON CONFLICT(name) DO UPDATE SET host = excluded.host, last_seen = excluded.last_seen, ended = excluded.ended",
        (who, name(host) or host_name(), now, now if ended else 0))


def touch_sender(sender: str, *, host: str | None = None, ended: bool = False,
                 now: float | None = None, db: Path | None = None) -> None:
    """A sender is here (or, with `ended`, says it is done: replies to it are told so)."""
    now = time.time() if now is None else now
    with _tx(db) as conn:
        _touch(conn, sender, host, now, ended=ended)


def senders(*, db: Path | None = None) -> list[dict]:
    if _absent(db):
        return []
    with _tx(db) as conn:
        rows = conn.execute("SELECT * FROM senders ORDER BY last_seen DESC").fetchall()
    return [{"name": r["name"], "host": r["host"], "last_seen": r["last_seen"], "ended": r["ended"]} for r in rows]


def liveness(sender: str, *, now: float | None = None, db: Path | None = None, claims_db: Path | None = None) -> dict:
    """Is this sender still there to read what is sent to it? `{"state": alive|ended|silent, "why"}`.

    alive: it holds a live claim on the claims board, or it is waiting on a question right now, or
    it sent a message in the last half hour. ended: it said so with its last message. silent: none
    of those (it may have ended without saying, or it is a long job between messages)."""
    who = name(sender)
    now = time.time() if now is None else now
    row = None
    waiting = False
    if not _absent(db):
        with _tx(db) as conn:
            row = conn.execute("SELECT * FROM senders WHERE name = ?", (who,)).fetchone()
            q = conn.execute("SELECT 1 FROM questions WHERE sender = ? AND status = 'open' AND deadline > ? "
                             "AND polled > ? LIMIT 1", (who, now, now - POLL_FRESH_S)).fetchone()
            waiting = q is not None
    if waiting:
        return {"state": "alive", "why": "it is waiting on a question right now"}
    if row is not None and row["ended"]:
        return {"state": "ended", "why": f"it said it was done at {clock(row['ended'])}"}
    try:
        from atlas_plus.coord import store as _claims

        if _claims.list_claims(who, now=now, db=claims_db):
            return {"state": "alive", "why": "it holds a live claim on the claims board"}
    except Exception:  # noqa: BLE001 - a board that cannot be read is not evidence either way
        pass
    if row is not None and now - row["last_seen"] <= ALIVE_S:
        return {"state": "alive", "why": f"it last sent a message {ago(now - row['last_seen'])} ago"}
    if row is not None:
        return {"state": "silent", "why": f"nothing from it for {ago(now - row['last_seen'])} and it holds no claim"}
    return {"state": "silent", "why": "it has sent nothing through this channel and holds no claim"}


# ---- questions ------------------------------------------------------------------------------------

def _q(row: sqlite3.Row, now: float) -> dict:
    status = row["status"]
    if status == "open" and now > row["deadline"]:
        status = "unanswered"       # the asker's wait is over even if it died before saying so
    return {
        "id": row["id"], "sender": row["sender"], "host": row["host"], "project": row["project"],
        "ref": row["ref"], "question": row["question"], "choices": json.loads(row["choices"]),
        "created": iso(row["created"]), "created_ts": row["created"], "deadline": iso(row["deadline"]),
        "deadline_ts": row["deadline"], "status": status, "answer": row["answer"],
        "answered_by": row["answered_by"],
        "answered_at": iso(row["answered_at"]) if row["answered_at"] else "",
        "via": row["via"], "late": bool(row["late"]), "age_s": max(0, int(now - row["created"])),
    }


def create_question(sender: str, question: str, choices: list[str] | tuple[str, ...] = (), *,
                    timeout_s: float = 1800, host: str | None = None, project: str = "", ref: str = "",
                    now: float | None = None, db: Path | None = None) -> dict:
    """Record a question an agent is about to wait on. An identical open question from the same
    sender is returned instead of a second copy (a loop that asks twice gets one question)."""
    who, text = name(sender), clean(question, 1500)
    if not who:
        return {"ok": False, "error": "a question needs the asker's name (the session or job that waits)."}
    if not text:
        return {"ok": False, "error": "a question needs text."}
    opts = [clean(c, 60).replace("\n", " ") for c in choices if clean(c, 60)][:8]
    now = time.time() if now is None else now
    with _tx(db) as conn:
        same = conn.execute("SELECT * FROM questions WHERE sender = ? AND question = ? AND status = 'open' "
                            "AND deadline > ?", (who, text, now)).fetchone()
        if same is not None:
            return {"ok": True, "question": _q(same, now), "existing": True}
        qid = "Q-" + secrets.token_hex(3)
        conn.execute(
            "INSERT INTO questions (id, sender, host, project, ref, question, choices, created, deadline, "
            "polled, status) VALUES (?,?,?,?,?,?,?,?,?,?, 'open')",
            (qid, who, name(host) or host_name(), name(project), name(ref), text, json.dumps(opts),
             now, now + max(1.0, float(timeout_s)), now))
        _touch(conn, who, host, now)
        row = conn.execute("SELECT * FROM questions WHERE id = ?", (qid,)).fetchone()
        return {"ok": True, "question": _q(row, now), "existing": False}


def get_question(question_id: str, *, poll: bool = False, now: float | None = None, db: Path | None = None) -> dict | None:
    """One question. With `poll`, also notes that its asker is still waiting on it."""
    if _absent(db):
        return None
    now = time.time() if now is None else now
    with _tx(db) as conn:
        if poll:
            conn.execute("UPDATE questions SET polled = ? WHERE id = ? AND status = 'open'", (now, question_id.strip()))
        row = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id.strip(),)).fetchone()
    return None if row is None else _q(row, now)


def give_up(question_id: str, *, now: float | None = None, db: Path | None = None) -> None:
    """The asker stopped waiting: the question stays listed as unanswered, it does not vanish."""
    with _tx(db) as conn:
        conn.execute("UPDATE questions SET status = 'unanswered' WHERE id = ? AND status = 'open'", (question_id.strip(),))


def answer_question(question_id: str, text: str, *, by: str, via: str,
                    now: float | None = None, db: Path | None = None) -> dict:
    """Store the answer to one question. The first answer stands: a second one is refused and the
    caller is told what was already recorded. `late` is true when the asker had stopped waiting."""
    body = clean(text, 2000)
    if not body:
        return {"ok": False, "error": "an answer needs text."}
    now = time.time() if now is None else now
    with _tx(db) as conn:
        row = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id.strip(),)).fetchone()
        if row is None:
            return {"ok": False, "error": f"no question {question_id}."}
        if row["status"] in ("answered", "dismissed"):
            return {"ok": False, "already": True, "question": _q(row, now),
                    "error": f"{row['id']} was already {row['status']}"
                             + (f" at {clock(row['answered_at'])}: {row['answer']}" if row["status"] == "answered" else "")}
        late = row["status"] == "unanswered" or now > row["deadline"]
        conn.execute("UPDATE questions SET status = 'answered', answer = ?, answered_by = ?, answered_at = ?, "
                     "via = ?, late = ? WHERE id = ?", (body, name(by), now, name(via), 1 if late else 0, row["id"]))
        row = conn.execute("SELECT * FROM questions WHERE id = ?", (row["id"],)).fetchone()
        return {"ok": True, "late": late, "question": _q(row, now)}


def dismiss_question(question_id: str, *, db: Path | None = None) -> bool:
    with _tx(db) as conn:
        cur = conn.execute("UPDATE questions SET status = 'dismissed' WHERE id = ? AND status IN ('open','unanswered')",
                           (question_id.strip(),))
        return bool(cur.rowcount)


def waiting(*, now: float | None = None, db: Path | None = None) -> list[dict]:
    """Every question nobody has answered, oldest first: the ones an asker is still waiting on and
    the ones that timed out."""
    if _absent(db):
        return []
    now = time.time() if now is None else now
    with _tx(db) as conn:
        rows = conn.execute("SELECT * FROM questions WHERE status IN ('open','unanswered') ORDER BY created ASC").fetchall()
    return [_q(r, now) for r in rows]


# ---- the log of what was routed -------------------------------------------------------------------

def log_routed(by_user: str, recipient: str, how: str, text: str, *, note_id: str = "", chat_id: object = "",
               state: str = "", now: float | None = None, db: Path | None = None) -> int:
    """One line per message delivered to an agent: who, when, to whom, by which door."""
    now = time.time() if now is None else now
    with _tx(db) as conn:
        cur = conn.execute("INSERT INTO routed (at, by_user, recipient, how, body, note_id, chat_id, state) "
                           "VALUES (?,?,?,?,?,?,?,?)",
                           (now, name(by_user), name(recipient), name(how), clean(text, 2000), note_id, str(chat_id), state))
        return int(cur.lastrowid or 0)


def routed_log(limit: int = 50, *, db: Path | None = None) -> list[dict]:
    if _absent(db):
        return []
    with _tx(db) as conn:
        rows = conn.execute("SELECT * FROM routed ORDER BY id DESC LIMIT ?", (max(1, int(limit)),)).fetchall()
    return [{"id": r["id"], "at": iso(r["at"]), "by": r["by_user"], "to": r["recipient"], "how": r["how"],
             "text": r["body"], "note_id": r["note_id"], "state": r["state"]} for r in rows]


def unacked_routes(*, max_age_s: float = 24 * 3600, now: float | None = None, db: Path | None = None) -> list[dict]:
    """Routed notes whose acknowledgement the person has not been told about yet."""
    if _absent(db):
        return []
    now = time.time() if now is None else now
    with _tx(db) as conn:
        rows = conn.execute("SELECT * FROM routed WHERE note_id != '' AND ack_told = 0 AND at > ? ORDER BY id ASC",
                            (now - max_age_s,)).fetchall()
    return [{"id": r["id"], "to": r["recipient"], "note_id": r["note_id"], "chat_id": r["chat_id"],
             "by": r["by_user"], "at": r["at"]} for r in rows]


def mark_ack_told(route_id: int, *, db: Path | None = None) -> None:
    with _tx(db) as conn:
        conn.execute("UPDATE routed SET ack_told = 1 WHERE id = ?", (int(route_id),))


# ---- settings: the small registry -----------------------------------------------------------------

SETTING_KEYS = ("steward", "board", "quiet_hours")


def get_setting(key: str, default: str = "", *, db: Path | None = None) -> str:
    if _absent(db):
        return default
    with _tx(db) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return default if row is None else row["value"]


def set_setting(key: str, value: str, *, now: float | None = None, db: Path | None = None) -> None:
    now = time.time() if now is None else now
    with _tx(db) as conn:
        if value == "":
            conn.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            conn.execute("INSERT INTO settings (key, value, at) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET "
                         "value = excluded.value, at = excluded.at", (key, clean(value, 500), now))


def settings(*, db: Path | None = None) -> dict:
    if _absent(db):
        return {}
    with _tx(db) as conn:
        return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings ORDER BY key")}


def mute(project: str, level: str = "info", *, db: Path | None = None) -> None:
    """Silence one project: `info` holds its info and test lines (questions and alerts still come),
    `all` holds everything, `off` lifts the mute."""
    key = "mute:" + name(project).casefold()
    set_setting(key, "" if level == "off" else ("all" if level == "all" else "info"), db=db)


def mutes(*, db: Path | None = None) -> dict:
    return {k[5:]: v for k, v in settings(db=db).items() if k.startswith("mute:")}
