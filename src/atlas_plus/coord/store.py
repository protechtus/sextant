"""The claims store: one SQLite file in the state folder, every operation one short transaction.

Why SQLite and not a JSON file with a lock beside it: the standard library ships it, it needs no
server, and `BEGIN IMMEDIATE` gives the one property this board exists for (of two sessions that ask
for the same file at the same moment, exactly one is told yes) without a hand-made lock that a
killed process would leave behind. A writer that dies in the middle leaves no half-written file:
the transaction rolls back. The file sits beside Brain's own state database, in its own folder, and
shares no table with it.

Nothing here raises for an ordinary "no": a refused claim, an unknown id and a missing session name
come back as `{"ok": False, "error": ...}` with the text a person or an agent can act on.
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import globs as _globs

DEFAULT_LEASE_S = 3600          # one hour without a heartbeat and the claim is gone
MAX_LEASE_S = 24 * 3600         # nobody parks a claim for longer than a day without renewing
MIN_LEASE_S = 1
NOTE_KEEP_S = 14 * 24 * 3600    # notes older than this are dropped on the next write
_MAX_INTENT = 200
_MAX_NOTE = 2000
_MAX_NAME = 120
_MAX_GLOBS = 64
EVERYONE = "*"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    id        TEXT PRIMARY KEY,
    session   TEXT NOT NULL,
    host      TEXT NOT NULL,
    cwd       TEXT NOT NULL,
    intent    TEXT NOT NULL,
    globs     TEXT NOT NULL,   -- JSON list, normalized (what overlap is worked out on)
    asked     TEXT NOT NULL,   -- JSON list, as the session typed them (what people read)
    lane      TEXT NOT NULL,
    shared    INTEGER NOT NULL,
    created   REAL NOT NULL,
    heartbeat REAL NOT NULL,
    lease_s   INTEGER NOT NULL,
    expires   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS claims_session ON claims(session);
CREATE TABLE IF NOT EXISTS notes (
    id        TEXT PRIMARY KEY,
    sender    TEXT NOT NULL,
    recipient TEXT NOT NULL,
    host      TEXT NOT NULL,
    body      TEXT NOT NULL,
    created   REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS acks (
    note_id TEXT NOT NULL,
    session TEXT NOT NULL,
    at      REAL NOT NULL,
    PRIMARY KEY (note_id, session)
);
"""


# ---- small helpers --------------------------------------------------------------------------------

def db_path() -> Path:
    """Where the board lives: `<state dir>/coord/claims.sqlite`, read at call time.
    ATLAS_CLAIMS_DB (an absolute path) names another file; only this function reads it."""
    from atlas_plus import paths as _paths

    return _paths._env_path("ATLAS_CLAIMS_DB", _paths.state_dir() / "coord" / "claims.sqlite")


def _clean(text: object, limit: int) -> str:
    """One line of printable text: control characters become spaces, the length is capped."""
    s = "".join(c if (c >= " " and not ("\x7f" <= c <= "\x9f")) else " " for c in str(text or ""))
    return " ".join(s.split())[:limit]


def _name(text: object) -> str:
    return _clean(text, _MAX_NAME)


def session_from_env() -> str:
    """The session name a command line run inherits: ATLAS_SESSION_NAME (or its SEXTANT_ twin),
    else the id Claude Code gives the shells it starts. Empty when neither is set."""
    try:
        from atlas_plus import _envnames
        _envnames.adopt_one("ATLAS_SESSION_NAME")
    except Exception:  # noqa: BLE001 - the name is a convenience, never a reason to fail
        pass
    for var in ("ATLAS_SESSION_NAME", "CLAUDE_CODE_SESSION_ID"):
        value = _name(os.environ.get(var, ""))
        if value:
            return value
    return ""


def _host() -> str:
    try:
        return _name(socket.gethostname()) or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _lease(lease_s: int | None) -> int:
    if lease_s is None:
        raw = os.environ.get("ATLAS_CLAIMS_LEASE_S", "").strip()
        try:
            lease_s = int(raw) if raw else DEFAULT_LEASE_S
        except ValueError:
            lease_s = DEFAULT_LEASE_S
    return max(MIN_LEASE_S, min(int(lease_s), MAX_LEASE_S))


@contextmanager
def _tx(db: Path | None = None):
    """One write transaction. The lock is taken at BEGIN, so a read-then-write inside it cannot
    interleave with another process's; a second process waits (up to 15 s) for its turn."""
    path = Path(db) if db is not None else db_path()
    from atlas_plus._fsutil import make_private_dir

    make_private_dir(path.parent)
    conn = sqlite3.connect(str(path), timeout=15.0, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("BEGIN IMMEDIATE")
        try:
            # statement by statement: executescript would commit and drop the write lock
            for stmt in _SCHEMA.split(";"):
                if stmt.strip():
                    conn.execute(stmt)
            # The folder as the session gave it, for people to read (`cwd` stays the match key).
            # A board made before this column existed gets it here; its old rows show the key.
            if "cwd_shown" not in {r[1] for r in conn.execute("PRAGMA table_info(claims)")}:
                conn.execute("ALTER TABLE claims ADD COLUMN cwd_shown TEXT NOT NULL DEFAULT ''")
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
    """No board file yet: a question about it is answered "nothing" without creating one."""
    try:
        return not (Path(db) if db is not None else db_path()).exists()
    except OSError:
        return False


def _drop_expired(conn: sqlite3.Connection, now: float) -> int:
    cur = conn.execute("DELETE FROM claims WHERE expires <= ?", (now,))
    conn.execute("DELETE FROM notes WHERE created <= ?", (now - NOTE_KEEP_S,))
    conn.execute("DELETE FROM acks WHERE note_id NOT IN (SELECT id FROM notes)")
    return cur.rowcount or 0


def _claim_dict(row: sqlite3.Row, now: float) -> dict:
    return {
        "id": row["id"],
        "session": row["session"],
        "host": row["host"],
        "cwd": row["cwd"],
        "folder": row["cwd_shown"] or row["cwd"],
        "intent": row["intent"],
        "globs": json.loads(row["asked"]),
        "normalized": json.loads(row["globs"]),
        "lane": row["lane"],
        "shared": bool(row["shared"]),
        "created": _iso(row["created"]),
        "heartbeat": _iso(row["heartbeat"]),
        "expires": _iso(row["expires"]),
        "heartbeat_age_s": max(0, int(now - row["heartbeat"])),
        "expires_in_s": max(0, int(row["expires"] - now)),
    }


def _live(conn: sqlite3.Connection, now: float) -> list[dict]:
    rows = conn.execute("SELECT * FROM claims WHERE expires > ? ORDER BY heartbeat ASC, created ASC", (now,))
    return [_claim_dict(r, now) for r in rows]


def minutes(seconds: int, *, up: bool = False) -> str:
    """A duration a person reads, in minutes (the unit `--lease` takes)."""
    m = (int(seconds) + 59) // 60 if up else int(seconds) // 60
    if m < 1:
        return "under a minute"
    return "1 minute" if m == 1 else f"{m} minutes"


def timing(c: dict) -> str:
    """When the claim was last renewed and when it ends unless it is renewed again."""
    return (f"{minutes(c['heartbeat_age_s'])} ago, "
            f"ends in {minutes(c['expires_in_s'], up=True)} unless renewed")


def _holder_line(c: dict) -> str:
    what = ", ".join(c["globs"]) or (f"lane {c['lane']}" if c["lane"] else "")
    if c["globs"] and c["lane"]:
        what += f" (lane {c['lane']})"
    return (f"{c['session']} on {c['host']} holds {what}: {c['intent'] or 'no intent given'} "
            f"(claim {c['id']}, renewed {timing(c)})")


def _conflicts(claims: list[dict], session: str, normalized: list[str], lane: str) -> list[dict]:
    """Live claims of OTHER sessions that meet these globs or this lane, each with the reason."""
    out = []
    lane_key = lane.casefold()
    for c in claims:
        if c["session"] == session:
            continue
        pairs = _globs.any_overlap(normalized, c["normalized"])
        same_lane = bool(lane_key) and c["lane"].casefold() == lane_key
        if pairs or same_lane:
            hit = dict(c)
            hit["overlap"] = [{"yours": m, "theirs": t} for m, t in pairs]
            hit["same_lane"] = same_lane
            out.append(hit)
    return out


# ---- claims ---------------------------------------------------------------------------------------

def claim(
    session: str,
    intent: str,
    globs: list[str] | tuple[str, ...] = (),
    lane: str = "",
    *,
    cwd: str | None = None,
    host: str | None = None,
    shared: bool = False,
    lease_s: int | None = None,
    now: float | None = None,
    db: Path | None = None,
) -> dict:
    """Say what this session holds. Refused, naming the holder, when the globs or the lane meet a
    live claim of another session, unless `shared` (then it is recorded and the others are listed).

    Returns `{"ok": True, "claim": {...}, "overlaps": [...], "already_yours": [...], "renewed_existing": ""}` or
    `{"ok": False, "refused": True, "holders": [...], "error": "..."}`. `already_yours` lists the ids of this
    session's own live claims that meet the new one. When one of them holds exactly the same paths, lane and
    shared flag, no second claim is added: that claim is renewed and its id is `renewed_existing` (AG147).
    """
    session = _name(session)
    if not session:
        return {"ok": False, "error": "a claim needs a session name (who is holding this)."}
    lane = _name(lane)
    asked = [g.strip() for g in globs if str(g).strip()][:_MAX_GLOBS]
    if not asked and not lane:
        return {"ok": False, "error": "a claim needs at least one path or glob, or a lane or ticket id."}
    cwd = str(cwd if cwd is not None else os.getcwd())
    normalized = [n for n in (_globs.normalize(g, cwd) for g in asked) if n]
    lease = _lease(lease_s)
    now = time.time() if now is None else now
    with _tx(db) as conn:
        _drop_expired(conn, now)
        holders = _conflicts(_live(conn, now), session, normalized, lane)
        if holders and not shared:
            lines = "; ".join(_holder_line(h) for h in holders)
            why = f"refused: {lines}. Ask the holder (a note), wait for the lease, or claim it shared."
            # A refusal is the board's answer, not a failed call: `reason` carries it. `error` keeps
            # the same text because clients written before `reason` existed read it.
            return {"ok": False, "refused": True, "holders": holders, "reason": why, "error": why}
        mine = [c for c in _live(conn, now) if c["session"] == session and (
            _globs.any_overlap(normalized, c["normalized"]) or (bool(lane) and c["lane"].casefold() == lane.casefold()))]
        already = [c["id"] for c in mine]
        same = next((c for c in mine if sorted(c["normalized"]) == sorted(normalized)
                     and c["lane"].casefold() == lane.casefold() and c["shared"] == bool(shared)), None)
        if same is not None:
            # the asker holds exactly this already: renew it, never record a silent duplicate (AG143 F1)
            if lease_s is not None:
                conn.execute("UPDATE claims SET lease_s = ? WHERE id = ?", (lease, same["id"]))
            conn.execute("UPDATE claims SET heartbeat = ?, expires = ? + lease_s WHERE session = ?", (now, now, session))
            row = conn.execute("SELECT * FROM claims WHERE id = ?", (same["id"],)).fetchone()
            return {"ok": True, "claim": _claim_dict(row, now), "overlaps": holders,
                    "already_yours": already, "renewed_existing": same["id"]}
        cid = "C-" + secrets.token_hex(4)
        conn.execute(
            "INSERT INTO claims (id, session, host, cwd, intent, globs, asked, lane, shared, created, "
            "heartbeat, lease_s, expires, cwd_shown) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cid, session, _name(host) or _host(), _globs.normalize(cwd) or cwd, _clean(intent, _MAX_INTENT),
             json.dumps(normalized), json.dumps(asked), lane, 1 if shared else 0, now, now, lease, now + lease,
             _clean(cwd, 1000)),
        )
        # a session that is at work is alive: its other claims move with this one
        conn.execute("UPDATE claims SET heartbeat = ?, expires = ? + lease_s WHERE session = ?", (now, now, session))
        row = conn.execute("SELECT * FROM claims WHERE id = ?", (cid,)).fetchone()
        return {"ok": True, "claim": _claim_dict(row, now), "overlaps": holders,
                "already_yours": already, "renewed_existing": ""}


def renew(
    session: str,
    claim_id: str = "",
    *,
    lease_s: int | None = None,
    now: float | None = None,
    db: Path | None = None,
) -> dict:
    """Heartbeat: push the expiry of one claim (or all of the session's) a full lease ahead.
    A claim that already expired is gone and is not brought back: claim it again."""
    session = _name(session)
    if not session:
        return {"ok": False, "error": "renew needs the session name the claim was made under."}
    now = time.time() if now is None else now
    with _tx(db) as conn:
        _drop_expired(conn, now)
        where, args = "session = ?", [session]
        if claim_id:
            where += " AND id = ?"
            args.append(claim_id.strip())
        if lease_s is not None:
            conn.execute(f"UPDATE claims SET lease_s = ? WHERE {where}", [_lease(lease_s), *args])
        cur = conn.execute(f"UPDATE claims SET heartbeat = ?, expires = ? + lease_s WHERE {where}", [now, now, *args])
        mine = [c for c in _live(conn, now) if c["session"] == session]
        if claim_id and not cur.rowcount:
            return {"ok": False, "renewed": 0, "claims": mine,
                    "error": f"no live claim {claim_id} for {session} (it expired or was released): claim it again."}
        return {"ok": True, "renewed": cur.rowcount or 0, "claims": mine}


def release(
    session: str,
    claim_id: str = "",
    *,
    force: bool = False,
    now: float | None = None,
    db: Path | None = None,
) -> dict:
    """Give up one claim, or every claim of the session when no id is given. Only the holder can
    release, except with `force` (the person at the keyboard clearing a dead session's claim)."""
    session = _name(session)
    claim_id = (claim_id or "").strip()
    if not session and not (force and claim_id):
        return {"ok": False, "error": "release needs the session name the claim was made under."}
    now = time.time() if now is None else now
    with _tx(db) as conn:
        _drop_expired(conn, now)
        if claim_id:
            row = conn.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
            if row is None:
                return {"ok": False, "released": [], "error": f"no live claim {claim_id} (it expired or was released)."}
            if row["session"] != session and not force:
                return {"ok": False, "released": [],
                        "error": f"claim {claim_id} belongs to {row['session']}, not {session}: only its holder releases it."}
            conn.execute("DELETE FROM claims WHERE id = ?", (claim_id,))
            return {"ok": True, "released": [_claim_dict(row, now)]}
        rows = conn.execute("SELECT * FROM claims WHERE session = ?", (session,)).fetchall()
        conn.execute("DELETE FROM claims WHERE session = ?", (session,))
        return {"ok": True, "released": [_claim_dict(r, now) for r in rows]}


def list_claims(session: str = "", *, now: float | None = None, db: Path | None = None) -> list[dict]:
    """Who holds what, oldest heartbeat first (the claim most likely to be stale leads)."""
    now = time.time() if now is None else now
    session = _name(session)
    if _absent(db):
        return []
    with _tx(db) as conn:
        _drop_expired(conn, now)
        live = _live(conn, now)
    return [c for c in live if not session or c["session"] == session]


def check(
    path: str,
    *,
    cwd: str | None = None,
    session: str = "",
    now: float | None = None,
    db: Path | None = None,
) -> dict:
    """Who holds this file (or anything under this folder)? `session`, when given, splits the
    answer into the caller's own claims and other sessions'."""
    now = time.time() if now is None else now
    session = _name(session)
    norm = _globs.normalize(path, str(cwd if cwd is not None else os.getcwd()))
    if _absent(db):
        live = []
    else:
        with _tx(db) as conn:
            _drop_expired(conn, now)
            live = _live(conn, now)
    holders = [c for c in live if norm and any(_globs.overlap(norm, g) for g in c["normalized"])]
    others = [c for c in holders if c["session"] != session]
    mine = [c for c in holders if session and c["session"] == session]
    # The asker claimed it shared AFTER another claim existed: it was shown that holder and chose
    # to work beside it. Another session's shared claim was made the same way. Neither says stop.
    my_shared_since = min((c["created"] for c in mine if c["shared"]), default=None)
    shared_with, exclusive = [], []
    for c in others:
        alongside = my_shared_since is not None and my_shared_since >= c["created"]
        (shared_with if (c["shared"] or alongside) else exclusive).append(c)
    if exclusive:
        verdict = "held"
    elif shared_with:
        verdict = "shared"
    else:
        verdict = "yours" if mine else "free"
    return {
        "path": path, "normalized": norm,
        "held": bool(others), "holders": others,
        "mine": mine,
        # added in sweep 43 (the keys above keep their meaning): `blocked` is the one that says stop
        "shared_with": shared_with, "exclusive": exclusive,
        "blocked": bool(exclusive), "verdict": verdict,
    }


# ---- notes ----------------------------------------------------------------------------------------

def note(
    sender: str,
    recipient: str,
    body: str,
    *,
    host: str | None = None,
    now: float | None = None,
    db: Path | None = None,
) -> dict:
    """Leave a short note for another session (or `*` for every session). It waits on the board
    until the reader acknowledges it."""
    sender, recipient = _name(sender), _name(recipient)
    text = _clean(body, _MAX_NOTE)
    if not sender:
        return {"ok": False, "error": "a note needs the sender's session name."}
    if not recipient:
        return {"ok": False, "error": "a note needs a recipient: a session name, or * for every session."}
    if not text:
        return {"ok": False, "error": "a note needs text."}
    now = time.time() if now is None else now
    with _tx(db) as conn:
        _drop_expired(conn, now)
        nid = "N-" + secrets.token_hex(4)
        conn.execute("INSERT INTO notes (id, sender, recipient, host, body, created) VALUES (?,?,?,?,?,?)",
                     (nid, sender, recipient, _name(host) or _host(), text, now))
    return {"ok": True, "note": {"id": nid, "from": sender, "to": recipient, "text": text, "created": _iso(now)}}


def _note_dict(row: sqlite3.Row, acks: list[sqlite3.Row], now: float) -> dict:
    return {
        "id": row["id"], "from": row["sender"], "to": row["recipient"], "host": row["host"],
        "text": row["body"], "created": _iso(row["created"]), "age_s": max(0, int(now - row["created"])),
        "acks": [{"by": a["session"], "at": _iso(a["at"])} for a in acks],
    }


def _notes(conn: sqlite3.Connection, where: str, args: list, now: float) -> list[dict]:
    rows = conn.execute(f"SELECT * FROM notes WHERE {where} ORDER BY created ASC", args).fetchall()
    out = []
    for r in rows:
        acks = conn.execute("SELECT * FROM acks WHERE note_id = ? ORDER BY at ASC", (r["id"],)).fetchall()
        out.append(_note_dict(r, acks, now))
    return out


def inbox(session: str, *, include_acked: bool = False, now: float | None = None, db: Path | None = None) -> list[dict]:
    """Notes addressed to this session or to everyone that it has not acknowledged yet."""
    session = _name(session)
    if not session or _absent(db):
        return []
    now = time.time() if now is None else now
    with _tx(db) as conn:
        _drop_expired(conn, now)
        notes = _notes(conn, "(recipient = ? OR recipient = ?) AND sender != ?", [session, EVERYONE, session], now)
    if include_acked:
        return notes
    return [n for n in notes if not any(a["by"] == session for a in n["acks"])]


def sent(session: str, *, now: float | None = None, db: Path | None = None) -> list[dict]:
    """Notes this session left, each with who acknowledged it and when."""
    session = _name(session)
    if not session or _absent(db):
        return []
    now = time.time() if now is None else now
    with _tx(db) as conn:
        _drop_expired(conn, now)
        return _notes(conn, "sender = ?", [session], now)


def ack(session: str, note_id: str, *, now: float | None = None, db: Path | None = None) -> dict:
    """Acknowledge a note: the sender sees who read it and when."""
    session = _name(session)
    note_id = (note_id or "").strip()
    if not session:
        return {"ok": False, "error": "an acknowledgement needs the reader's session name."}
    now = time.time() if now is None else now
    with _tx(db) as conn:
        _drop_expired(conn, now)
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        if row is None:
            return {"ok": False, "error": f"no note {note_id} on the board."}
        if row["recipient"] not in (session, EVERYONE):
            return {"ok": False, "error": f"note {note_id} is addressed to {row['recipient']}, not {session}."}
        conn.execute("INSERT OR IGNORE INTO acks (note_id, session, at) VALUES (?,?,?)", (note_id, session, now))
        acks = conn.execute("SELECT * FROM acks WHERE note_id = ? ORDER BY at ASC", (note_id,)).fetchall()
        return {"ok": True, "note": _note_dict(row, acks, now)}


# ---- the one-call answer --------------------------------------------------------------------------

def open_work(session: str = "", *, now: float | None = None, db: Path | None = None) -> dict:
    """Every live claim, and (for a named session) the notes waiting for it. Never raises: a board
    that cannot be read is reported as an `error` string beside empty lists."""
    try:
        claims = list_claims(now=now, db=db)
        notes = inbox(session, now=now, db=db) if session else []
        return {"claims": claims, "notes_for_you": notes}
    except Exception as e:  # noqa: BLE001 - the clock tool and the hooks call this; it must not fail them
        return {"claims": [], "notes_for_you": [], "error": f"the claims board could not be read: {e}"}
