"""Ask the person a question over Telegram, from an MCP client.

An MCP call cannot sit for half an hour (clients give up on a tool call long before that), so the
tool waits in slices: it sends the question, waits up to `wait_seconds`, and when no answer has come
yet it returns `status: "waiting"` with the question id. Calling it again with that id keeps
waiting on the same question; nothing is sent twice.
"""

from __future__ import annotations

import asyncio
import time

from atlas_plus.telegram import ask as _ask
from atlas_plus.telegram import routing as _routing

_NEED_SESSION = ("give session=<your session's name>: the person sees it beside the question, and a "
                 "late answer is left as a note for that name.")
MAX_WAIT_S = 50


async def telegram_ask(session: str, question: str = "", choices: list[str] | None = None,
                       timeout_minutes: float = 30, wait_seconds: float = 45, question_id: str = "",
                       project: str = "", ref: str = "") -> dict:
    if not (session or "").strip():
        return {"ok": False, "error": _NEED_SESSION}
    qid = (question_id or "").strip()
    if not qid:
        if not (question or "").strip():
            return {"ok": False, "error": "give a question to ask, or question_id to keep waiting on one already asked."}
        if timeout_minutes is None or timeout_minutes <= 0:
            return {"ok": False, "error": "timeout_minutes has to be more than zero."}
        posted = _ask.post(question, sender=session, choices=[c for c in (choices or []) if isinstance(c, str)],
                           timeout_s=float(timeout_minutes) * 60, project=project, ref=ref)
        if not posted.get("ok"):
            return {"ok": False, "status": "not-sent", "error": posted.get("error", "the question was not sent.")}
        qid = posted["question"]["id"]
    else:
        q = _routing.get_question(qid)
        if q is None:
            return {"ok": False, "error": f"no question {qid}."}
        if q["sender"].casefold() != _routing.name(session).casefold():
            return {"ok": False, "error": f"question {qid} was asked by {q['sender']}, not {session}: only its asker reads the answer."}
    stop = time.time() + max(0.0, min(float(wait_seconds or 0), MAX_WAIT_S))
    while True:
        res = _ask.wait_for(qid, timeout_s=0, give_up=False)
        if res["status"] == "answered" or time.time() >= stop:
            break
        q = _routing.get_question(qid)
        if q is None or q["status"] != "open":
            break
        await asyncio.sleep(1.0)
    if res["status"] == "no-answer":
        q = _routing.get_question(qid) or {}
        if q.get("status") == "open":
            res["status"] = "waiting"
            res["next"] = (f"No answer yet. Call telegram_ask_tool again with session and question_id={qid} to keep "
                           f"waiting (until {q.get('deadline', '')}), or go on with work that does not need the answer.")
        else:
            res["next"] = "No answer came in time. The question stays listed for the person; a late answer is left as a note for you (claims_who_tool shows it)."
    return res
