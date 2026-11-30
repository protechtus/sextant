"""Ask and wait: one call a blocked agent or headless job makes to get an answer from its person.

    from atlas_plus.telegram import ask
    res = ask.ask("Fold the lane now or wait for the suite?", sender="looper-43",
                  choices=["fold now", "wait"], timeout_s=1800)
    if res["answered"]:
        res["answer"]            # the person's words, verbatim

The question goes to the Telegram chat marked as waiting (with one button per choice when choices
are given). The call then blocks until the person replies to that message, taps a button, or the
timeout passes. The bot process must be running: it is what hears the reply and stores the answer.

What comes back, always a dict:

    answered      True or False
    status        answered | no-answer | not-sent
    answer        the text, verbatim ("" when there is none)
    answered_by   who answered (the Telegram user), answered_at (ISO time), via (reply | button | command)
    question_id   the id shown to the person (Q-...), question (what was asked)
    scope         a sentence every caller should take literally: the answer is to this question
                  only. It approves no deploy, release, push, spend or command by itself.

A question that times out is not deleted: it stays in `/waiting` as unanswered, and an answer that
comes later is left for the asker as a note on the claims board.
"""

from __future__ import annotations

import time
from pathlib import Path

from . import outbound, routing

DEFAULT_TIMEOUT_S = 30 * 60
SCOPE = ("This is the answer to the one question above, word for word. It approves nothing else: "
         "no deploy, release, push, spend or command follows from it unless the question asked exactly that "
         "and the gate for that action agrees.")


def _result(q: dict, *, status: str, waited_s: float = 0.0, error: str = "") -> dict:
    answered = status == "answered"
    out = {
        "ok": status != "not-sent", "answered": answered, "status": status,
        "answer": q.get("answer", "") if answered else "",
        "answered_by": q.get("answered_by", "") if answered else "",
        "answered_at": q.get("answered_at", "") if answered else "",
        "via": q.get("via", "") if answered else "",
        "question_id": q.get("id", ""), "question": q.get("question", ""),
        "choices": q.get("choices", []), "asked_at": q.get("created", ""),
        "waited_s": int(waited_s), "scope": SCOPE,
    }
    if error:
        out["error"] = error
    return out


def post(question: str, *, sender: str, choices: list[str] | tuple[str, ...] = (), timeout_s: float = DEFAULT_TIMEOUT_S,
         project: str = "", ref: str = "", host: str | None = None, now: float | None = None,
         db: Path | None = None, **send_kw) -> dict:
    """Send the question and return at once: `{"ok", "question": {...}}` or `{"ok": False, "error"}`.
    `wait_for` then waits on it. `ask` does both."""
    now = time.time() if now is None else now
    try:
        text, _ = routing.redact(routing.clean(question, 1500))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"the question could not be checked for secrets ({exc.__class__.__name__}); nothing was sent."}
    made = routing.create_question(sender, text, choices, timeout_s=timeout_s, host=host, project=project,
                                   ref=ref, now=now, db=db)
    if not made["ok"]:
        return made
    q = made["question"]
    if made.get("existing"):
        return {"ok": True, "question": q, "existing": True}
    until = routing.clock(q["deadline_ts"])
    hint = (f"Reply to this message to answer {q['sender']}"
            + (", or tap a choice" if q["choices"] else "")
            + f". It waits until {until}; after that the question stays in /waiting.")
    sent = outbound.send(text, sender=q["sender"], kind="needs-you", project=project, ref=ref,
                         title=f"Question {q['id']}", choices=q["choices"], question_id=q["id"],
                         hint=hint, host=host, now=now, db=db, **send_kw)
    if not sent["ok"]:
        routing.dismiss_question(q["id"], db=db)   # never list a question the person was not shown
        return {"ok": False, "question": q, "skipped": sent.get("skipped", ""), "error": sent.get("error", "not sent")}
    return {"ok": True, "question": q, "existing": False, "message_id": sent["message_id"]}


def wait_for(question_id: str, *, timeout_s: float | None = None, poll_s: float = 2.0, db: Path | None = None,
             sleep=time.sleep, clock=time.time, give_up: bool = True) -> dict:
    """Block until the question is answered or its time is up. `timeout_s` waits at most that long
    from now (the question's own deadline still ends the wait); with `give_up=False` a wait that
    runs out leaves the question open for a later call (the MCP tool waits in short slices)."""
    start = clock()
    q = routing.get_question(question_id, poll=True, now=start, db=db)
    if q is None:
        return _result({"id": question_id}, status="not-sent", error=f"no question {question_id}.")
    stop = q["deadline_ts"] if timeout_s is None else min(q["deadline_ts"], start + max(0.0, timeout_s))
    while True:
        now = clock()
        q = routing.get_question(question_id, poll=True, now=now, db=db) or q
        if q["status"] == "answered":
            return _result(q, status="answered", waited_s=now - start)
        if q["status"] == "dismissed":
            return _result(q, status="no-answer", waited_s=now - start, error="the question was dismissed.")
        if now >= stop:
            if give_up or now >= q["deadline_ts"]:
                routing.give_up(question_id, db=db)
            return _result(q, status="no-answer", waited_s=now - start)
        sleep(min(poll_s, max(0.05, stop - now)))


def ask(question: str, *, sender: str, choices: list[str] | tuple[str, ...] = (), timeout_s: float = DEFAULT_TIMEOUT_S,
        project: str = "", ref: str = "", poll_s: float = 2.0, host: str | None = None, db: Path | None = None,
        sleep=time.sleep, clock=time.time, **send_kw) -> dict:
    """Ask the person one question and wait for the answer (see the module text for what returns)."""
    posted = post(question, sender=sender, choices=choices, timeout_s=timeout_s, project=project, ref=ref,
                  host=host, now=clock(), db=db, **send_kw)
    if not posted["ok"]:
        return _result(posted.get("question", {}), status="not-sent", error=posted.get("error", "not sent"))
    return wait_for(posted["question"]["id"], poll_s=poll_s, db=db, sleep=sleep, clock=clock)
