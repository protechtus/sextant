"""The one outbound call, the command line and the MCP tool, tested on outcomes against a
stand-in Telegram (tests/tg_fake.py): what reaches the chat, what is held and why, what a script
is told through its exit code, and what survives the processes that wrote it.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from atlas_plus.coord import store as claims
from atlas_plus.telegram import ask, outbound, routing, two_way
from tests.tg_fake import CHAT, OWNER, TOKEN, FakeTelegram, Phone

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture()
def tg(monkeypatch, tmp_path):
    fake = FakeTelegram()
    monkeypatch.setenv("ATLAS_TELEGRAM_API_BASE", fake.base)
    monkeypatch.setenv("ATLAS_TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("ATLAS_TELEGRAM_CHAT_ID", CHAT)
    monkeypatch.setenv("ATLAS_TELEGRAM_ROUTING_DB", str(tmp_path / "tg" / "routing.sqlite"))
    monkeypatch.setenv("ATLAS_CLAIMS_DB", str(tmp_path / "tg" / "claims.sqlite"))
    for var in ("ATLAS_TELEGRAM_RATE_MAX", "ATLAS_TELEGRAM_RATE_WINDOW_S", "ATLAS_TELEGRAM_DEDUPE_S",
                "ATLAS_SESSION_NAME", "SEXTANT_SESSION_NAME", "CLAUDE_CODE_SESSION_ID", "ATLAS_SESSION_BOARD"):
        monkeypatch.delenv(var, raising=False)
    from atlas_plus.telegram import bot

    monkeypatch.setattr(bot, "ALLOWED_USERS", {OWNER})
    yield fake
    fake.close()


def _cli(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, "-m", "atlas_plus.telegram.cli", *args], capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=timeout)


# ---- what a message carries -----------------------------------------------------------------------

def test_a_message_names_its_sender_kind_project_and_reference_and_is_recorded(tg):
    res = outbound.send("Sweep 44 closed.", sender="looper-44", kind="info", project="sextant", ref="SEX-070",
                        title="Sextant loop", host="BOX")
    assert res["ok"] and res["sent"]
    text = tg.last["text"]
    assert text.startswith("Sextant loop\nSweep 44 closed.")
    assert "from looper-44 on BOX | sextant | SEX-070" in text and "Reply to this message to answer looper-44." in text
    rec = routing.lookup_sent(CHAT, res["message_id"])
    assert (rec["sender"], rec["kind"], rec["project"], rec["ref"], rec["host"]) == ("looper-44", "info", "sextant", "SEX-070", "BOX")
    assert rec["text"] == "Sweep 44 closed."


def test_a_message_without_a_sender_or_with_an_unknown_kind_is_refused(tg):
    assert outbound.send("hello", sender="  ")["skipped"] == "no-sender"
    assert outbound.send("hello", sender="job", kind="shout")["skipped"] == "bad-kind"
    assert outbound.send("   ", sender="job")["skipped"] == "empty"
    assert tg.messages == []


def test_without_the_two_settings_nothing_is_sent_and_the_reason_names_them(tg, monkeypatch):
    monkeypatch.delenv("ATLAS_TELEGRAM_CHAT_ID")
    res = outbound.send("hello", sender="job")
    assert res["skipped"] == "not-configured" and "ATLAS_TELEGRAM_CHAT_ID" in res["error"]
    assert tg.messages == []


def test_a_failure_at_telegram_is_an_answer_not_an_exception_and_never_shows_the_token(tg):
    tg.fail_with = 400
    res = outbound.send("hello", sender="job")
    assert res["ok"] is False and res["skipped"] == "send-failed"
    assert "400" in res["error"] and TOKEN not in res["error"]


# ---- redaction ------------------------------------------------------------------------------------

def test_a_secret_in_an_outbound_message_never_reaches_telegram(tg, monkeypatch):
    fake_key = "brain-" + "x1y2" * 5      # a stand-in value, long enough for the exact-value pass
    monkeypatch.setenv("ATLAS_BRAIN_API_KEY", fake_key)
    res = outbound.send(f"the bot token is {TOKEN} and the key is {fake_key}", sender="careless-job")
    assert res["ok"] and res["redacted"] is True
    wire = json.dumps(tg.last)
    assert TOKEN not in wire and fake_key not in wire and "REDACTED" in wire
    stored = routing.lookup_sent(CHAT, res["message_id"])["text"]
    assert TOKEN not in stored and fake_key not in stored


def test_a_question_with_a_secret_in_it_is_masked_too(tg):
    posted = ask.post(f"Is {TOKEN} still the right token?", sender="job", timeout_s=60)
    assert posted["ok"] and TOKEN not in json.dumps(tg.last) and TOKEN not in routing.waiting()[0]["question"]


# ---- the flood limit and duplicates ---------------------------------------------------------------

def test_the_flood_limit_holds_a_loop_and_leaves_room_for_a_question(tg, monkeypatch):
    monkeypatch.setenv("ATLAS_TELEGRAM_RATE_MAX", "5")
    results = [outbound.send(f"tick {i}", sender="runaway-loop") for i in range(12)]
    assert [r["ok"] for r in results] == [True] * 5 + [False] * 7
    assert {r["skipped"] for r in results[5:]} == {"rate-limit"} and "flood limit" in results[5]["error"]
    assert len(tg.messages) == 5
    assert outbound.send("another sender is not affected", sender="calm-job")["ok"]
    assert ask.post("The loop is stuck. Stop it?", sender="runaway-loop", timeout_s=60)["ok"]   # urgent has its own room
    assert len(tg.messages) == 7


def test_the_flood_window_passes_and_the_sender_may_send_again(tg, monkeypatch):
    monkeypatch.setenv("ATLAS_TELEGRAM_RATE_MAX", "2")
    monkeypatch.setenv("ATLAS_TELEGRAM_RATE_WINDOW_S", "600")
    t0 = time.time()
    assert [outbound.send(f"m{i}", sender="loop", now=t0 + i)["ok"] for i in range(3)] == [True, True, False]
    assert outbound.send("later", sender="loop", now=t0 + 700)["ok"]


def test_the_same_text_twice_in_a_row_is_one_message(tg):
    t0 = time.time()
    assert outbound.send("backup failed", sender="backup", kind="alert", now=t0)["ok"]
    again = outbound.send("backup failed", sender="backup", kind="alert", now=t0 + 30)
    assert again["skipped"] == "duplicate" and len(tg.messages) == 1
    assert outbound.send("backup failed", sender="backup", kind="alert", now=t0 + 400)["ok"]      # after the window
    assert outbound.send("backup failed", sender="other-guard", kind="alert", now=t0 + 401)["ok"]  # another sender


# ---- mute and quiet hours -------------------------------------------------------------------------

def test_quiet_hours_are_off_by_default(tg):
    assert routing.get_setting("quiet_hours") == ""
    for hour in (0, 3, 12, 23):
        at = time.mktime(time.struct_time((2026, 11, 29, hour, 30, 0, 0, 0, -1)))
        assert outbound.send(f"line at {hour}", sender="job", now=at)["ok"]


def test_quiet_hours_hold_info_send_a_question_silently_and_let_an_alert_ring(tg):
    routing.set_setting("quiet_hours", "22:00-07:00")
    night = time.mktime(time.struct_time((2026, 11, 29, 23, 30, 0, 0, 0, -1)))
    day = time.mktime(time.struct_time((2026, 11, 29, 12, 0, 0, 0, 0, -1)))
    assert outbound.send("info at night", sender="job", now=night)["skipped"] == "quiet-hours"
    assert outbound.send("question at night", sender="job", kind="needs-you", now=night)["ok"]
    assert tg.last.get("disable_notification") is True
    assert outbound.send("alert at night", sender="job", kind="alert", now=night)["ok"]
    assert "disable_notification" not in tg.last
    assert outbound.send("info by day", sender="job", now=day)["ok"]


def test_a_muted_project_is_held_and_all_holds_alerts_too(tg):
    routing.mute("Garden")
    assert outbound.send("price moved", sender="garden", project="garden")["skipped"] == "muted"
    assert outbound.send("restock!", sender="garden", project="garden", kind="alert")["ok"]
    assert outbound.send("another project", sender="kitchen", project="kitchen")["ok"]
    routing.mute("garden", "all")
    assert outbound.send("restock again!", sender="garden", project="garden", kind="alert")["skipped"] == "muted"
    routing.mute("garden", "off")
    assert outbound.send("price moved again", sender="garden", project="garden")["ok"]


# ---- the ntfy sibling keeps the same rules --------------------------------------------------------

def test_the_ntfy_push_applies_the_same_rules_when_it_is_given_a_sender(tg, monkeypatch):
    from atlas_plus.telegram import notify

    posted = []

    class Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, content=None, headers=None):
            posted.append((url, content, headers))

            class R:
                def raise_for_status(self):
                    return None
            return R()

    import httpx

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setattr(notify, "NTFY_TOPIC", "topic-x")
    routing.mute("library")
    assert asyncio.run(notify.push("Batch", "done", sender="library-loop", project="library")) is False
    assert asyncio.run(notify.push("Batch", f"token {TOKEN}", sender="library-loop", project="research")) is True
    assert len(posted) == 1 and TOKEN not in posted[0][1]
    assert asyncio.run(notify.push("Old caller", "no sender given")) is True      # callers that predate this still work
    assert len(posted) == 2


# ---- the command line -----------------------------------------------------------------------------

def test_cli_send_reaches_telegram_and_its_exit_codes_tell_a_script_what_happened(tg):
    ok = _cli("send", "lane folded", "--sender", "looper-44", "--project", "sextant")
    assert ok.returncode == 0 and ok.stdout.strip() == "sent" and "from looper-44" in tg.last["text"]
    dup = _cli("send", "lane folded", "--sender", "looper-44", "--project", "sextant")
    assert dup.returncode == 3 and "NOT sent" in dup.stderr and "duplicate" in dup.stderr
    nobody = _cli("send", "who am I")
    assert nobody.returncode == 2 and "No sender name" in nobody.stderr and "--sender" in nobody.stderr
    tg.fail_with = 500
    down = _cli("send", "telegram is down", "--sender", "looper-44")
    assert down.returncode == 1 and "NOT sent" in down.stderr and TOKEN not in down.stderr + down.stdout


def test_cli_send_final_marks_the_sender_ended(tg):
    assert _cli("send", "all done", "--sender", "one-shot", "--final").returncode == 0
    assert routing.liveness("one-shot")["state"] == "ended"


def test_cli_ask_blocks_until_the_reply_and_prints_the_answer_alone(tg):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen([sys.executable, "-m", "atlas_plus.telegram.cli", "ask", "Push the branch?", "--choice", "yes",
                             "--choice", "no", "--sender", "headless-7", "--timeout", "1"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    end = time.time() + 60
    while not tg.messages and time.time() < end:
        time.sleep(0.05)
    assert tg.messages, proc.stderr.read() if proc.poll() is not None else "the question never reached Telegram"
    # the child stores the message id after its send call returns: a reply before that matches no question
    while not routing.lookup_sent(CHAT, tg.last["message_id"]) and time.time() < end:
        time.sleep(0.05)
    assert routing.lookup_sent(CHAT, tg.last["message_id"]), "the asker never stored the message id of its question"
    assert proc.poll() is None                                    # it is waiting
    phone = Phone()
    asyncio.run(two_way.on_text(phone.message("no, not before the suite", reply_to=tg.last["message_id"]), None, None))
    out, err = proc.communicate(timeout=30)
    assert proc.returncode == 0 and out.strip() == "no, not before the suite"
    assert "answered by @owner" in err and "approves nothing else" in err


def test_cli_ask_with_no_answer_exits_4_and_the_question_stays_listed(tg):
    res = _cli("ask", "Anyone there?", "--sender", "headless-8", "--timeout", "0.01", "--json")
    assert res.returncode == 4
    data = json.loads(res.stdout)
    assert data["answered"] is False and data["status"] == "no-answer"
    assert "stays listed" in res.stderr
    listed = _cli("waiting")
    assert "Anyone there?" in listed.stdout and "timed out" in listed.stdout


def test_what_one_process_wrote_another_reads_a_bot_restart_loses_nothing(tg):
    """The asker, the bot and a later reader are three processes; the store is the only link."""
    sent = _cli("send", "started the migration", "--sender", "migrator")
    asked = _cli("ask", "Run step 2?", "--sender", "migrator", "--no-wait")
    assert sent.returncode == 0 and asked.returncode == 0
    qid = asked.stdout.strip()
    info_id, q_id = tg.messages[0]["message_id"], tg.messages[1]["message_id"]

    # a "restarted bot": a fresh interpreter that only has the store on disk
    script = (
        "import asyncio, sys\n"
        f"sys.path.insert(0, {str(REPO)!r}); sys.path.insert(0, {str(REPO / 'src')!r})\n"
        "from atlas_plus.telegram import bot, two_way\n"
        "from tests.tg_fake import Phone, OWNER\n"
        "bot.ALLOWED_USERS = {OWNER}\n"
        "p = Phone()\n"
        f"asyncio.run(two_way.on_text(p.message('step 2 is fine', reply_to={q_id}), None, None))\n"
        f"asyncio.run(two_way.on_text(p.message('and tell me when done', reply_to={info_id}), None, None))\n"
        "print('\\n'.join(p.replies))\n"
    )
    bot_run = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, encoding="utf-8",
                             env=dict(os.environ), timeout=120)
    assert bot_run.returncode == 0, bot_run.stderr
    assert f"Answer to {qid}" in bot_run.stdout and "Left for migrator" in bot_run.stdout

    later = _cli("answer-of", qid)
    assert later.returncode == 0 and later.stdout.strip() == "step 2 is fine"
    assert "and tell me when done" in claims.inbox("migrator")[0]["text"]
    log = _cli("log")
    assert "@owner -> migrator" in log.stdout and "[reply]" in log.stdout and "[answer-reply]" in log.stdout


def test_cli_set_show_and_agents(tg, tmp_path):
    assert _cli("set", "steward", "tools-c9").returncode == 0
    assert _cli("set", "colour", "blue").returncode == 2
    assert _cli("mute", "library").returncode == 0
    shown = json.loads(_cli("show", "--json").stdout)
    assert shown["steward"] == "tools-c9" and shown["mutes"] == {"library": "info"} and shown["quiet_hours"] == "off"
    assert shown["token_set"] is True and TOKEN not in json.dumps(shown)
    claims.claim("looper-44", "fold", ["a.py"], cwd="C:/r")
    assert "looper-44 [alive]" in _cli("agents").stdout


def test_the_umbrella_command_knows_telegram_and_ask(tg):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    base = [sys.executable, "-c", "import sys; from atlas_plus.cli import main; sys.argv[0] = 'sextant'; main()"]
    sent = subprocess.run([*base, "telegram", "send", "through the umbrella", "--sender", "u1"], capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=120)
    assert sent.returncode == 0 and "through the umbrella" in tg.last["text"]
    asked = subprocess.run([*base, "ask", "Umbrella question?", "--sender", "u1", "--no-wait"], capture_output=True,
                           text=True, encoding="utf-8", env=env, timeout=120)
    assert asked.returncode == 0 and asked.stdout.strip().startswith("Q-") and "Umbrella question?" in tg.last["text"]


# ---- the MCP tool ---------------------------------------------------------------------------------

def test_the_mcp_tool_waits_in_slices_and_returns_the_answer_to_its_asker_only(tg):
    from atlas_plus.mcp.memory_server.tools.telegram_ask import telegram_ask

    first = asyncio.run(telegram_ask("agent-x", "Merge the lane?", ["yes", "no"], timeout_minutes=5, wait_seconds=0))
    assert first["status"] == "waiting" and first["answered"] is False and first["question_id"] in first["next"]
    assert len(tg.messages) == 1
    qid = first["question_id"]

    again = asyncio.run(telegram_ask("agent-x", question_id=qid, wait_seconds=0))
    assert again["status"] == "waiting" and len(tg.messages) == 1          # nothing was sent twice
    other = asyncio.run(telegram_ask("agent-y", question_id=qid, wait_seconds=0))
    assert other["ok"] is False and "only its asker" in other["error"]

    phone = Phone()
    asyncio.run(two_way.on_button(phone.tap(f"ask:{qid}:0"), None))
    done = asyncio.run(telegram_ask("agent-x", question_id=qid, wait_seconds=0))
    assert done["status"] == "answered" and done["answer"] == "yes" and done["answered_by"] == "@owner"
    assert "approves nothing else" in done["scope"]


def test_the_mcp_tool_refuses_a_call_without_a_session_or_a_question(tg):
    from atlas_plus.mcp.memory_server.tools.telegram_ask import telegram_ask

    assert asyncio.run(telegram_ask("", "q?"))["ok"] is False
    assert asyncio.run(telegram_ask("agent-x"))["ok"] is False
    assert tg.messages == []


def test_the_server_registers_the_tool():
    from atlas_plus.mcp.memory_server.server import mcp

    names = {t.name for t in asyncio.new_event_loop().run_until_complete(mcp.list_tools())}
    assert "telegram_ask_tool" in names


def test_a_redirect_from_the_api_is_refused_so_the_token_goes_nowhere_else(tg, monkeypatch):
    """The URL carries the token: a 302 must not be followed to another host."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = []

    class Elsewhere(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen.append(self.path)
            self.send_response(200)
            self.end_headers()

        do_GET = do_POST

    other = ThreadingHTTPServer(("127.0.0.1", 0), Elsewhere)
    threading.Thread(target=other.serve_forever, daemon=True).start()

    class Redirector(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{other.server_address[1]}{self.path}")
            self.send_header("Content-Length", "0")
            self.end_headers()

    front = ThreadingHTTPServer(("127.0.0.1", 0), Redirector)
    threading.Thread(target=front.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv("ATLAS_TELEGRAM_API_BASE", f"http://127.0.0.1:{front.server_address[1]}")
        res = outbound.send("hello", sender="job")
        assert res["ok"] is False and res["skipped"] == "send-failed" and "302" in res["error"]
        assert seen == []
    finally:
        front.shutdown(); front.server_close(); other.shutdown(); other.server_close()


def test_a_send_that_failed_at_telegram_can_be_retried_at_once(tg, monkeypatch):
    """A failure is not a message: it must not make the retry a duplicate or use up the flood allowance."""
    monkeypatch.setenv("ATLAS_TELEGRAM_RATE_MAX", "1")
    tg.fail_with = 500
    assert outbound.send("sweep closed", sender="looper")["skipped"] == "send-failed"
    tg.fail_with = None
    again = outbound.send("sweep closed", sender="looper")
    assert again["ok"] and len(tg.messages) == 1
