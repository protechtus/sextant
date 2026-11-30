"""Two-way Telegram, the bot's side: replies reach the agent that sent the message.

What the person can do from the chat:

* reply to an agent's or job's message: the text goes to that sender's inbox (a note on the claims
  board that carries the original message for context) and one line says where it went and whether
  the sender is still there;
* reply to a question, or tap one of its buttons: the waiting agent gets the answer;
* `/waiting`: every open question, oldest first, each one answerable by reply;
* `/agents`: who is live, what each holds, whether it waits on you;
* `/to <name> <text>`: a note to a named session; `/steward <text>`: a note to the steward session;
* `/answer <id> <text>`, `/dismiss <id>`, `/mute <project> [all]`, `/unmute <project>`, `/quiet <HH:MM-HH:MM|off>`.

What none of this does, by design: nothing here runs a shell command, starts a job, approves a
deploy, a release, a push or a spend. A reply delivers TEXT to an agent. What the agent may do with
it is decided by that agent's own gates, exactly as if the person had typed it in its terminal.

Every handler checks the allowlist itself (as well as the bot's wrapper), every delivery is logged
(`sextant telegram log`), and every line the bot writes back passes the redaction helper.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from pathlib import Path

from . import routing, sessions

log = logging.getLogger("atlas.telegram.two_way")

_BUTTON = re.compile(r"ask:(Q-[0-9a-f]+):(\d+)")
_MAX_LISTED = 10

HELP = (
    "Talking to agents\n"
    "Reply to any message from an agent or job: your text goes to that sender.\n"
    "/waiting -- open questions, oldest first (reply to one to answer it)\n"
    "/agents -- who is live, what each holds, who waits on you\n"
    "/to <name> <text> -- a note to a named session\n"
    "/steward <text> -- a note to the steward session\n"
    "/answer <id> <text> -- answer a question by its id\n"
    "/dismiss <id> -- drop a question from /waiting\n"
    "/mute <project> [all], /unmute <project> -- silence one project's lines\n"
    "/quiet <HH:MM-HH:MM|off> -- quiet hours (off unless set)\n"
    "A reply delivers text. It never runs a command or approves anything by itself."
)


# ---- the parts with no Telegram in them (what the tests drive) ------------------------------------

def _allowed(update) -> bool:
    from . import bot as _bot

    return _bot._is_allowed(update)


def who(update) -> str:
    """The person as the log names them: @username when there is one, else the numeric id."""
    user = getattr(update, "effective_user", None)
    username = getattr(user, "username", None)
    if isinstance(username, str) and username.strip():
        return routing.name("@" + username.strip().lstrip("@"))
    return routing.name(f"user {getattr(user, 'id', '?')}")


def safe(text: str) -> str:
    """A line the bot may write back: redacted and inside Telegram's length limit."""
    try:
        out, _ = routing.redact(text)
    except Exception:  # noqa: BLE001 - a line that cannot be checked is not echoed
        out = "[the reply could not be checked for secrets and was not shown]"
    return out[:4096]


def _state_sentence(sender: str, live: dict) -> str:
    if live["state"] == "alive":
        return f"{sender} is alive ({live['why']}); it reads the note when it next checks its notes."
    if live["state"] == "ended":
        return f"{sender} has ended ({live['why']})."
    return f"{sender} may have ended ({live['why']})."


def _other_doors(*, db: Path | None = None) -> str:
    steward = routing.get_setting("steward", db=db)
    doors = []
    if steward:
        doors.append(f"/steward <text> (the steward session, {steward})")
    doors.append("/claude <text> (a new headless run)")
    doors.append("a plain message (Brain)")
    return "Other doors: " + ", ".join(doors) + "."


def deliver(recipient: str, text: str, *, by: str, how: str, context: str = "", chat_id: object = "",
            now: float | None = None, db: Path | None = None, claims_db: Path | None = None) -> dict:
    """Put the person's text in one session's inbox (a note on the claims board) and log it.
    Returns `{"ok", "note_id", "liveness", "redacted", "recipient"}` or `{"ok": False, "error"}`."""
    from atlas_plus.coord import store as _claims

    now = time.time() if now is None else now
    to = routing.name(recipient)
    try:
        body, masked = routing.redact(routing.clean(text, 1400))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"the text could not be checked for secrets ({exc.__class__.__name__}); nothing was delivered."}
    if not body:
        return {"ok": False, "error": "there is no text to deliver."}
    note = f"[Telegram, {by}, {routing.clock(now)}] {body}"
    if context:
        ctx_text, _ = routing.redact(routing.clean(context, 400))
        note += f" || In reply to: {ctx_text}"
    res = _claims.note(f"telegram:{by}", to, note, now=now, db=claims_db)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error", "the note was not left.")}
    live = routing.liveness(to, now=now, db=db, claims_db=claims_db)
    routing.log_routed(by, to, how, body, note_id=res["note"]["id"], chat_id=chat_id, state=live["state"], now=now, db=db)
    log.info("routed %s from %s to %s (note %s, %s)", how, by, to, res["note"]["id"], live["state"])
    return {"ok": True, "note_id": res["note"]["id"], "liveness": live, "redacted": masked, "recipient": to}


def _masked_note(masked: bool) -> str:
    return " A part that looked like a secret was masked before it was stored." if masked else ""


def route_reply(rec: dict, text: str, *, by: str, chat_id: object = "", now: float | None = None,
                db: Path | None = None, claims_db: Path | None = None) -> str:
    """A reply to a recorded message: deliver it to that message's sender and say where it went."""
    d = deliver(rec["sender"], text, by=by, how="reply", context=rec.get("text", ""), chat_id=chat_id,
                now=now, db=db, claims_db=claims_db)
    if not d["ok"]:
        return f"Not delivered: {d['error']}"
    line = f"Left for {d['recipient']} as note {d['note_id']}. " + _state_sentence(d["recipient"], d["liveness"])
    if d["liveness"]["state"] != "alive":
        line += " The note stays on the board in case it comes back. " + _other_doors(db=db)
    return line + _masked_note(d["redacted"])


def answer(question_id: str, text: str, *, by: str, via: str, chat_id: object = "", now: float | None = None,
           db: Path | None = None, claims_db: Path | None = None) -> str:
    """Record the person's answer to one question and say what happened to it."""
    now = time.time() if now is None else now
    try:
        body, masked = routing.redact(routing.clean(text, 2000))
    except Exception as exc:  # noqa: BLE001
        return f"Not recorded: the text could not be checked for secrets ({exc.__class__.__name__})."
    res = routing.answer_question(question_id, body, by=by, via=via, now=now, db=db)
    if not res.get("ok"):
        return ("Nothing changed: " if res.get("already") else "Not recorded: ") + res.get("error", "unknown question") + "."
    q = res["question"]
    if res["late"]:
        d = deliver(q["sender"], body, by=by, how=f"answer-late-{via}", context=f"your question {q['id']}: {q['question']}",
                    chat_id=chat_id, now=now, db=db, claims_db=claims_db)
        if not d["ok"]:
            return f"Recorded for {q['id']}, but the note to {q['sender']} failed: {d['error']}"
        return (f"Recorded for {q['id']}. {q['sender']} had stopped waiting (its wait ended at {routing.clock(q['deadline_ts'])}), "
                f"so the answer was left for it as note {d['note_id']}. " + _state_sentence(q["sender"], d["liveness"])
                + _masked_note(masked))
    routing.log_routed(by, q["sender"], f"answer-{via}", body, chat_id=chat_id, state="alive", now=now, db=db)
    log.info("answer to %s from %s via %s", q["id"], by, via)
    return f"Answer to {q['id']} passed to {q['sender']}: it is waiting and reads it within seconds." + _masked_note(masked)


def question_text(q: dict, *, now: float | None = None) -> str:
    now = time.time() if now is None else now
    if q["status"] == "open":
        state = f"waiting until {routing.clock(q['deadline_ts'])}"
    else:
        state = f"timed out at {routing.clock(q['deadline_ts'])}, still unanswered"
    lines = [f"Question {q['id']} from {q['sender']} (asked {routing.clock(q['created_ts'])}, {routing.ago(q['age_s'])} ago; {state})",
             q["question"]]
    if q["choices"]:
        lines.append("Choices: " + " | ".join(q["choices"]))
    lines.append("Reply to this message to answer it.")
    return "\n".join(lines)


def check_acks(*, now: float | None = None, db: Path | None = None, claims_db: Path | None = None) -> list[dict]:
    """Notes the person sent that a session has acknowledged since the last look:
    `[{"route_id", "chat_id", "text"}]`. The caller sends each and then calls `routing.mark_ack_told`."""
    from atlas_plus.coord import store as _claims

    out = []
    cache: dict[str, list[dict]] = {}
    for r in routing.unacked_routes(now=now, db=db):
        sender = f"telegram:{r['by']}"
        if sender not in cache:
            try:
                cache[sender] = _claims.sent(sender, now=now, db=claims_db)
            except Exception:  # noqa: BLE001
                cache[sender] = []
        note = next((n for n in cache[sender] if n["id"] == r["note_id"]), None)
        if note is None or not note["acks"]:
            continue
        a = note["acks"][0]
        try:
            from datetime import datetime

            at = routing.clock(datetime.fromisoformat(a["at"]).timestamp())
        except ValueError:
            at = a["at"]
        out.append({"route_id": r["id"], "chat_id": r["chat_id"],
                    "text": f"{a['by']} acknowledged your note {r['note_id']} at {at}."})
    return out


# ---- handlers -------------------------------------------------------------------------------------

def _chat_id(update) -> object:
    msg = getattr(update, "message", None)
    cid = getattr(msg, "chat_id", None)
    if isinstance(cid, (int, str)):
        return cid
    chat = getattr(update, "effective_chat", None)
    return getattr(chat, "id", "")


def _rest(update) -> str:
    """Everything after the command word, spacing and quotes kept."""
    text = getattr(getattr(update, "message", None), "text", "") or ""
    return text.partition(" ")[2].strip() if isinstance(text, str) else ""


async def _say(update, text: str, **kw):
    return await update.message.reply_text(safe(text), **kw)


async def on_text(update, ctx, fallback=None) -> None:
    """A plain message. A reply to a recorded message is routed to its sender; anything else goes
    to `fallback` (the Brain chat), exactly as before this module existed."""
    msg = getattr(update, "message", None)
    if msg is None or not isinstance(getattr(msg, "text", None), str):
        return
    if not _allowed(update):
        await msg.reply_text("Unauthorized.")
        return
    replied = getattr(msg, "reply_to_message", None)
    rec = None
    if replied is not None:
        rec = routing.lookup_sent(_chat_id(update), getattr(replied, "message_id", None))
    if rec is None:
        if fallback is not None:
            await fallback(update, ctx)
        return
    text = msg.text.strip()
    if not text:
        return
    by = who(update)
    if rec["question_id"]:
        line = answer(rec["question_id"], text, by=by, via="reply", chat_id=_chat_id(update))
    else:
        line = route_reply(rec, text, by=by, chat_id=_chat_id(update))
    await _say(update, line)


async def on_button(update, ctx) -> None:
    """A tap on one of a question's buttons: that choice, word for word, is the answer."""
    query = getattr(update, "callback_query", None)
    if query is None:
        return
    if not _allowed(update):
        await query.answer("Unauthorized.", show_alert=True)
        return
    m = _BUTTON.fullmatch(str(getattr(query, "data", "") or ""))
    q = routing.get_question(m.group(1)) if m else None
    if q is None or int(m.group(2)) >= len(q["choices"]):
        await query.answer("That question is not on record any more.")
        return
    choice = q["choices"][int(m.group(2))]
    message = getattr(query, "message", None)
    line = answer(q["id"], choice, by=who(update), via="button", chat_id=getattr(message, "chat_id", ""))
    await query.answer("Recorded" if line.startswith(("Answer", "Recorded")) else "Nothing changed")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001 - the buttons staying is cosmetic
        pass
    if message is not None:
        await message.reply_text(safe(f"You chose: {choice}\n{line}"))


async def cmd_waiting(update, ctx) -> None:
    """/waiting -- every open question, oldest first, each as its own message so a reply answers it."""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    qs = routing.waiting()
    if not qs:
        await _say(update, "No open questions. Nobody is waiting on you through this channel.")
        return
    shown = qs[:_MAX_LISTED]
    live_n = sum(1 for q in qs if q["status"] == "open")
    await _say(update, f"{len(qs)} open question(s), oldest first; {live_n} with an agent waiting right now."
               + (f" Showing the first {len(shown)}." if len(qs) > len(shown) else ""))
    for q in shown:
        kw = {}
        if q["choices"]:
            try:
                from telegram import InlineKeyboardButton, InlineKeyboardMarkup

                kw["reply_markup"] = InlineKeyboardMarkup(
                    [[InlineKeyboardButton(c[:60], callback_data=f"ask:{q['id']}:{i}")] for i, c in enumerate(q["choices"])])
            except ImportError:
                pass
        sent = await _say(update, question_text(q), **kw)
        mid = getattr(sent, "message_id", None)
        if isinstance(mid, int):
            routing.record_sent(_chat_id(update), mid, q["sender"], kind="needs-you", project=q["project"],
                                ref=q["ref"], host=q["host"], text=q["question"], question_id=q["id"], touch=False)


async def cmd_answer(update, ctx) -> None:
    """/answer <id> <text> -- answer a question by its id (the same as replying to it)."""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    qid, _, text = _rest(update).partition(" ")
    if not qid or not text.strip():
        await _say(update, "Usage: /answer <question id> <your answer>   (ids are in /waiting)")
        return
    await _say(update, answer(qid.strip(), text.strip(), by=who(update), via="command", chat_id=_chat_id(update)))


async def cmd_dismiss(update, ctx) -> None:
    """/dismiss <id> -- take a question off the list without answering it."""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    qid = _rest(update).split(" ")[0]
    if not qid:
        await _say(update, "Usage: /dismiss <question id>")
        return
    done = routing.dismiss_question(qid)
    if done:
        routing.log_routed(who(update), qid, "dismiss", "dismissed", chat_id=_chat_id(update))
    await _say(update, f"{qid} dismissed: its asker is told there is no answer." if done
               else f"No open question {qid}.")


async def cmd_sessions(update, ctx, brain_agents=None) -> None:
    """/agents -- who is live: one line per session, what it holds, whether it waits on you."""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    entries = sessions.who_is_live()
    if entries:
        waiting_n = sum(1 for e in entries if e["waits"])
        body = "\n".join(sessions.lines(entries))
        text = f"Sessions ({len(entries)}; {waiting_n} waiting on you)\n{body}\n\nWrite to one with /to <name> <text>."
        for start in range(0, len(text), 3900):
            await _say(update, text[start:start + 3900])
    else:
        await _say(update, "No live sessions on record: no live claim, no recent sender"
                   + ("" if sessions.board_path() else ", and no board file is set") + ".")
    if brain_agents is not None:
        await brain_agents(update, ctx)


async def _note_to(update, recipient: str, text: str, how: str) -> None:
    d = deliver(recipient, text, by=who(update), how=how, chat_id=_chat_id(update))
    if not d["ok"]:
        await _say(update, f"Not delivered: {d['error']}")
        return
    await _say(update, f"Delivered to the board as note {d['note_id']} for {d['recipient']}; not acknowledged yet. "
               + _state_sentence(d["recipient"], d["liveness"])
               + " I will say so here when it acknowledges the note." + _masked_note(d["redacted"]))


async def cmd_to(update, ctx) -> None:
    """/to <name> <text> -- a note to a named session."""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    names = sessions.known_names()
    name, text, hits = sessions.resolve(_rest(update), names)
    if not name:
        if len(hits) > 1:
            await _say(update, "More than one session matches: " + "; ".join(hits) + ". Use more of the name, or quote it.")
        else:
            await _say(update, "Usage: /to <name> <text>. "
                       + ("Known sessions: " + "; ".join(names) + "." if names else "No session is on record yet (see /agents)."))
        return
    if not text:
        await _say(update, f"What should {name} be told? Usage: /to <name> <text>")
        return
    await _note_to(update, name, text, "to")


async def cmd_steward(update, ctx) -> None:
    """/steward <text> -- a note to the session registered as the steward."""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    steward = routing.get_setting("steward")
    if not steward:
        await _say(update, "No steward session is registered. On the machine: sextant telegram set steward <session name>")
        return
    text = _rest(update)
    if not text:
        await _say(update, f"The steward is {steward}. Usage: /steward <text>")
        return
    await _note_to(update, steward, text, "steward")


async def cmd_mute(update, ctx) -> None:
    """/mute <project> [all] -- hold one project's info lines (with `all`: everything it sends)."""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    parts = _rest(update).split()
    if not parts:
        current = routing.mutes()
        await _say(update, "Usage: /mute <project> [all]. "
                   + ("Muted now: " + ", ".join(f"{k} ({v})" for k, v in current.items()) if current else "Nothing is muted."))
        return
    level = "all" if len(parts) > 1 and parts[-1].casefold() == "all" else "info"
    project = " ".join(parts[:-1] if level == "all" else parts)
    routing.mute(project, level)
    await _say(update, f"{project} muted ({'everything' if level == 'all' else 'info lines; questions and alerts still come'}). /unmute {project} lifts it.")


async def cmd_unmute(update, ctx) -> None:
    """/unmute <project>"""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    project = _rest(update)
    if not project:
        await _say(update, "Usage: /unmute <project>")
        return
    routing.mute(project, "off")
    await _say(update, f"{project} is no longer muted.")


async def cmd_quiet(update, ctx) -> None:
    """/quiet <HH:MM-HH:MM|off> -- quiet hours: info lines are not sent, a question arrives silently, an alert rings."""
    if not _allowed(update):
        await update.message.reply_text("Unauthorized.")
        return
    spec = _rest(update)
    if not spec:
        cur = routing.get_setting("quiet_hours")
        await _say(update, f"Quiet hours: {cur or 'off'}. Usage: /quiet 22:00-07:00, or /quiet off")
        return
    if spec.casefold() == "off":
        routing.set_setting("quiet_hours", "")
        await _say(update, "Quiet hours are off.")
        return
    m = re.fullmatch(r"(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})", spec)
    if not m or int(m.group(1)) > 23 or int(m.group(3)) > 23 or int(m.group(2)) > 59 or int(m.group(4)) > 59:
        await _say(update, "Usage: /quiet 22:00-07:00, or /quiet off")
        return
    routing.set_setting("quiet_hours", spec)
    await _say(update, f"Quiet hours set to {spec} (local time): info lines are held, a question arrives silently, an alert still rings.")


# ---- wiring ---------------------------------------------------------------------------------------

def extend_commands(commands: list) -> list:
    """The bot's command list with the two-way commands added. `/agents` now leads with the live
    sessions and keeps the Brain's agent list under it; `/help` gains the section above."""
    old = dict(commands)
    brain_agents = old.get("agents")

    async def _agents(update, ctx):
        from . import commands as _cmds

        await cmd_sessions(update, ctx, brain_agents if getattr(_cmds, "BRAIN_URL", "") else None)

    def _with_help(handler):
        async def _help(update, ctx):
            await handler(update, ctx)
            await update.message.reply_text(HELP)
        return _help

    out = []
    for name, handler in commands:
        if name == "agents":
            out.append((name, _agents))
        elif name in ("help", "start"):
            out.append((name, _with_help(handler)))
        else:
            out.append((name, handler))
    if brain_agents is None:
        out.append(("agents", _agents))
    out += [("waiting", cmd_waiting), ("answer", cmd_answer), ("dismiss", cmd_dismiss), ("to", cmd_to),
            ("steward", cmd_steward), ("mute", cmd_mute), ("unmute", cmd_unmute), ("quiet", cmd_quiet)]
    return out


async def ack_watch(bot, *, interval: float = 20.0) -> None:
    """Tell the person when a session acknowledges a note they sent. Runs for the bot's lifetime."""
    while True:
        try:
            for item in check_acks():
                if item["chat_id"]:
                    await bot.send_message(chat_id=item["chat_id"], text=safe(item["text"]))
                routing.mark_ack_told(item["route_id"])
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the watcher must outlive one bad pass
            log.warning("ack watch pass failed: %s", exc.__class__.__name__)
        await asyncio.sleep(interval)


def install(app, guarded, fallback=None) -> None:
    """Register the text handler (replies first, then `fallback`), the button handler and the
    acknowledgement watcher on a python-telegram-bot Application."""
    from telegram.ext import CallbackQueryHandler, MessageHandler, filters

    async def _text(update, ctx):
        await on_text(update, ctx, fallback)

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, guarded(_text)))
    app.add_handler(CallbackQueryHandler(guarded(on_button), pattern=r"^ask:"))
    earlier = getattr(app, "post_init", None)

    async def _post_init(application):
        if earlier is not None:
            await earlier(application)
        application.create_task(ack_watch(application.bot))

    app.post_init = _post_init
    log.info("two-way routing on: replies to recorded messages reach their sender")
