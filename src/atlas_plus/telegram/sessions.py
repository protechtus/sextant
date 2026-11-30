"""Who is live, and how a name typed on a phone finds its session.

Three sources, merged by name:

* the claims board (`sextant claims`): every session that holds a live claim;
* this channel's own record: every sender that sent a message, and whether it waits on a question;
* an optional board file: a Markdown file with one `## <session name>` block per session and
  `key: value` lines under it (`updated:`, `intent:`, `holds:`, `waiting-on-<someone>:`,
  `status: closed`). Point at one with `sextant telegram set board <path>` or ATLAS_SESSION_BOARD.
  Teams that keep such a file by hand get it in `/agents`; nobody needs one.

A note to a session is a note on the claims board: the session reads it when it next looks (its
session-start hook, the claims tools, or its loop tick). Nothing here can interrupt a session that
is in the middle of a turn, and nothing pretends to.
"""

from __future__ import annotations

import os
import re
import time
from datetime import datetime
from pathlib import Path

from . import routing

STALE_S = 6 * 3600
_PAREN = re.compile(r"\s*\([^)]*\)\s*$")


def board_path(*, db: Path | None = None) -> Path | None:
    raw = os.environ.get("ATLAS_SESSION_BOARD", "").strip() or routing.get_setting("board", db=db)
    return Path(raw) if raw else None


def read_board(path: Path | None, *, now: float | None = None) -> list[dict]:
    """The board file's blocks: `{"name", "fields": {...}, "closed", "stale", "updated_ts"}`.
    A missing or unreadable file is an empty board, never an error."""
    if path is None:
        return []
    try:
        from atlas_plus._readahead import read_note_text

        text = read_note_text(Path(path))      # a board saved by Notepad as UTF-16 still reads
    except OSError:
        return []
    now = time.time() if now is None else now
    blocks: list[dict] = []
    cur: dict | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = {"name": routing.name(line[3:]), "fields": {}}
            blocks.append(cur)
            continue
        if cur is None or ":" not in line or line.startswith((" ", "\t", "#", "<")):
            continue
        key, _, value = line.partition(":")
        key = key.strip().casefold()
        if key and " " not in key and key not in cur["fields"]:
            cur["fields"][key] = value.strip()
    for b in blocks:
        f = b["fields"]
        intent = f.get("intent", "")
        b["closed"] = f.get("status", "").casefold() in ("closed", "done") or bool(re.search(r"\b(CLOSED|DONE)\b", intent))
        ts = 0.0
        try:
            ts = datetime.fromisoformat(f.get("updated", "")).timestamp()
        except ValueError:
            pass
        b["updated_ts"] = ts
        b["stale"] = bool(ts) and now - ts > STALE_S
    return [b for b in blocks if b["name"]]


def _waits_on_person(fields: dict) -> str:
    for key, value in fields.items():
        if key.startswith("waiting-on") and value and value.casefold() not in ("nothing", "none", "-"):
            return value
    return ""


def _short(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def who_is_live(*, now: float | None = None, db: Path | None = None, claims_db: Path | None = None,
                board: Path | None = None) -> list[dict]:
    """One entry per session that is live or was recently: name, what it holds, whether it waits on
    the person, and where that is known from."""
    now = time.time() if now is None else now
    out: dict[str, dict] = {}

    def entry(name: str) -> dict:
        key = name.casefold()
        if key not in out:
            out[key] = {"name": name, "holds": "", "waits": "", "sources": [], "state": "", "question": ""}
        return out[key]

    try:
        from atlas_plus.coord import store as _claims

        for c in _claims.list_claims(now=now, db=claims_db):
            e = entry(c["session"])
            what = ", ".join(c["globs"]) or (f"lane {c['lane']}" if c["lane"] else "")
            e["holds"] = "; ".join(p for p in (e["holds"], f"{what}: {c['intent']}" if c["intent"] else what) if p)
            if "claims" not in e["sources"]:
                e["sources"].append("claims")
            e["state"] = "alive"
    except Exception:  # noqa: BLE001 - the board file and this channel still answer
        pass
    for b in read_board(board if board is not None else board_path(db=db), now=now):
        if b["closed"]:
            continue
        e = entry(b["name"])
        f = b["fields"]
        if not e["holds"]:
            e["holds"] = f.get("holds", "") or f.get("intent", "")
        e["waits"] = _waits_on_person(f)
        e["sources"].append("board")
        if not e["state"]:
            e["state"] = "stale" if b["stale"] else "on the board"
    open_q = {}
    for q in routing.waiting(now=now, db=db):
        open_q.setdefault(q["sender"].casefold(), q)
    for s in routing.senders(db=db):
        key = s["name"].casefold()
        recent = now - s["last_seen"] <= routing.ALIVE_S and not s["ended"]
        if key not in out and not recent and key not in open_q:
            continue
        e = entry(s["name"])
        e["sources"].append("telegram")
        if not e["state"]:
            e["state"] = routing.liveness(s["name"], now=now, db=db, claims_db=claims_db)["state"]
    for key, q in open_q.items():
        e = entry(q["sender"])
        e["question"] = q["id"]
        e["waits"] = f"{q['id']} ({'waiting now' if q['status'] == 'open' else 'timed out, unanswered'}): {q['question']}"
    return sorted(out.values(), key=lambda e: (not e["waits"], e["name"].casefold()))


def lines(entries: list[dict], *, limit: int = 110) -> list[str]:
    """One line per session for a phone screen."""
    out = []
    for e in entries:
        line = f"{e['name']} [{e['state'] or 'unknown'}]: {_short(e['holds'], limit) or 'holds nothing recorded'}"
        if e["waits"]:
            line += f"\n   waits on you: {_short(e['waits'], limit)}"
        out.append(line)
    return out


def known_names(*, now: float | None = None, db: Path | None = None, claims_db: Path | None = None,
                board: Path | None = None) -> list[str]:
    """Every name a note could go to: live sessions, plus anyone who has used the claims board's
    notes, plus the registered steward."""
    names = {e["name"].casefold(): e["name"] for e in who_is_live(now=now, db=db, claims_db=claims_db, board=board)}
    for s in routing.senders(db=db):
        names.setdefault(s["name"].casefold(), s["name"])
    try:
        from atlas_plus.coord import store as _claims

        # read-only look at who has ever written or been written to; the claims store has no call
        # for it and this lane leaves that module alone
        if not _claims._absent(claims_db):
            with _claims._tx(claims_db) as conn:
                for row in conn.execute("SELECT sender AS n FROM notes UNION SELECT recipient FROM notes "
                                        "UNION SELECT session FROM acks"):
                    n = row["n"]
                    if n and n != _claims.EVERYONE and not n.startswith("telegram:"):
                        names.setdefault(n.casefold(), n)
    except Exception:  # noqa: BLE001
        pass
    steward = routing.get_setting("steward", db=db)
    if steward:
        names.setdefault(steward.casefold(), steward)
    return sorted(names.values(), key=str.casefold)


def resolve(text: str, names: list[str]) -> tuple[str, str, list[str]]:
    """Split `<name> <message>` where the name may hold spaces. Returns (name, message, candidates):
    name is '' when nothing or more than one thing matched, and candidates says which."""
    text = text.strip()
    if not text:
        return "", "", []
    if text[0] in "\"'":
        end = text.find(text[0], 1)
        if end > 1:
            quoted, rest = text[1:end].strip(), text[end + 1:].strip()
            for n in names:
                if n.casefold() == quoted.casefold():
                    return n, rest, [n]
            return "", rest, []
    low = text.casefold()
    for n in sorted(names, key=len, reverse=True):          # the longest full name wins
        k = n.casefold()
        if low == k or low.startswith(k + " "):
            return n, text[len(n):].strip(), [n]
    for n in sorted(names, key=len, reverse=True):          # a board name without its "(role)" tail
        k = _PAREN.sub("", n).casefold()
        if k and k != n.casefold() and (low == k or low.startswith(k + " ")):
            return n, text[len(k):].strip(), [n]
    token, _, rest = text.partition(" ")
    t = token.casefold()
    hits = [n for n in names if n.casefold().startswith(t)] or [n for n in names if t in n.casefold().split()] \
        or [n for n in names if t in n.casefold()]
    if len(hits) == 1:
        return hits[0], rest.strip(), hits
    return "", rest.strip(), hits
