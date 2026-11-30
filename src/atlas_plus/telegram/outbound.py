"""One call for everything that sends to the Telegram chat: `outbound.send(text, sender=...)`.

Every sender (an agent, a headless job, a guard, a loop) goes through here, so one place enforces:

* a required sender name, recorded with the message id so a reply can be routed back (`routing.py`);
* a kind: `info`, `needs-you`, `alert` or `test`, and a project tag;
* a redaction pass on the text (the product's `redaction.redact`): a secret never goes into a message;
* a flood limit and a duplicate check per sender, so a loop cannot fill the chat;
* a per-project mute and quiet hours (quiet hours are OFF unless somebody sets them).

It speaks the Bot API over HTTPS with the standard library, so a job can send without the bot
process and without any extra package. Settings, all read at call time:

    ATLAS_TELEGRAM_BOT_TOKEN   the bot's token (from @BotFather)
    ATLAS_TELEGRAM_CHAT_ID     the chat to send to. Deliberately no fallback to the allowlist:
                               guessing the destination of an operations message is worse than
                               not sending it.
    ATLAS_TELEGRAM_API_BASE    another Bot API server (a local one, or a test double)
    ATLAS_TELEGRAM_RATE_MAX / ATLAS_TELEGRAM_RATE_WINDOW_S   the flood limit (20 per 600 s)
    ATLAS_TELEGRAM_DEDUPE_S    the same text from the same sender within this many seconds is one message (300)

Telegram bot chats pass through Telegram's servers and are not end to end encrypted: write
messages on that assumption.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from . import routing

KINDS = ("info", "needs-you", "alert", "test")
URGENT = ("needs-you", "alert")
_TAG = {"needs-you": "[needs you]", "alert": "[alert]", "test": "[test]"}
_LIMIT = 4000


class SendError(Exception):
    """Telegram refused the message or could not be reached. The text never carries the token."""


def _int_env(var: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(var, "").strip() or default))
    except ValueError:
        return default


def api_base() -> str:
    return (os.environ.get("ATLAS_TELEGRAM_API_BASE", "").strip() or "https://api.telegram.org").rstrip("/")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None  # a 3xx surfaces as an error; the URL holds the token and is never sent anywhere else


_OPENER = urllib.request.build_opener(_NoRedirect())


def call_api(method: str, payload: dict, *, token: str, timeout: float = 15.0) -> dict:
    """POST one Bot API method and return its `result`. Raises SendError with a message that is
    safe to print (the URL holds the token, so it is never part of an error)."""
    req = urllib.request.Request(
        f"{api_base()}/bot{token}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("description", "")
        except Exception:  # noqa: BLE001
            detail = ""
        raise SendError(f"Telegram answered {exc.code} to {method}" + (f": {detail}" if detail else "")) from None
    except Exception as exc:  # noqa: BLE001 - URLError, timeouts, a closed socket
        raise SendError(f"could not reach Telegram for {method} ({exc.__class__.__name__})") from None
    if not body.get("ok"):
        raise SendError(f"Telegram refused {method}: {body.get('description', 'no reason given')}")
    result = body.get("result")
    return result if isinstance(result, dict) else {"result": result}


def in_quiet_hours(spec: str, now: float) -> bool:
    """`22:00-07:00` style window in local time; an empty or unreadable value means no quiet hours."""
    try:
        start_s, end_s = [p.strip() for p in spec.split("-", 1)]
        sh, sm = [int(x) for x in start_s.split(":")]
        eh, em = [int(x) for x in end_s.split(":")]
    except (ValueError, AttributeError):
        return False
    t = datetime.fromtimestamp(now)
    cur, start, end = t.hour * 60 + t.minute, sh * 60 + sm, eh * 60 + em
    if start == end:
        return False
    return start <= cur < end if start < end else (cur >= start or cur < end)


def compose(text: str, *, sender: str, kind: str, project: str = "", ref: str = "", title: str = "",
            host: str = "", hint: str = "") -> str:
    """The message as the person reads it: an optional title line, the text, then who sent it and
    that a reply reaches the sender."""
    head = " ".join(p for p in (title.strip(), _TAG.get(kind, "")) if p)
    origin = f"from {sender}" + (f" on {host}" if host else "")
    for extra in (project, ref):
        if extra:
            origin += f" | {extra}"
    foot = origin + "\n" + (hint or f"Reply to this message to answer {sender}.")
    room = _LIMIT - len(head) - len(foot) - 4
    body = text if len(text) <= room else text[: max(0, room - 20)].rstrip() + " [cut: too long]"
    return "\n".join(p for p in (head, body, "", foot) if p or p == "").strip()


def _forget(sender: str, digest: str, now: float, db: Path | None) -> None:
    """A send that failed at Telegram was not a message: take it out of the duplicate check and the
    flood count, so the sender's retry goes out."""
    with routing._tx(db) as conn:
        conn.execute("DELETE FROM outlog WHERE sender = ? AND digest = ? AND at = ?", (sender, digest, now))


def _gate(conn, sender: str, kind: str, digest: str, now: float) -> str:
    """'' when the message may go, else why not: `duplicate` or `rate-limit`."""
    conn.execute("DELETE FROM outlog WHERE at <= ?", (now - routing.KEEP_OUTLOG_S,))
    dedupe_s = _int_env("ATLAS_TELEGRAM_DEDUPE_S", 300)
    if dedupe_s and conn.execute("SELECT 1 FROM outlog WHERE sender = ? AND digest = ? AND at > ? LIMIT 1",
                                 (sender, digest, now - dedupe_s)).fetchone():
        return "duplicate"
    bucket = "urgent" if kind in URGENT else "normal"
    rate_max, window = _int_env("ATLAS_TELEGRAM_RATE_MAX", 20), _int_env("ATLAS_TELEGRAM_RATE_WINDOW_S", 600)
    if rate_max and window:
        n = conn.execute("SELECT COUNT(*) FROM outlog WHERE sender = ? AND bucket = ? AND at > ?",
                         (sender, bucket, now - window)).fetchone()[0]
        if n >= rate_max:
            return "rate-limit"
    conn.execute("INSERT INTO outlog (sender, bucket, digest, at) VALUES (?,?,?,?)", (sender, bucket, digest, now))
    return ""


def check(text: str, *, sender: str, kind: str = "info", project: str = "", title: str = "",
          now: float | None = None, db: Path | None = None) -> dict:
    """Everything `send` decides before it talks to Telegram: the sender is named, the kind is known,
    the text is redacted, and the mute, quiet hours, duplicate and flood rules are applied.

    `{"ok": True, "text": <redacted>, "redacted": bool, "silent": bool}` or
    `{"ok": False, "skipped": <why>, "error": <a sentence>}`. A sibling channel (the ntfy push in
    `notify.py`) calls this too, so every channel keeps the same rules.
    """
    who = routing.name(sender)
    if not who:
        return {"ok": False, "skipped": "no-sender", "error": "a message needs a sender name (the session or job that sends it)."}
    if kind not in KINDS:
        return {"ok": False, "skipped": "bad-kind", "error": f"kind must be one of {', '.join(KINDS)}; got {kind!r}."}
    body = routing.clean(text)
    if not body:
        return {"ok": False, "skipped": "empty", "error": "a message needs text."}
    try:
        body, masked = routing.redact(body)
        title, masked_title = routing.redact(routing.clean(title, 200)) if title else ("", False)
    except Exception as exc:  # noqa: BLE001 - never send text that could not be checked
        return {"ok": False, "skipped": "redaction-failed", "error": f"the text could not be checked for secrets ({exc.__class__.__name__}); nothing was sent."}
    now = time.time() if now is None else now
    proj = routing.name(project)
    level = routing.mutes(db=db).get(proj.casefold(), "") if proj else ""
    if level == "all" or (level == "info" and kind not in URGENT):
        return {"ok": False, "skipped": "muted", "error": f"project {proj} is muted ({level}); nothing was sent."}
    quiet = in_quiet_hours(routing.get_setting("quiet_hours", db=db), now)
    if quiet and kind not in URGENT:
        return {"ok": False, "skipped": "quiet-hours", "error": "quiet hours are on; an info line is not sent during them."}
    digest = hashlib.sha256(f"{kind}\n{title}\n{body}".encode("utf-8")).hexdigest()[:32]
    with routing._tx(db) as conn:
        why = _gate(conn, who, kind, digest, now)
    if why == "duplicate":
        return {"ok": False, "skipped": why, "error": f"{who} sent the same text a moment ago; it was not sent twice."}
    if why == "rate-limit":
        return {"ok": False, "skipped": why,
                "error": f"{who} reached the flood limit ({_int_env('ATLAS_TELEGRAM_RATE_MAX', 20)} messages in "
                         f"{_int_env('ATLAS_TELEGRAM_RATE_WINDOW_S', 600)} s); this one was not sent."}
    return {"ok": True, "sender": who, "text": body, "title": title, "project": proj, "digest": digest,
            "redacted": bool(masked or masked_title), "silent": bool(quiet and kind == "needs-you")}


def send(text: str, *, sender: str, kind: str = "info", project: str = "", ref: str = "", title: str = "",
         choices: list[str] | tuple[str, ...] = (), question_id: str = "", hint: str = "", final: bool = False,
         host: str | None = None, token: str | None = None, chat_id: str | None = None,
         now: float | None = None, db: Path | None = None, api=None) -> dict:
    """Send one message to the chat and remember who sent it.

    Returns `{"ok": True, "sent": True, "message_id", "chat_id", "redacted"}`, or
    `{"ok": False, "sent": False, "skipped": <why>, "error": <a sentence>}` where `skipped` is one of
    `not-configured`, `muted`, `quiet-hours`, `duplicate`, `rate-limit`, `no-sender`, `bad-kind`,
    `empty`, `redaction-failed`, `send-failed`. It never raises for an ordinary "no".

    `final=True` marks the sender as done: a later reply to any of its messages is told so.
    `choices` adds one button per choice (used by `ask`); `api` replaces the HTTP call in tests.
    """
    now = time.time() if now is None else now
    gate = check(text, sender=sender, kind=kind, project=project, title=title, now=now, db=db)
    if not gate["ok"]:
        return {"ok": False, "sent": False, **{k: gate[k] for k in ("skipped", "error")}}
    token = token if token is not None else os.environ.get("ATLAS_TELEGRAM_BOT_TOKEN", "").strip()
    chat = chat_id if chat_id is not None else os.environ.get("ATLAS_TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        _forget(gate["sender"], gate["digest"], now, db)
        return {"ok": False, "sent": False, "skipped": "not-configured",
                "error": "Telegram is not configured: set ATLAS_TELEGRAM_BOT_TOKEN and ATLAS_TELEGRAM_CHAT_ID."}
    who, where = gate["sender"], routing.name(host) or routing.host_name()
    payload: dict = {
        "chat_id": chat,
        "text": compose(gate["text"], sender=who, kind=kind, project=gate["project"], ref=routing.name(ref),
                        title=gate["title"], host=where, hint=hint),
        "disable_web_page_preview": True,
    }
    if gate["silent"]:
        payload["disable_notification"] = True
    if choices and question_id:
        payload["reply_markup"] = {"inline_keyboard": [
            [{"text": str(c)[:60], "callback_data": f"ask:{question_id}:{i}"}] for i, c in enumerate(choices)]}
    try:
        result = (api or call_api)("sendMessage", payload, token=token)
    except SendError as exc:
        _forget(who, gate["digest"], now, db)
        return {"ok": False, "sent": False, "skipped": "send-failed", "error": str(exc)}
    message_id = int(result.get("message_id", 0) or 0)
    if message_id:
        routing.record_sent(chat, message_id, who, kind=kind, project=gate["project"], ref=ref, host=where,
                            text=gate["text"], question_id=question_id, now=now, db=db)
    if final:
        routing.touch_sender(who, host=where, ended=True, now=now, db=db)
    return {"ok": True, "sent": True, "message_id": message_id, "chat_id": str(chat), "redacted": gate["redacted"]}
