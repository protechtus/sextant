"""Telegram from a terminal or a script: `sextant telegram ...` (also `atlas-telegram`), and `sextant ask`.

    sextant telegram send "suite green, 412 passed" --sender looper-43 --project sextant
    sextant ask "Fold now or wait for the suite?" --choice "fold now" --choice wait --sender looper-43
    sextant telegram waiting          questions nobody has answered
    sextant telegram agents           who is live
    sextant telegram log              what was routed to whom
    sextant telegram set steward "<session name>"

Exit codes a script can rely on. `send`: 0 sent, 3 held by a rule (muted, quiet hours, duplicate,
flood limit), 1 not sent (not configured, Telegram unreachable), 2 usage. `ask`: 0 answered (the
answer alone on stdout), 4 no answer in time, 1 not sent, 2 usage. Every non-zero exit ends on
stderr with what happened and the next step.
"""

from __future__ import annotations

import json as _json
import sys
from typing import List, Optional

import typer

from atlas_plus._console import utf8_stdout_when_piped as _utf8_piped
from atlas_plus._typer import Typer as _SextantTyper

_utf8_piped()

app = _SextantTyper(
    help="Telegram, both ways: send a line as a named sender, ask your person a question and wait "
         "for the answer, see who waits on them. Needs ATLAS_TELEGRAM_BOT_TOKEN and "
         "ATLAS_TELEGRAM_CHAT_ID; answers arrive through the running bot (atlas-telegram-bot).",
    no_args_is_help=True,
)

HELD, NO_ANSWER = 3, 4
_SENDER_HELP = ("Who is sending: the session or job name the reply should reach. Default: the setting "
                "ATLAS_SESSION_NAME, else the id Claude Code gives the shells it starts.")


def _base() -> str:
    from atlas_plus import _next_step

    return "sextant telegram" if _next_step.umbrella() == "sextant" else "atlas-telegram"


def _err(*lines: str) -> None:
    for line in lines:
        print(line, file=sys.stderr)


_TEXT_ENV_HELP = ("Read the text from this environment variable instead of the argument (for wrapper "
                  "scripts: quotes and non-ASCII letters survive any shell).")


def _text(arg: Optional[str], env_name: str, what: str) -> str:
    import os

    text = os.environ.get(env_name, "") if env_name else (arg or "")
    if not text.strip():
        _err(f"No {what}: give it as the argument, or name a variable that holds it with --text-env.",
             f"Next: `{_base()} --help`.")
        raise typer.Exit(2)
    return text


def _sender(explicit: Optional[str]) -> str:
    from atlas_plus.coord import store
    from atlas_plus.telegram import routing

    who = routing.name(explicit or "") or store.session_from_env()
    if not who:
        from atlas_plus import _envnames

        _err("No sender name: a message has to say who it is from, so a reply can reach it.",
             f"Next: add --sender and a name to the command, or set {_envnames.spelled('ATLAS_SESSION_NAME')} "
             f"once for this terminal. Every option: `{_base()} --help`.")
        raise typer.Exit(2)
    return who


@app.command("send")
def cmd_send(
    text: Optional[str] = typer.Argument(None, help="The message."),
    text_env: str = typer.Option("", "--text-env", help=_TEXT_ENV_HELP),
    sender: Optional[str] = typer.Option(None, "--sender", "-s", help=_SENDER_HELP),
    kind: str = typer.Option("info", "--kind", "-k", help="info, needs-you, alert or test."),
    project: str = typer.Option("", "--project", "-p", help="A project tag (what a mute is keyed on)."),
    ref: str = typer.Option("", "--ref", help="A brief, ticket or claim id to show with the message."),
    title: str = typer.Option("", "--title", "-t", help="A first line above the text."),
    final: bool = typer.Option(False, "--final", help="This is the sender's last message: later replies are told it has ended."),
    json_output: bool = typer.Option(False, "--json"),
):
    """Send one line to the chat as a named sender. A reply to it in Telegram reaches that sender."""
    from atlas_plus.telegram import outbound

    who = _sender(sender)
    text = _text(text, text_env, "message")
    res = outbound.send(text, sender=who, kind=kind, project=project, ref=ref, title=title, final=final)
    if json_output:
        typer.echo(_json.dumps(res, indent=2))
    if res.get("ok"):
        if not json_output:
            typer.echo("sent" + (" (a part that looked like a secret was masked)" if res.get("redacted") else ""))
        return
    skipped = res.get("skipped", "")
    _err(f"NOT sent: {res.get('error', 'unknown reason')}")
    if skipped in ("muted", "quiet-hours", "duplicate", "rate-limit"):
        _err(f"Next: nothing to fix; a rule held this line ({skipped}). `{_base()} show` prints the rules in force.")
        raise typer.Exit(HELD)
    if skipped in ("no-sender", "bad-kind", "empty"):
        _err(f"Next: `{_base()} send --help` shows what a message takes.")
        raise typer.Exit(2)
    _err("Next: check the two settings and the network, then send it again.")
    raise typer.Exit(1)


@app.command("ask")
def cmd_ask(
    question: Optional[str] = typer.Argument(None, help="The question, as your person should read it."),
    text_env: str = typer.Option("", "--text-env", help=_TEXT_ENV_HELP),
    choice: Optional[List[str]] = typer.Option(None, "--choice", "-c", help="A choice to show as a button (repeat for each)."),
    timeout_min: float = typer.Option(30.0, "--timeout", help="Minutes to wait for the answer (default 30)."),
    sender: Optional[str] = typer.Option(None, "--sender", "-s", help=_SENDER_HELP),
    project: str = typer.Option("", "--project", "-p", help="A project tag."),
    ref: str = typer.Option("", "--ref", help="A brief, ticket or claim id to show with the question."),
    no_wait: bool = typer.Option(False, "--no-wait", help="Send the question, print its id and return (read the answer later with `answer-of`)."),
    json_output: bool = typer.Option(False, "--json"),
):
    """Ask your person one question on Telegram and wait for the answer.

    The answer is printed alone on stdout, word for word. It answers this question and approves
    nothing else. With no answer in time the exit code is 4 and the question stays in /waiting.
    """
    from atlas_plus.telegram import ask as _ask

    who = _sender(sender)
    question = _text(question, text_env, "question")
    if timeout_min <= 0:
        _err("The timeout has to be more than zero minutes.", f"Next: `{_base()} ask --help`.")
        raise typer.Exit(2)
    if no_wait:
        posted = _ask.post(question, sender=who, choices=list(choice or []), timeout_s=timeout_min * 60,
                           project=project, ref=ref)
        if not posted.get("ok"):
            _err(f"NOT sent: {posted.get('error', 'unknown reason')}", "Next: check the two settings and the network, then ask again.")
            raise typer.Exit(1)
        q = posted["question"]
        typer.echo(_json.dumps(posted, indent=2) if json_output else q["id"])
        return
    _err(f"asking, then waiting up to {timeout_min:g} minutes for the answer...")
    res = _ask.ask(question, sender=who, choices=list(choice or []), timeout_s=timeout_min * 60, project=project, ref=ref)
    _finish_ask(res, json_output)


def _finish_ask(res: dict, json_output: bool) -> None:
    if json_output:
        typer.echo(_json.dumps(res, indent=2))
    if res["status"] == "answered":
        if not json_output:
            typer.echo(res["answer"])
        _err(f"answered by {res['answered_by']} at {res['answered_at']} via {res['via']} (question {res['question_id']}).",
             "This answers that question only; it approves nothing else.")
        return
    if res["status"] == "no-answer":
        _err(f"No answer to {res['question_id']} after {res['waited_s']} s"
             + (f": {res['error']}" if res.get("error") else "."),
             f"The question stays listed as unanswered. Next: go on without an answer, or `{_base()} answer-of {res['question_id']}` later.")
        raise typer.Exit(NO_ANSWER)
    _err(f"NOT sent: {res.get('error', 'unknown reason')}", "Next: check the two settings and the network, then ask again.")
    raise typer.Exit(1)


@app.command("answer-of")
def cmd_answer_of(
    question_id: str = typer.Argument(..., help="The question id (Q-...)."),
    wait_min: float = typer.Option(0.0, "--wait", help="Minutes to wait for an answer that is not there yet."),
    json_output: bool = typer.Option(False, "--json"),
):
    """Read the answer to a question asked earlier (exit 4 when there is none yet)."""
    from atlas_plus.telegram import ask as _ask

    res = _ask.wait_for(question_id, timeout_s=max(0.0, wait_min * 60), give_up=False)
    _finish_ask(res, json_output)


@app.command("waiting")
def cmd_waiting(json_output: bool = typer.Option(False, "--json")):
    """Questions nobody has answered yet, oldest first (the bot's /waiting)."""
    from atlas_plus.telegram import routing, two_way

    qs = routing.waiting()
    if json_output:
        typer.echo(_json.dumps(qs, indent=2))
        return
    if not qs:
        typer.echo("No open questions.")
        return
    for q in qs:
        typer.echo(two_way.question_text(q).rsplit("\n", 1)[0] + "\n")


@app.command("agents")
def cmd_agents(json_output: bool = typer.Option(False, "--json")):
    """Who is live: sessions with a claim, recent senders, and the board file when one is set."""
    from atlas_plus.telegram import sessions

    entries = sessions.who_is_live()
    if json_output:
        typer.echo(_json.dumps(entries, indent=2))
        return
    if not entries:
        typer.echo("No live sessions on record.")
        return
    for line in sessions.lines(entries):
        typer.echo(line)


@app.command("log")
def cmd_log(limit: int = typer.Option(30, "--limit", "-n"), json_output: bool = typer.Option(False, "--json")):
    """What was routed to whom: every reply, note and answer delivered to an agent, newest first."""
    from atlas_plus.telegram import routing

    rows = routing.routed_log(limit)
    if json_output:
        typer.echo(_json.dumps(rows, indent=2))
        return
    if not rows:
        typer.echo("Nothing has been routed yet.")
        return
    for r in rows:
        note = f" (note {r['note_id']})" if r["note_id"] else ""
        typer.echo(f"{r['at']}  {r['by']} -> {r['to']}  [{r['how']}]{note}\n    {r['text']}")


@app.command("set")
def cmd_set(
    key: str = typer.Argument(..., help="steward (a session name), board (a Markdown file of sessions), or quiet_hours (HH:MM-HH:MM)."),
    value: str = typer.Argument(..., help="The value; `off` clears it."),
):
    """Set one of the channel's registry keys."""
    from atlas_plus.telegram import routing

    if key not in routing.SETTING_KEYS:
        _err(f"Unknown key {key!r}.", f"Next: one of {', '.join(routing.SETTING_KEYS)}.")
        raise typer.Exit(2)
    routing.set_setting(key, "" if value.strip().casefold() == "off" else value.strip())
    typer.echo(f"{key} = {routing.get_setting(key) or '(not set)'}")


@app.command("show")
def cmd_show(json_output: bool = typer.Option(False, "--json")):
    """The rules in force: registry keys, mutes, quiet hours, the flood limit, and where the store is."""
    import os

    from atlas_plus.telegram import outbound, routing, sessions

    info = {
        "store": str(routing.db_path()),
        "steward": routing.get_setting("steward"),
        "board": str(sessions.board_path() or ""),
        "quiet_hours": routing.get_setting("quiet_hours") or "off",
        "mutes": routing.mutes(),
        "flood_limit": f"{outbound._int_env('ATLAS_TELEGRAM_RATE_MAX', 20)} messages per "
                       f"{outbound._int_env('ATLAS_TELEGRAM_RATE_WINDOW_S', 600)} s per sender",
        "duplicate_window_s": outbound._int_env("ATLAS_TELEGRAM_DEDUPE_S", 300),
        "token_set": bool(os.environ.get("ATLAS_TELEGRAM_BOT_TOKEN", "").strip()),
        "chat_set": bool(os.environ.get("ATLAS_TELEGRAM_CHAT_ID", "").strip()),
    }
    if json_output:
        typer.echo(_json.dumps(info, indent=2))
        return
    for k, v in info.items():
        typer.echo(f"{k + ':':20}{v if v not in ('', {}) else '(not set)'}")


@app.command("mute")
def cmd_mute(
    project: str = typer.Argument(..., help="The project tag to silence."),
    everything: bool = typer.Option(False, "--all", help="Hold questions and alerts too, not only info lines."),
    off: bool = typer.Option(False, "--off", help="Lift the mute."),
):
    """Silence one project's lines (info lines by default; questions and alerts still come)."""
    from atlas_plus.telegram import routing

    routing.mute(project, "off" if off else ("all" if everything else "info"))
    typer.echo(f"{project}: {'not muted' if off else ('muted, everything' if everything else 'muted, info lines')}")


@app.command("done")
def cmd_done(sender: Optional[str] = typer.Option(None, "--sender", "-s", help=_SENDER_HELP)):
    """Say this sender has ended, without sending a message: later replies to it are told so."""
    from atlas_plus.telegram import routing

    who = _sender(sender)
    routing.touch_sender(who, ended=True)
    typer.echo(f"{who} is marked as ended.")


def main() -> None:
    """Console entry: a closed pipe ends quietly."""
    try:
        app()
    except OSError as exc:
        if exc.filename is None and (exc.errno in (22, 32) or exc.__class__.__name__ == "BrokenPipeError"):
            try:
                sys.stdout.close()
            except Exception:  # noqa: BLE001
                pass
            raise SystemExit(0)
        raise


if __name__ == "__main__":
    main()
