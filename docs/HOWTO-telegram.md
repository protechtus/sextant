# Telegram: your notes and your agents, from a phone

Sextant ships a Telegram bot. With it you can search and add notes from your phone, and your agents
and headless jobs can reach you there: they send you a line, you reply to that line and your words
land in that agent's inbox; an agent that is blocked can ask you a question and wait for the answer.

This page takes you from nothing to being asked a question by an agent. It needs a Telegram account
and about ten minutes.

Read this first: **a Telegram bot chat is not end to end encrypted.** Messages pass through
Telegram's servers and Telegram can read them. Treat the chat like email: fine for "the suite is
green, fold now?", wrong for a password. Sextant masks anything shaped like a secret before it sends
or stores a message, but that is a safety net, not a reason to paste one.

## 1. Create your bot

1. In Telegram, open a chat with **@BotFather** and send `/newbot`. Pick a name and a username.
   BotFather answers with a token (a number, a colon, a long string). That token is a password for
   the bot: keep it out of files you share.
2. Open a chat with **@userinfobot** and send anything. It answers with your numeric user id.
3. Open a chat with your new bot and press **Start**. (A bot cannot write to you first.)

For a private chat between you and the bot, the chat id is the same number as your user id.

## 2. Install and set three settings

```
pip install "sextant-ai[telegram]"
```

Set these where your shell (and anything that starts your agents) will see them:

| Setting | Value |
| --- | --- |
| `ATLAS_TELEGRAM_BOT_TOKEN` | the token from BotFather |
| `ATLAS_TELEGRAM_ALLOWED_USERS` | your numeric user id (several ids: separate them with commas) |
| `ATLAS_TELEGRAM_CHAT_ID` | the chat agents send to: your user id for a private chat |

macOS and Linux: `export ATLAS_TELEGRAM_ALLOWED_USERS=<your id>` and so on. Windows PowerShell:
`$env:ATLAS_TELEGRAM_ALLOWED_USERS = '<your id>'`.

The allowlist is not optional. The bot refuses to start without it, and with it the bot answers
nobody else: a stranger who finds your bot's name gets `Unauthorized.` and nothing is stored.

## 3. Run the bot

```
sextant-telegram-bot
```

It uses long polling: no open port, no webhook, nothing to forward on your router. It answers while
this process runs on a machine that is on. Run one bot process per token (Telegram hands each
message to one poller only).

## 4. Search your notes from the phone

Send the bot `/help` for the full list. The ones you will use first:

- `/search <words>` searches your notes.
- `/remember <text>` saves a fact.
- `/tickets` lists open tickets; `/ticket <project> <title>` opens one.
- A plain message goes to the Brain service's chat model when `ATLAS_BRAIN_URL` is set. Without it,
  plain messages are ignored (replies to agents are still routed, see below).

## 5. Let an agent or a job send you a line

Anything that can run a command can send, without the bot's help:

```
sextant telegram send "suite green, 412 passed" --sender looper-43 --project sextant
```

`--sender` is required: it is the name the message is signed with and the inbox your reply goes to.
An agent started by Claude Code can leave it out (its session id is used); set `ATLAS_SESSION_NAME`
to give a session a name you can read. The message arrives like this:

```
suite green, 412 passed

from looper-43 on my-laptop | sextant
Reply to this message to answer looper-43.
```

From Python: `from atlas_plus.telegram import outbound; outbound.send("...", sender="looper-43")`.

**Reply to that message in Telegram** (long-press, Reply) and your text is left for `looper-43` as a
note on the claims board, with the original line attached so the agent knows what you answered. The
bot tells you in one line where it went and whether that sender is still there:

```
Left for looper-43 as note N-4f2a91c0. looper-43 is alive (it holds a live claim on the claims
board); it reads the note when it next checks its notes.
```

The agent reads it with `sextant claims notes -s looper-43` (or the MCP tool `claims_who_tool`), and
you are told in the chat when it acknowledges the note. If the sender has ended, the bot says so and
names the other doors (`/steward`, `/claude`, a plain message), and the note stays on the board in
case that name comes back. A reply to a message that no agent sent behaves as it always did.

A job that is finished should say so with its last line, so a later reply is told plainly:
`sextant telegram send "done, report in reports/x.md" --sender nightly --final`.

## 6. Be asked a question by an agent

This is the call a blocked agent makes:

```
sextant ask "Fold the lane now, or wait for the suite?" --choice "fold now" --choice wait --sender looper-43
```

You get the question with one button per choice. Tap a button, or reply to the message in your own
words. The command blocks until then and prints your answer alone on standard output, word for word:

```
wait
```

- No answer within the timeout (`--timeout <minutes>`, 30 unless set) is exit code 4. The question
  is not deleted: it stays in `/waiting` as unanswered, and if you answer it later your answer is
  left for the asker as a note.
- `--json` prints the whole result: the answer, who gave it, when, how (reply, button or command),
  and which question it answers.
- From an MCP client the tool is `telegram_ask_tool`. A tool call cannot sit for half an hour, so it
  waits up to 50 seconds and returns `status: "waiting"` with the question id; calling it again with
  that id keeps waiting on the same question. Nothing is sent twice.
- From Python: `from atlas_plus.telegram import ask; res = ask.ask("...", sender="looper-43", choices=["yes", "no"])`.

The bot must be running for an answer to arrive: it is the process that hears your reply.

**An answer is an answer to that one question.** It is returned verbatim with who, when and which
question, and it approves nothing beyond what the question said. If the question was "is the cover
image fine?", a "yes" does not release anything. Actions that have their own gate (a deploy, a
release, a push, a purchase) keep that gate.

## 7. See who waits on you, and write to a session by name

| In the chat | What it does |
| --- | --- |
| `/waiting` | Every open question, oldest first, each as its own message. Reply to one to answer it. |
| `/answer <id> <text>` | Answer a question by its id instead of replying. |
| `/dismiss <id>` | Take a question off the list without answering (its asker is told there is no answer). |
| `/agents` | Who is live: sessions that hold a claim, senders seen recently, and who waits on you. Below that, the Brain's own agents when Brain is set up. |
| `/to <name> <text>` | Leave a note for a named session. Names with spaces work; a short unique part of the name is enough. |
| `/steward <text>` | Leave a note for the session you registered as the steward: `sextant telegram set steward "<session name>"`. |
| `/mute <project> [all]`, `/unmute <project>` | Hold one project's info lines. Questions and alerts still come unless you add `all`. |
| `/quiet 22:00-07:00`, `/quiet off` | Quiet hours, off unless you set them: info lines are not sent, a question arrives without a sound, an alert still rings. |

The same from a terminal: `sextant telegram waiting`, `agents`, `log` (every message that was
routed to an agent: who, when, to whom), `show` (the rules in force), `mute`, `set`.

If you keep a hand-written board of your sessions (a Markdown file with one `## <session name>`
heading per session and `holds:`, `intent:`, `waiting-on-me:` lines under it), point `/agents` at it
with `sextant telegram set board <path>` or `ATLAS_SESSION_BOARD`. Nobody needs one.

### What "delivered" means

A note to a session is delivered to the claims board. The session reads it when it next looks:
when it calls the claims tools (`now_state_tool` and `claims_who_tool` return the notes waiting for
it), when it runs `sextant claims notes`, or on its loop's next tick. **Nothing can interrupt a session that is in the middle of a turn**, and this
feature does not pretend to: for an interactive session that is busy or idle at a prompt, the note
waits. The one path that does not wait is a question: its asker is blocked on it and reads your
answer within seconds.

## 8. Rules every message passes

Every sender goes through one call, so these hold for all of them:

- **A sender name is required**, with a kind (`info`, `needs-you`, `alert`, `test`) and an optional
  project tag.
- **Redaction.** Text is checked before it is sent and before it is stored; anything shaped like a
  token, a key or a password is replaced with `[REDACTED...]`. The bot applies the same check to
  every line it writes back, so it does not echo a secret you typed.
- **Flood limit.** 20 messages per sender per 10 minutes (`ATLAS_TELEGRAM_RATE_MAX`,
  `ATLAS_TELEGRAM_RATE_WINDOW_S`); questions and alerts have their own allowance, so a chatty loop
  cannot crowd out its own call for help.
- **No repeats.** The same text from the same sender within 5 minutes is one message
  (`ATLAS_TELEGRAM_DEDUPE_S`).
- **Mute and quiet hours** as above. A line held by a rule is reported to its sender (exit code 3
  from `sextant telegram send`), never dropped silently.

## 9. What this is, as a security surface

You are giving yourself a remote way to talk to your agents, so be clear about what it can do.

- **Who can use it:** only the user ids in `ATLAS_TELEGRAM_ALLOWED_USERS`. Every command, every
  reply and every button tap is checked. An empty allowlist means nobody.
- **What a reply can do:** deliver text to an agent. It never runs a shell command, starts a job,
  or approves a deploy, a release, a push or a spend by itself. What an agent does with your text is
  governed by that agent's own permissions, exactly as if you had typed it in its terminal. Agents
  are told to treat a note as information, not as an order.
- **What is recorded:** every routed message (who, when, to whom) in `sextant telegram log`. The
  store is one SQLite file under your state folder (`telegram/routing.sqlite`) and holds text only.
- **What it does not protect against:** code already running as you on your own machine can read
  and write that file. The allowlist guards the remote door, not local code.
- **Telegram itself:** not end to end encrypted, as said at the top. If someone takes over your
  Telegram account they can do what you can do here: turn on Telegram's two-step verification.
- **Commands that already existed** keep their own behaviour: `/claude <text>` queues a task that
  runs the Claude Code command line (`claude --print`) under the login that command line already
  has. A subscription login is enough; Sextant sets no API key for it and needs none.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `ATLAS_TELEGRAM_BOT_TOKEN` | -- | The bot's token. |
| `ATLAS_TELEGRAM_ALLOWED_USERS` | -- | Who may use the bot. Empty means nobody. |
| `ATLAS_TELEGRAM_CHAT_ID` | -- | The chat agents and jobs send to. No fallback to the allowlist: a guess could deliver to the wrong chat. |
| `ATLAS_TELEGRAM_RATE_MAX` / `ATLAS_TELEGRAM_RATE_WINDOW_S` | `20` / `600` | The flood limit per sender. |
| `ATLAS_TELEGRAM_DEDUPE_S` | `300` | The window in which a repeated text is one message. |
| `ATLAS_TELEGRAM_ROUTING_DB` | `<state dir>/telegram/routing.sqlite` | The store (an absolute path). The bot and every sender must resolve the same file. |
| `ATLAS_TELEGRAM_API_BASE` | `https://api.telegram.org` | Another Bot API server (a self-hosted one, or a test double). |
| `ATLAS_SESSION_BOARD` | -- | A Markdown board of sessions for `/agents` (optional). |
| `ATLAS_SESSION_NAME` | -- | The name this terminal sends and claims under when `--sender` is not given. |

## When something does not work

- `NOT sent: Telegram is not configured`: one of the token and the chat id is not set in the shell
  that ran the command. `sextant telegram show` says which.
- The message arrives but a reply goes to the chat model: the reply was sent as a new message, not
  as a reply. Long-press the agent's message and choose Reply.
- `sextant ask` never returns an answer: the bot is not running, or a second bot process with the
  same token is taking the updates.
- `Telegram answered 403`: you have not pressed Start in the chat with your bot.
