"""Telegram both ways, tested on outcomes against a stand-in Telegram (tests/tg_fake.py).

What a person and an agent are told: a reply to an agent's message lands in that agent's inbox, a
question blocks its asker until the answer comes back word for word, a question nobody answered
stays listed, and nobody outside the allowlist can use any of it.
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest

from atlas_plus.coord import store as claims
from atlas_plus.telegram import ask, outbound, routing, sessions, two_way
from tests.tg_fake import CHAT, OWNER, TOKEN, FakeTelegram, Phone


@pytest.fixture()
def tg(monkeypatch, tmp_path):
    fake = FakeTelegram()
    monkeypatch.setenv("ATLAS_TELEGRAM_API_BASE", fake.base)
    monkeypatch.setenv("ATLAS_TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("ATLAS_TELEGRAM_CHAT_ID", CHAT)
    monkeypatch.setenv("ATLAS_TELEGRAM_ROUTING_DB", str(tmp_path / "tg" / "routing.sqlite"))
    monkeypatch.setenv("ATLAS_CLAIMS_DB", str(tmp_path / "tg" / "claims.sqlite"))
    monkeypatch.delenv("ATLAS_SESSION_BOARD", raising=False)
    from atlas_plus.telegram import bot

    monkeypatch.setattr(bot, "ALLOWED_USERS", {OWNER})
    yield fake
    fake.close()


def run(coro):
    return asyncio.run(coro)


class Fallback:
    """Stands where the Brain chat handler stands: records what reached it."""

    def __init__(self):
        self.seen: list[str] = []

    async def __call__(self, update, ctx):
        self.seen.append(update.message.text)


# ---- reply routing --------------------------------------------------------------------------------

def test_a_reply_to_a_live_senders_message_lands_in_its_inbox_with_the_original_for_context(tg):
    claims.claim("looper-43", "folding lane AG149", ["src/x.py"], cwd="C:/repo")
    sent = outbound.send("Suite is green, 412 passed. Fold now?", sender="looper-43", project="sextant")
    assert sent["ok"] and "from looper-43" in tg.last["text"]
    phone, brain = Phone(), Fallback()

    run(two_way.on_text(phone.message("yes, fold it", reply_to=sent["message_id"]), None, brain))

    inbox = claims.inbox("looper-43")
    assert len(inbox) == 1
    assert "yes, fold it" in inbox[0]["text"]
    assert "Suite is green, 412 passed" in inbox[0]["text"]          # the original, for context
    assert inbox[0]["from"] == "telegram:@owner"
    assert brain.seen == []                                           # it did not go to the chat model
    assert "looper-43" in phone.last and inbox[0]["id"] in phone.last
    assert "is alive" in phone.last and "holds a live claim" in phone.last
    log = routing.routed_log()
    assert log[0]["by"] == "@owner" and log[0]["to"] == "looper-43" and log[0]["how"] == "reply"


def test_a_reply_to_a_sender_that_has_ended_says_so_and_offers_the_other_doors(tg):
    routing.set_setting("steward", "steward-1")
    sent = outbound.send("Done. Report is in reports/x.md", sender="nightly-job", final=True)
    phone = Phone()

    run(two_way.on_text(phone.message("where is the diff?", reply_to=sent["message_id"]), None, Fallback()))

    assert "has ended" in phone.last
    assert "/steward" in phone.last and "steward-1" in phone.last
    assert "/claude" in phone.last and "Brain" in phone.last
    assert claims.inbox("nightly-job")[0]["text"].count("where is the diff?") == 1   # kept in case it returns


def test_a_sender_silent_for_a_long_time_is_reported_as_possibly_ended(tg):
    then = time.time() - 3 * 3600
    sent = outbound.send("starting", sender="old-job", now=then)
    phone = Phone()
    run(two_way.on_text(phone.message("still there?", reply_to=sent["message_id"]), None, None))
    assert "may have ended" in phone.last and "3 hours" in phone.last


def test_a_reply_to_a_message_nobody_recorded_and_a_plain_message_behave_as_before(tg):
    phone, brain = Phone(), Fallback()
    run(two_way.on_text(phone.message("what about this one", reply_to=999999), None, brain))
    run(two_way.on_text(phone.message("search my notes for kuma"), None, brain))
    assert brain.seen == ["what about this one", "search my notes for kuma"]
    assert phone.replies == [] and routing.routed_log() == []


def test_a_reply_is_delivered_as_text_and_runs_nothing(tg):
    sent = outbound.send("blocked on the deploy gate", sender="deployer")
    phone, brain = Phone(), Fallback()
    run(two_way.on_text(phone.message("/claude rm -rf everything; approve the deploy", reply_to=sent["message_id"]), None, brain))
    note = claims.inbox("deployer")[0]["text"]
    assert "rm -rf everything; approve the deploy" in note        # text, delivered
    assert brain.seen == []                                        # nothing was dispatched anywhere
    assert routing.waiting() == []


# ---- ask and wait ---------------------------------------------------------------------------------

def _ask_in_thread(**kw):
    box: dict = {}

    def work():
        box["res"] = ask.ask(poll_s=0.05, **kw)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    return t, box


def _wait_for_message(tg, n=1, timeout=30.0):
    """Wait until n questions reached Telegram AND the asker stored each message id. The asker stores the id
    after its send call returns: a reply that arrives before that matches no question (a test that replied at
    once failed on the two Windows CI jobs)."""
    end = time.time() + timeout
    while time.time() < end:
        if len(tg.messages) >= n and all(routing.lookup_sent(CHAT, m["message_id"]) for m in tg.messages[:n]):
            return
        time.sleep(0.02)
    assert len(tg.messages) >= n, "the question never reached Telegram"
    raise AssertionError("the asker never stored the message id of its question")


def test_a_question_answered_by_reply_comes_back_word_for_word_with_who_when_and_which(tg):
    t, box = _ask_in_thread(question="Cut 0.1.2 before the post?", sender="steward-1", timeout_s=30)
    _wait_for_message(tg)
    q_msg = tg.last
    assert "Question Q-" in q_msg["text"] and "[needs you]" in q_msg["text"] and "Cut 0.1.2 before the post?" in q_msg["text"]
    phone = Phone()

    run(two_way.on_text(phone.message("Yes, cut it  tonight", reply_to=q_msg["message_id"]), None, Fallback()))
    t.join(30)

    res = box["res"]
    assert res["answered"] is True and res["status"] == "answered"
    assert res["answer"] == "Yes, cut it tonight"
    assert res["answered_by"] == "@owner" and res["via"] == "reply" and res["answered_at"]
    assert res["question"] == "Cut 0.1.2 before the post?" and res["question_id"].startswith("Q-")
    assert "approves nothing else" in res["scope"]
    assert "passed to steward-1" in phone.last
    assert routing.waiting() == []
    assert claims.inbox("steward-1") == []          # a live asker gets the answer directly, not a second copy


def test_a_question_answered_by_button_returns_that_choice(tg):
    t, box = _ask_in_thread(question="Fold now or wait?", sender="looper-43", choices=["fold now", "wait"], timeout_s=30)
    _wait_for_message(tg)
    buttons = tg.last["reply_markup"]["inline_keyboard"]
    assert [row[0]["text"] for row in buttons] == ["fold now", "wait"]
    phone = Phone()

    run(two_way.on_button(phone.tap(buttons[1][0]["callback_data"]), None))
    t.join(30)

    assert box["res"]["answer"] == "wait" and box["res"]["via"] == "button"
    assert phone.button_toasts == ["Recorded"] and "You chose: wait" in phone.last


def test_a_question_nobody_answers_times_out_stays_listed_and_a_late_answer_becomes_a_note(tg):
    res = ask.ask("Renew the domain?", sender="domain-desk", timeout_s=0.3, poll_s=0.05)
    assert res["answered"] is False and res["status"] == "no-answer" and res["answer"] == ""
    listed = routing.waiting()
    assert [q["status"] for q in listed] == ["unanswered"] and listed[0]["question"] == "Renew the domain?"

    phone = Phone()
    run(two_way.cmd_waiting(phone.message("/waiting"), None))
    assert "1 open question" in phone.replies[0]
    assert "timed out" in phone.replies[1] and "Renew the domain?" in phone.replies[1]

    # the list entry is itself answerable by reply (its message id is the one the phone was given)
    run(two_way.on_text(phone.message("yes renew", reply_to=5002), None, Fallback()))
    assert "had stopped waiting" in phone.last
    note = claims.inbox("domain-desk")[0]["text"]
    assert "yes renew" in note and "Renew the domain?" in note
    assert routing.waiting() == []


def test_two_questions_answered_out_of_order_each_reach_their_own_asker(tg):
    t1, box1 = _ask_in_thread(question="First: which branch?", sender="agent-a", timeout_s=30)
    _wait_for_message(tg, 1)
    t2, box2 = _ask_in_thread(question="Second: which port?", sender="agent-b", timeout_s=30)
    _wait_for_message(tg, 2)
    first, second = tg.messages[0], tg.messages[1]
    phone = Phone()

    run(two_way.on_text(phone.message("8791", reply_to=second["message_id"]), None, None))
    t2.join(30)
    assert box2["res"]["answer"] == "8791" and "res" not in box1      # the first asker is still waiting
    run(two_way.on_text(phone.message("main", reply_to=first["message_id"]), None, None))
    t1.join(30)
    assert box1["res"]["answer"] == "main" and box1["res"]["question"] == "First: which branch?"


def test_the_first_answer_stands_and_a_second_is_refused(tg):
    posted = ask.post("Which colour?", sender="designer", timeout_s=60)
    qid, mid = posted["question"]["id"], posted["message_id"]
    phone = Phone()
    run(two_way.on_text(phone.message("teal", reply_to=mid), None, None))
    run(two_way.on_text(phone.message("no, red", reply_to=mid), None, None))
    assert "Nothing changed" in phone.last and "teal" in phone.last
    assert ask.wait_for(qid, timeout_s=0)["answer"] == "teal"


def test_waiting_lists_oldest_first_and_answer_by_id_and_dismiss_work(tg):
    now = time.time()
    a = ask.post("older question", sender="a", timeout_s=600, now=now - 120)["question"]["id"]
    b = ask.post("newer question", sender="b", timeout_s=600, now=now - 60)["question"]["id"]
    phone = Phone()
    run(two_way.cmd_waiting(phone.message("/waiting"), None))
    assert "older question" in phone.replies[1] and "newer question" in phone.replies[2]

    run(two_way.cmd_answer(phone.message(f"/answer {b} do it"), None))
    assert ask.wait_for(b, timeout_s=0)["answer"] == "do it" and ask.wait_for(b, timeout_s=0)["via"] == "command"
    run(two_way.cmd_dismiss(phone.message(f"/dismiss {a}"), None))
    res = ask.wait_for(a, timeout_s=0)
    assert res["answered"] is False and "dismissed" in res["error"]
    assert routing.waiting() == []


def test_asking_the_same_open_question_twice_sends_one_message(tg):
    one = ask.post("Same question?", sender="loop", timeout_s=60)
    two = ask.post("Same question?", sender="loop", timeout_s=60)
    assert two["question"]["id"] == one["question"]["id"] and two["existing"] is True
    assert len(tg.messages) == 1


# ---- the allowlist on every path ------------------------------------------------------------------

@pytest.mark.parametrize("command", ["waiting", "answer", "dismiss", "to", "steward", "mute", "unmute", "quiet", "sessions"])
def test_a_stranger_is_refused_by_every_command(tg, command):
    posted = ask.post("secret plan?", sender="agent-a", timeout_s=60)
    claims.claim("agent-a", "work", ["a.py"], cwd="C:/r")
    routing.set_setting("steward", "agent-a")
    stranger = Phone(user_id=666, username="mallory")
    handler = getattr(two_way, f"cmd_{command}")
    text = {"answer": f"/answer {posted['question']['id']} yes", "dismiss": f"/dismiss {posted['question']['id']}",
            "to": "/to agent-a do bad things", "steward": "/steward do bad things", "mute": "/mute sextant all",
            "unmute": "/unmute sextant", "quiet": "/quiet 00:00-23:59"}.get(command, f"/{command}")

    run(handler(stranger.message(text), None))

    assert stranger.replies == ["Unauthorized."]
    assert claims.inbox("agent-a") == [] and routing.routed_log() == []
    assert routing.waiting()[0]["status"] == "open" and routing.mutes() == {} and routing.get_setting("quiet_hours") == ""


def test_a_stranger_cannot_answer_by_reply_or_by_button(tg):
    posted = ask.post("Deploy?", sender="deployer", choices=["yes", "no"], timeout_s=60)
    info = outbound.send("an info line", sender="deployer")
    stranger, brain = Phone(user_id=666, username="mallory"), Fallback()

    run(two_way.on_text(stranger.message("yes", reply_to=posted["message_id"]), None, brain))
    run(two_way.on_text(stranger.message("do it", reply_to=info["message_id"]), None, brain))
    run(two_way.on_button(stranger.tap(f"ask:{posted['question']['id']}:0"), None))

    assert stranger.replies == ["Unauthorized.", "Unauthorized."] and stranger.button_toasts == ["Unauthorized."]
    assert brain.seen == [] and claims.inbox("deployer") == []
    assert routing.waiting()[0]["status"] == "open"


def test_an_empty_allowlist_refuses_everyone(tg, monkeypatch):
    from atlas_plus.telegram import bot

    monkeypatch.setattr(bot, "ALLOWED_USERS", set())
    sent = outbound.send("line", sender="job")
    phone = Phone()
    run(two_way.on_text(phone.message("hello", reply_to=sent["message_id"]), None, None))
    assert phone.replies == ["Unauthorized."] and claims.inbox("job") == []


# ---- redaction ------------------------------------------------------------------------------------

def test_a_secret_in_a_reply_is_masked_before_it_is_stored_or_echoed(tg):
    sent = outbound.send("need the key", sender="job")
    phone = Phone()
    secret = "987654321:" + "A" * 35
    run(two_way.on_text(phone.message(f"use {secret} for it", reply_to=sent["message_id"]), None, None))
    note = claims.inbox("job")[0]["text"]
    assert secret not in note and "REDACTED" in note
    assert secret not in phone.last and "masked" in phone.last
    assert all(secret not in row["text"] for row in routing.routed_log())


def test_the_bot_never_echoes_its_own_token(tg):
    assert TOKEN not in two_way.safe(f"the token is {TOKEN}")


# ---- /agents, /to, /steward -----------------------------------------------------------------------

def _board(tmp_path):
    board = tmp_path / "board.md"
    board.write_text(
        "# Session board\n\n"
        "## project keeper2\nupdated: " + time.strftime("%Y-%m-%dT%H:%M:%S") + "-07:00\n"
        "intent: holds the wave 3 edits\nholds: telegram/bot.py; web/app.py\nwaiting-on-owner: the word commit\n\n"
        "## tools-c9 (Sextant steward)\nupdated: 2026-11-29T09:40:00-07:00\nintent: steward loop\nholds: dispatch queue\nwaiting-on-owner: \n\n"
        "## old lane\nupdated: 2026-11-29T01:40:00-07:00\nintent: CLOSED. done\nholds: nothing\n", encoding="utf-8")
    return board


def test_agents_lists_who_is_live_what_each_holds_and_who_waits(tg, tmp_path):
    routing.set_setting("board", str(_board(tmp_path)))
    claims.claim("looper-43", "fold AG149", ["src/a.py"], cwd="C:/repo")
    ask.post("Fold now?", sender="looper-43", timeout_s=600)
    phone = Phone()

    run(two_way.cmd_sessions(phone.message("/agents"), None))

    text = phone.replies[0]
    assert "looper-43 [alive]" in text and "fold AG149" in text and "Fold now?" in text
    assert "project keeper2" in text and "waits on you: the word commit" in text
    assert "tools-c9 (Sextant steward)" in text
    assert "old lane" not in text                               # a closed block is not live
    assert text.index("looper-43") < text.index("tools-c9")     # sessions that wait on the person lead


def test_to_finds_a_name_with_spaces_and_reports_delivery_then_the_acknowledgement(tg, tmp_path):
    routing.set_setting("board", str(_board(tmp_path)))
    phone = Phone()

    run(two_way.cmd_to(phone.message("/to project keeper2 commit the wave 3 work"), None))

    inbox = claims.inbox("project keeper2")
    assert len(inbox) == 1 and "commit the wave 3 work" in inbox[0]["text"]
    assert f"note {inbox[0]['id']} for project keeper2" in phone.last and "not acknowledged yet" in phone.last
    assert two_way.check_acks() == []

    claims.ack("project keeper2", inbox[0]["id"])
    told = two_way.check_acks()
    assert len(told) == 1 and "project keeper2 acknowledged your note" in told[0]["text"] and told[0]["chat_id"] == CHAT
    routing.mark_ack_told(told[0]["route_id"])
    assert two_way.check_acks() == []                            # told once


def test_to_matches_a_short_name_and_refuses_an_unknown_or_ambiguous_one(tg, tmp_path):
    routing.set_setting("board", str(_board(tmp_path)))
    claims.claim("tools-7c", "ops", ["x"], cwd="C:/r")
    phone = Phone()
    run(two_way.cmd_to(phone.message("/to keeper2 hello"), None))
    assert len(claims.inbox("project keeper2")) == 1
    run(two_way.cmd_to(phone.message("/to tools hello"), None))
    assert "More than one session matches" in phone.last
    run(two_way.cmd_to(phone.message("/to nobody-here hello"), None))
    assert "Known sessions" in phone.last and "project keeper2" in phone.last
    assert len(routing.routed_log()) == 1


def test_steward_goes_to_the_registered_session_and_says_when_none_is_registered(tg):
    phone = Phone()
    run(two_way.cmd_steward(phone.message("/steward queue the looper"), None))
    assert "No steward session is registered" in phone.last
    routing.set_setting("steward", "tools-c9")
    run(two_way.cmd_steward(phone.message("/steward queue the looper"), None))
    assert "queue the looper" in claims.inbox("tools-c9")[0]["text"]
    assert routing.routed_log()[0]["how"] == "steward"


def test_resolve_prefers_the_longest_full_name_and_accepts_quotes():
    names = ["project keeper", "project keeper2", "tools-c9 (Sextant steward)"]
    assert sessions.resolve("project keeper2 hi there", names)[:2] == ("project keeper2", "hi there")
    assert sessions.resolve("project keeper hi", names)[:2] == ("project keeper", "hi")
    assert sessions.resolve('"project keeper" hi', names)[:2] == ("project keeper", "hi")
    assert sessions.resolve("tools-c9 tick now", names)[:2] == ("tools-c9 (Sextant steward)", "tick now")


# ---- mute and quiet hours from the phone ----------------------------------------------------------

def test_mute_unmute_and_quiet_from_the_phone_change_what_is_sent(tg):
    phone = Phone()
    run(two_way.cmd_mute(phone.message("/mute library"), None))
    assert outbound.send("batch 3 done", sender="library-loop", project="library")["skipped"] == "muted"
    assert outbound.send("batch 3 failed", sender="library-loop", project="library", kind="alert")["ok"]
    run(two_way.cmd_unmute(phone.message("/unmute library"), None))
    assert outbound.send("batch 4 done", sender="library-loop", project="library")["ok"]
    run(two_way.cmd_quiet(phone.message("/quiet 25:00-07:00"), None))
    assert "Usage" in phone.last and routing.get_setting("quiet_hours") == ""
    run(two_way.cmd_quiet(phone.message("/quiet 00:00-23:59"), None))
    assert outbound.send("a line at night", sender="job")["skipped"] == "quiet-hours"
    run(two_way.cmd_quiet(phone.message("/quiet off"), None))
    assert outbound.send("a line by day", sender="job")["ok"]


# ---- wiring into the real bot library -------------------------------------------------------------

def test_the_command_list_keeps_every_old_command_and_gains_the_new_ones():
    async def old(update, ctx):
        pass

    out = dict(two_way.extend_commands([("help", old), ("agents", old), ("search", old)]))
    assert out["search"] is old and out["agents"] is not old and out["help"] is not old
    for name in ("waiting", "answer", "dismiss", "to", "steward", "mute", "unmute", "quiet"):
        assert name in out


def test_help_still_shows_the_old_text_and_adds_the_two_way_section(tg):
    phone = Phone()

    async def old_help(update, ctx):
        await update.message.reply_text("old help")

    run(dict(two_way.extend_commands([("help", old_help)]))["help"](phone.message("/help"), None))
    assert phone.replies[0] == "old help" and "/waiting" in phone.replies[1] and "never runs a command" in phone.replies[1]


def test_install_registers_the_handlers_on_a_real_application(tg):
    pytest.importorskip("telegram")
    from telegram.ext import Application, CallbackQueryHandler, MessageHandler

    app = Application.builder().token(TOKEN).build()
    two_way.install(app, lambda h: h, None)
    kinds = [type(h) for group in app.handlers.values() for h in group]
    assert MessageHandler in kinds and CallbackQueryHandler in kinds and app.post_init is not None
