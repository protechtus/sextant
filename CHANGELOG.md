# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Version numbers follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

**Note on version numbering:** The package version is `0.1.0`; its first PyPI release
follows the `v0.1.0` tag.
The milestone labels `0.2` through `0.17` below are *internal development milestones*
(sprint arcs, labelled v0.2-D, v0.3-A ... v0.17-CZ, etc.) used to track incremental
progress during continuous development. They are not published package releases. This
history is condensed from the maintainers' per-sprint log, which is not part of the
public tree.

---

## [Unreleased]

## [0.1.2] - 2026-11-30

In short, since 0.1.1: Sextant says Sextant. Every command has a `sextant-*` name and every setting can be spelled `SEXTANT_<NAME>`; the `atlas-*` names and the `ATLAS_` settings keep working, and the folders keep their names. New: a claims board for sessions that work side by side (`sextant claims`, five MCP tools); a backup helper that shows where an install keeps your things and prints steps for eleven backup and sync routes (`sextant backup where`); Telegram both ways (`sextant telegram send`, `sextant ask`, one MCP tool); a Brain tab in the dashboard. The server lists 36 tools (0.1.1: 30). Data-loss fixes for notes that Windows Notepad saved as "Unicode" (UTF-16): every reader shows such a note as text, search finds it, and a writer either rewrites it correctly or refuses and leaves its bytes alone. Every server the product starts has limits on unfinished requests, open connections and stalled bodies, and a program Sextant starts gets an allowlisted environment. No change to the note format; upgrade with `pip install -U sextant-ai`. The first search after the upgrade checks every note against the new parser once (about half a minute at 20,000 notes, announced from 2,000 notes up).

If you have your own tooling around Sextant, these changed:

- The context banner text, the ntfy titles, the dashboard's task export file name and the outbound User-Agent strings say Sextant: a filter that matched the old text needs the new one.
- A tool call that fails is flagged as an error on the MCP wire (the `error` text is where it was): a client or script that treated every answer as a success now sees the flag.
- A program a task starts no longer inherits every environment variable (docs/CONFIGURATION.md, "What a program Sextant starts can see").
- `sextant setup` writes `SEXTANT_` names into a client registration when the environment uses them, and such a registration needs 0.1.2 or newer (0.1.1 and older read only `ATLAS_` names). With no `SEXTANT_` setting it writes what it wrote before.
- `sextant upgrade` exits 0 where it exited 2. `sextant components` prints one block per component below 120 columns.
- Sync: a hub that could not be used is reported as "sync stopped:" where it said "sync refused:" (the exit codes did not move), and the hub answers 408 to an upload that stalls for `ATLAS_SYNC_BODY_TIMEOUT` seconds.
- The MCP server in HTTP mode, the Brain and the dashboard answer 503 past 64 open connections and 408 to a request body that stalls for a minute, and close a connection whose request head is not finished in 30 seconds (three settings in docs/CONFIGURATION.md raise them).
- A note saved as UTF-16 that an MCP write touches is written back as UTF-8 (the version copy keeps the original bytes). If you confirmed a UTF-16 note through the MCP tool with 0.1.1 or older, check that note: the version copy beside it holds the text.
- A session that uses the hooks sees a "Claims board" section at its start once a board exists. `sextant ask` and `sextant telegram send` need a sender name outside an agent's shell.

### Added

- Backup helper, round 2 (MN104 3.1 to 3.10, AG151): the git route creates the branch it names (`git init -b main`) and works with no git settings at all; every restore text and the `sextant backup where` footer end with how to put the checked restore back in use (copy into this install's folders, or point the settings at it and run `sextant setup` again); `sextant-db-backup snapshot` with no task database yet says there is nothing to snapshot and exits 0 (an explicit missing `--source` is still an error), and `--for` leaves the snapshot step out on such an install; `--for usb` (also `drive`) is a plain copy route; every robocopy route says exit code 1 is success; the activity log has one rule (LOG: left out of every route); `sextant backup` with no command lists its commands and starts with `where`.
- `sextant backup where` (also `sextant-backup where`) prints every place this install keeps your things: the notes folder, the versions folder, the state folder split into what holds data and what is rebuilt by itself, the client configs outside both (their paths, never their contents), each with its size, what losing it costs and whether it is safe to copy while Sextant runs. It ends with what a complete backup is and how to check a restore with `sextant verify`; `--json` gives the same facts. `--for <service>` prints steps with your paths for OneDrive, Google Drive, Dropbox, iCloud Drive, Syncthing, File History, Time Machine, rclone, restic and a private git repository, each marked with what was tried and what is UNVERIFIED; docs/HOWTO-backup-guide.md is rendered from the same source. It reads and prints: it creates nothing and runs no other program (SEX-072, AG151).
- The claims board shows up where a session starts (SEX-066). When a board exists, the session-start hook prints up to three claims that other sessions hold, the notes that wait for this session, and the name this session has on the board; another session's words are quoted as information, never as orders. It also renews the session's own claims, and the per-prompt hook renews them on every turn, so a session that is still working keeps what it holds and a session that died lets go after its lease. An install that never used the board prints nothing new and gets no new file.
- The dashboard has a Brain tab (SEX-067): a live view of the Brain service. It shows whether the worker is alive (its lease heartbeat), a 24 hour dial of the scheduled jobs, the jobs of the last 48 hours, what waits for the owner, and health. It reads the job store read-only and shows real data only. A dashboard that is already running shows the tab after its next restart.
- Telegram, both ways. An agent or a headless job sends a line as a named sender (`sextant telegram send`, `atlas_plus.telegram.outbound.send`); a reply to that line in Telegram is left in that sender's inbox as a note on the claims board, with the original line for context, and the bot says where it went and whether the sender is still there. A blocked agent asks one question and waits for the answer: `sextant ask` (exit code 4 when nobody answers in time), `atlas_plus.telegram.ask.ask`, and the MCP tool `telegram_ask_tool`; choices are shown as buttons, the answer comes back word for word with who gave it and when, and a question nobody answered stays listed. New bot commands `/waiting`, `/answer`, `/dismiss`, `/to <name>`, `/steward`, `/mute`, `/unmute`, `/quiet`; `/agents` now leads with the live sessions. Every outbound message passes one call with a required sender, a kind, redaction, a flood limit, a duplicate check, a per-project mute and quiet hours (off unless set). A reply delivers text only: it never runs a command or approves anything by itself, every routed message is logged (`sextant telegram log`), and every path checks the allowlist. New settings `ATLAS_TELEGRAM_CHAT_ID`, `ATLAS_TELEGRAM_RATE_MAX`, `ATLAS_TELEGRAM_RATE_WINDOW_S`, `ATLAS_TELEGRAM_DEDUPE_S`, `ATLAS_TELEGRAM_ROUTING_DB`, `ATLAS_TELEGRAM_API_BASE`, `ATLAS_SESSION_BOARD`. The MCP server lists 36 tools (35 before); a running bot and a running server show the new parts after a restart. Guide: `docs/HOWTO-telegram.md`.
- A claims board for sessions that work side by side: `sextant claims` (also `sextant-claims`) and five MCP tools (`claims_claim_tool`, `claims_renew_tool`, `claims_release_tool`, `claims_who_tool`, `claims_note_tool`). A session says which files or which lane it holds before it edits, any other session can ask who holds a file, and sessions can leave each other a note that the reader acknowledges. A claim is a lease, not a lock: it blocks nothing and drops after an hour without a heartbeat (`ATLAS_CLAIMS_LEASE_S`). `now_state_tool` now returns the open work its instructions promised (live claims, notes for the caller, open tickets) beside the clock; `work=false` gives the clock alone. New settings `ATLAS_CLAIMS_DB`, `ATLAS_CLAIMS_LEASE_S`, `ATLAS_SESSION_NAME`. The MCP server lists 35 tools (30 before); a running server and its clients show the new ones after a restart.
- Every setting can be spelled `SEXTANT_<NAME>` as well as `ATLAS_<NAME>` (SEX-043, AG132). The package
  adopts the new spelling once, at import, so every command, hook, the MCP server and every child process
  sees it. An install that sets only `ATLAS_*` behaves exactly as before: no new output, no new file. When
  both spellings of one setting are set and differ, the `ATLAS_` value is used and one warning line on
  stderr names both (never their values): `sextant setup` writes the `ATLAS_` spelling into client settings
  and hook lines, and an upgrade must never re-point a registration that already works. Setup keeps writing
  that spelling, so every released version keeps reading it. `SEXTANT_PROOF_*` (the benchmark harness) is
  left alone. Before, a `SEXTANT_` spelling was ignored, with a warning for the two path variables only.
  The state folder (`~/.atlas`) and the corpus folder `_atlas` keep their names: a new default would
  hide the state from an older version sharing the same home. Upgrade receipt: 0.1.1 from PyPI, lived in, then this code installed
  over it: search, setup and verify print the same bytes.
- A new CI job, `reader`, walks the README's Quickstart as a literal reader on macOS, Linux and Windows
  (SEX-054, AG129): `scripts/readme_walk.py` runs the fenced commands in order in a temporary home with a
  fresh venv, the package installed from the checkout (the clone line copies it: the one substitution, said
  in the output). It skips what the README marks optional, the other system's blocks and client programs,
  each with its reason, and fails, naming the README line, on a non-zero exit, a traceback or a missing
  program. No lane could run macOS by hand; this job does on every push. Walked green on Windows (8 of the
  30 extracted lines run there); the macOS and Linux walks are proven by CI only.

### Changed

- The README's first screen, from a first read on a second machine: the install block begins with `mkdir sextant-install` and `cd sextant-install` (nothing said where `.venv` would land); the `sextant init` line and a note under Quickstart say where the corpus and the state go (`.memory` and `.atlas` in the home folder, not in the install folder) and how to move them; the setup note says that setup prints one numbered section per client, which one is yours, and that `sextant setup --client <name>` prints only that part; "Who this is for" no longer asks for a clone the install does not need; the session-hooks bullet is short sentences in place of one of about 150 words; a Quick facts line says that settings are `ATLAS_<NAME>` in every released version and may also be spelled `SEXTANT_<NAME>` on main; the Docker paragraph says the compose file reads its two names exactly as written; "Was it measured?" stands below the install block and says what was measured (`tests/test_sweep43_frontdoor.py`).
- README, from a first-time installer's walk of the new front door: the first line of the install block was `py -3.12 -m venv .venv`, which fails on a Windows machine without Python 3.12 (the lines after it then ran against the system Python): it is `py -3 -m venv .venv` now, as in the clone block, with "stop at a failed line" beside it. A note under Quick facts says the page describes `main` and what the 0.1.1 release does not have yet (the claims board and its five tools; 20 of the `sextant-*` command names, which 0.1.1 has under their `atlas-*` names). "Hybrid search" says keyword search works out of the box and the semantic half needs a local embedding model. The comparison paragraph no longer calls Mem0, Zep and Letta hosted-only: each has an open-source core and a hosted service. The upgrade line for a copy installed from git said "every build is 0.1.0": it names no version number.
- The MCP server's `/health` answer names the product: `{"status":"ok","service":"atlas-mcp","product":"sextant"}`. The two older pairs are unchanged, so a monitor that matches the old text keeps working.
- README: the first screen says what Sextant is and who it is for before the install block, points at the "Measured" section and the benchmark write-up, and shows the latest release through a PyPI badge; the install block is seven short lines, and what each line's long comment said (other shells, the activation stop, Git, WSL, the newest build between releases) is a notes list under Quickstart, every sentence kept.
- `sextant commands` lists the `sextant-*` commands, one line each with what it does (SEX-043, lane AG133).
  The module each command starts and the 36 older `atlas-*` names moved behind `sextant commands --all`;
  `--json` is unchanged, every name and target. A first-timer saw the word "atlas" 110 times on that screen
  and read the module paths as the commands to type; the default view now shows it 0 times.
  `sextant backup` is a subcommand (the same as `sextant-backup`): it answered "No such command" on 0.1.0,
  0.1.1 and the head. The README's install blocks end with `sextant verify`, so the reader job in CI runs the
  round trip on three systems.
- A program Sextant starts that it does not ship now gets an environment built from an allowlist, not the
  parent's whole environment (SEX-060, lane AG127; lessons LES-079 and LES-053). That is git, rclone, docker,
  PowerShell, your editor, the `claude`, `codex` and `opencode` CLIs and the workspace's own scripts (the research
  runners, the intake validator). Each gets the path and system names, home, temp, locale, proxy and certificate
  settings, the machine and session names, the cache locations (`PIP_CACHE_DIR`, `UV_CACHE_DIR`, `HF_HOME`,
  `PLAYWRIGHT_BROWSERS_PATH`) and its OWN variables: `GIT_*`, `SSH_*`, `GCM_*` for git; `RCLONE_*` for rclone,
  its config and crypt password names included; `DOCKER_*`, `COMPOSE_*`; `EDITOR`, `VISUAL`; for a model CLI its
  own prefixes, its unprefixed switches (`DISABLE_TELEMETRY` and the like) and, only when the CLI is switched to
  Bedrock or Vertex, that cloud's sign-in names. A model CLI and the research runners also get this package's
  settings, because they start it again, but never a setting whose name holds TOKEN, KEY, SECRET, PASS,
  CREDENTIAL, AUTH or COOKIE, under either the `ATLAS_` or the `SEXTANT_` spelling. Before, a fake `claude`
  started by the Brain saw the MCP token, the Telegram bot token, the dashboard key and the sync device token.
  What changes for you: a task the Brain hands to a model CLI can no longer read those from its environment; a
  third-party variable that is not on the list (a cloud key, `GH_TOKEN`) no longer reaches such a child either.
  If a task of yours needs one, give it to the CLI itself (for Claude Code: the `env` block of its settings
  file); docs/CONFIGURATION.md, "What a program Sextant starts can see", has the details. A cloud switch set to
  `0`, `false`, `no` or `off` selects no cloud (lane MN98: `CLAUDE_CODE_USE_BEDROCK=0` passed every `AWS_*` name).
  Programs that ARE this package (`python -m atlas_plus...`, the hooks, the MCP server) keep the whole
  environment. Guardrail G15 has an environment layer; `tests/test_sex060.py` drives every caller with a fake
  program of that name and the real PowerShell.
- Every command has a `sextant-*` name (SEX-043, AG130; the owner: "wish it said sextant everywhere").
  Nineteen commands existed only under their older `atlas-*` name: `sextant-review-memory`, `sextant-prime`,
  `sextant-pre-compact`, `sextant-temporal`, `sextant-db-backup`, `sextant-tickets`, `sextant-suggest-facts`,
  `sextant-contradiction-check`, `sextant-reflexion-loop`, `sextant-weekly-synthesis`, `sextant-rederive`,
  `sextant-narrative`, `sextant-sprint-summary`, `sextant-brain-chat`, `sextant-brain-worker`,
  `sextant-telegram-bot`, `sextant-job-poller`, `sextant-ntfy-listener` and `sextant-summarize-session` are
  new. EVERY `atlas-*` name keeps working (a test pins the list: removing one fails), so nothing typed,
  scheduled or written into a client's settings by an earlier version changes. Usage lines print the name
  that was typed (`sextant-session-start --help` said `Usage: atlas-session-start`; `sextant context --help`
  said `atlas-prime`); `sextant doctor`'s three hints, the curation report's fourteen command lines and
  `sextant reset`'s plan name the `sextant` form on a `sextant` install; `sextant commands` lists the
  `sextant-*` names first and the others as "older atlas-* names, still working". A hint follows how the
  command was typed, never which files sit beside the interpreter.
- What a user reads says Sextant (SEX-043, AG131; lesson LES-099, guardrail G25). The context blocks are
  `=== SEXTANT SESSION CONTEXT ===`, `=== SEXTANT CONTEXT: <task> ===` and `=== END SEXTANT CONTEXT ===` (a
  note or transcript that holds the old ATLAS banner of 0.1.0 and 0.1.1, or the new one, is still defused
  when it is primed). The curation report's heading, the dream and weekly-synthesis headings, the hook error
  prefixes, nine help descriptions, seven MCP tool descriptions (their examples say `my-project`), the
  refused-write and auto-commit messages, the ntfy titles, the Brain and Telegram texts and the docs' prose
  say Sextant; the docs teach the `sextant-*` or `sextant <sub>` form of every command. The task export is
  `sextant-tasks.csv` (dashboard, Brain API) and `sextant-tasks-<date>.<fmt>` (Telegram); the outbound
  User-Agents are `Sextant-Research-Agent/1.0`, `Sextant-LinkChecker/1.0` and `Sextant-Inbox/1.0`. A filter of
  your own that matched the old banner, file name, ntfy title or user agent needs the new text.
  Unchanged on purpose, because your own setup may hold them: `ATLAS_*` variables (now with a `SEXTANT_*`
  spelling beside them), `~/.atlas`, `_atlas`, the import name `atlas_plus`, every `atlas-*` command, the
  logger names `atlas.*`, the `X-Atlas-*` headers, `"service": "atlas-mcp"`, `atlas://memory/`,
  `source="atlas"`, the `atlas-theme` storage key and the `Atlas-*` scheduled task names.
- A command typed under its older name says Sextant too (MN97, the upgrade walk on a lived-in 0.1.0
  install): `atlas-backup --help`, `atlas-doctor --help`, `atlas-dream --help`, `atlas-brain --help`,
  `atlas-memory-mcp --help`, `atlas-web-ui --help` and `python -m atlas_plus.mcp.memory_server.server --help`
  (the command setup wrote into client settings) named the product "Atlas" on the public install, because
  the name was taken from the typed command alone. The installed package decides now.

### Fixed

- The backup helper prints commands that work from any folder, and tells a default install the `SEXTANT_` names (a real install's walk, laptop round 7; SEX-072). On an install that is not on PATH, `sextant backup where`, its `--for <service>` steps and the reasons in `--json` named each command relative to the folder the user stood in (`.\sextant-install\.venv\Scripts\sextant.exe verify`): the steps are followed later and a restore is checked in a new folder, where that path leads nowhere. They carry the full path now; an install on PATH still reads `sextant verify`. A console script named with its subcommand (`sextant-backup now`, `sextant-db-backup snapshot`) was always printed bare, in every message, even when the shell could not find it: it gets the same form as the other commands. With no setting typed, the restore lines said `ATLAS_MEMORY_ROOT` and `ATLAS_STATE_DIR`; they say `SEXTANT_MEMORY_ROOT` and `SEXTANT_STATE_DIR`, and so does docs/HOWTO-backup-guide.md. Whoever typed an `ATLAS_` setting keeps reading that spelling, and both are read. tests/test_rel012_backup.py (17; 11 fail before).
- A refused write changes nothing in the corpus (AG150, laptop round 6): `memory_remember` (both versions), `memory_confirm` and a ticket status change each made their version copy BEFORE they checked that the file could be rewritten, so a refusal left a copy under `versions/` and the refused answer named it. Each writer now reads and refuses first; an accepted write keeps its copy.
- A refusal to rewrite a note or a ticket says what the file is saved as, that nothing was written, and how to save it as UTF-8 in Notepad, in place of "is not UTF-8 (byte 25)"; a UTF-16 note without a byte-order mark gets one message whether or not it holds an accented letter (AG150, MN103 F6). doctor's line for a note in an older Windows encoding says what is true: search finds its plain letters, every other letter shows as a replacement symbol, writes are refused (MN103 F5). `memory_read_tool` returns one kind of line end for every note (it returned Windows line ends for a UTF-16 note without a mark). One hand-added line under the last entry of an anti-memory file no longer empties `memory_anti_list_tool`: the list keeps every entry it can read and names the line it skipped (MN103 F11).
- The MCP server in HTTP mode, the Brain, the dashboard and the two capture proxies held a connection that sent half a request line, or one byte of a second request on a kept-alive connection, for good, and served request 201 while 200 idle sockets were held. They now share the hub's two limits (one module, `atlas_plus._serve_limits`): every request head has a deadline (ATLAS_HTTP_HEADER_TIMEOUT, SEXTANT_ spelling too, default 30 s; one warning line names the server), open connections are capped (ATLAS_HTTP_MAX_CONNECTIONS, default 64; past it, 503), and a request body that stops midway gets 408 (ATLAS_HTTP_BODY_TIMEOUT, default 60 s between pieces), so stalled bodies cannot fill the cap. The hub keeps its own settings (SEX-053, AG152).
- Two writers no longer save a note they read with replacement characters (AG153, SEX-053, G29). The research quality gate rewrote its report after a lenient read, so a report saved in another code page lost every accented letter; it now reads the report strictly, and a report that is not UTF-8 is left byte for byte and named in a warning. The Telegram job poller's Brain result append reads the ticket the strict way the ticket store reads it, writes it atomically and keeps the ticket's own line ends. The research report readers (similar reports, cross references) read a UTF-16 note as text, and the quality gate warning names the setting in the spelling the user typed.
- Twenty six more note readers read a UTF-16 note (Notepad's "Unicode") as its text, not as replacement characters (AG153, SEX-053, G26, G27): the session start hook (the last session, the house rules, the Brain's advice), the review commands `age-stats`, `decisions`, `convergence` and `research-index`, the Brain console's research index, quality and queue commands, the Brain's daily quality pass, the Telegram `/decisions`, `/research_index` and `/research_quality` replies, and the memory agent's scans. The daily quality pass no longer stops at a report that is not UTF-8: it skips that report with a warning and scores the rest. The dashboard's save of an unedited UTF-16 note says "no change" and leaves the file as it was.
- More messages name a setting in the spelling the user typed (AG153, SEX-043, G28): the Telegram bot's missing token and missing allowlist messages (and the export lines they print), the Brain console's approve, save, digest and plan hints, the price table warning and the scheduler's catch-up line. A user who set SEXTANT_TELEGRAM_ALLOWED_USERS is told to set SEXTANT_TELEGRAM_BOT_TOKEN.
- `sextant ask` and `sextant telegram send` in a terminal with no session name end on a line that names the option, the setting in the spelling you typed, and a command to run (it named no command, and four CI jobs said so). The test suite no longer inherits the session id an agent harness sets, so a local run takes the same branch a person's own terminal takes (LES-107).
- Every command the claims board prints runs when pasted (AG149, MN103 F7 to F10, F12): `claims notes` prints the real note id in its `ack` command; a refusal and a held `check` print an example question for `note` and a whole `claim <paths> --shared -s <you>` command; `note` and `ack` say that the sender sees the read with `notes --sent`; claiming a path you hold again with a new intent says the old intent stays; an empty intent reads "no intent given" in `claim` as it does in `check`.
- The `claims_claim_tool` description gives the CLI help's meaning of a lane, the lease and a heartbeat, and names the `cwd` key beside `folder`; `claims_note_tool` says the sender sees a read with `notes --sent` (AG149).
- Sync messages say what happened in words ("the connection was refused", "it closed the connection") in place of the library's names ("(ConnectError)", "(ReadTimeout)"), which go to the log; a hub that could not be used is "sync stopped:", and "sync refused:" is kept for a hub that said no; a hub that stops in the middle of its answer gets a next step that can help; a push the hub cannot apply no longer shows a class name. Exit codes are unchanged (AG149, MN103 F4).
- The hub's log line at its connection cap names `ATLAS_SYNC_MAX_CONNECTIONS` (in the spelling set) and its value, at most once a minute with a count of the connections turned away in between; the server's 503 is unchanged (AG149, MN103 F2).
- docs/HOWTO-sync.md names the exit codes `sextant-sync sync` really gives: 2 when the run could not start (the hub is not reachable, is busy, does not answer, or stops in the middle of its first answer; the line begins "sync refused:" and nothing is changed), 1 when a transfer failed after the run began. It said 1 for both, so a script that checked for 1 took a dead hub for success (`tests/test_mn103.py` drives the command and compares the number with the doc).
- `sextant sync` against a hub that is at its connection cap says so: the hub "is busy (HTTP 503)", that nothing was changed, and the next command, with the setting that sets the cap in the spelling the user typed. It printed "HTTP 503: Service Unavailable" (`tests/test_ag148_client.py`).
- Sync hub: open connections are capped (ATLAS_SYNC_MAX_CONNECTIONS, SEXTANT_ spelling too, default 64); a connection past the cap gets 503 and is closed, so nobody who can reach the port can hold sockets until the hub runs out of them (SEX-053, AG148).
- Sync hub: a connection that sent half a request line, or one byte of a second request on a kept-alive connection, was held open for good with nothing in the log. Every request head now has a deadline (ATLAS_SYNC_HEADER_TIMEOUT, SEXTANT_ spelling too, default 30 s); when it runs out the hub closes the connection and logs one warning line. A slow client that finishes its head in time is not cut off (SEX-053, AG148).
- `sextant sync` tells a hub that stopped sending in the middle of its answer from one that never answered ("stopped sending in the middle of its answer: nothing more came for N s ... nothing from it was written"), and both messages now name the next command and the timeout setting in the spelling the user typed. Claiming the same paths again on the claims board renews the session's own claim and says so, where it used to add a silent second claim; a wider claim beside your own is added and the older one named (the answer adds `already_yours` and `renewed_existing`). The next-step commands that `sextant claims` prints carry the `-s` name you passed (the printed `note` and `ack` commands failed without it); `check` beside another session's share says that you hold no claim on the path; `renew` says when each claim ends. Eleven more messages name a setting in the spelling the user typed (the autonomous-write gates, backup, verify, intake, the local-only refusal) (`tests/test_ag147.py`).
- `sextant doctor` no longer says that a UTF-16 note saved without a byte-order mark "cannot be read" when the note holds a letter outside ASCII (for example an accented letter): search reads such a note, and doctor now files it under the line that says so ("Search reads them, but writes to them are refused"). Only a note in another encoding keeps the "cannot read" line. A test writes one note per encoding and compares doctor's line with what the reader does (`tests/test_mn102.py`). Found by a first-time install of the new head, which also corrected three README sentences (`sextant commands --all` is what lists the older names; the compose file reads every setting by its `ATLAS_` name; registering again needs no clone) and the Brain line of `sextant commands`, which printed a port that a setting can change.
- A note or ticket that is not UTF-8 (for example saved as Windows-1252) is no longer damaged by a rewrite: resetting a note's decay clock, changing a ticket's status or fields, adding an anti-memory entry and the session summary's entry in `updates.txt` each read the file with replacement characters and saved that text back, so every accented letter was lost while the command reported success. Each now refuses, names the file, says to re-save it as UTF-8, and leaves the bytes as they were. The weekly draft's archive copy is made byte for byte, and the trims of the activity log and the sync audit log keep the kept lines' bytes. Notes in UTF-16 or UTF-8 with a byte-order mark are rewritten as before (`tests/test_ag146.py`).
- Sync hub: a peer that asked for a download (a file or the manifest) and then stopped reading held the connection and every unsent byte of the answer for good, with nothing in the log. The answer now leaves in pieces under the same idle limit as an upload (ATLAS_SYNC_BODY_TIMEOUT, SEXTANT_ spelling too, default 300 s): when the reader takes nothing for that long, the hub logs one warning line, closes the connection and drops the unsent bytes. A slow reader that keeps moving is not cut off (SEX-053, AG145).
- Search finds the words of a note saved as UTF-16 without a byte-order mark, when the bytes are certainly UTF-16 (one test, `_readahead.utf16_without_bom`, which doctor now uses too). The parse revision is 3, so an index built before heals on its next update. doctor still names such notes, because writes to them are still refused (AG144, SEX-053).
- Sync: the summary says what `denied` counts ("files the hub refused for this device"); the `pair` example prints the port the hub listens on (the sync port setting, else the default) instead of `<port>`; the check-in line for parked conflicts is two short sentences that say which copy is where and the one command to run after (AG144, SEX-053).
- `sextant uninstall` names the setting the way the user spelled it: "with SEXTANT_STATE_DIR pointing at it", "a mistyped SEXTANT_MEMORY_ROOT", the stray-default line and the port line. The same for the workspace-root errors, the init refusal of a state folder that holds other things, and the overview day-two hint (AG144, SEX-043).
- `sextant claims` reads plainly (SEX-066, AG143): times are in minutes, the unit `--lease` takes ("renewed under a minute ago, ends in 60 minutes unless renewed"); each claim shows its folder as the session gave it (the stored match key is unchanged; a board from an older build gains a display column on first use); help explains lease, heartbeat and lane once; `--session` help and the no-session message name the setting in the user's spelling first; a session named by the long id Claude Code gives a shell gets one hint line naming `-s`. The claims tool description explains `globs`, `normalized`, `folder`, `overlap` and `same_lane`.
- doctor no longer calls a UTF-16 note with a byte-order mark (or a UTF-8 note with one) unreadable: it is an information line that says search reads it and the next write saves it as UTF-8, keeping the original. A note that is neither UTF-8 nor UTF-16 keeps a true problem line. memory_confirm, the contradiction mark, the anti flag and the confidence downgrade no longer write replacement characters over such a note (its accented letters were lost); they refuse it as memory_remember does (AG144, SEX-053).
- The five claims tools follow one rule, said in each description (SEX-066, AG143): the board answering no (a refused claim, a held path) is an answer with isError false; a call that names a claim or note that is gone or not yours, or cannot be carried out, is a failure with isError true. A refused claim adds `reason` beside `error` (the same text). `claims_who_tool` with a relative path and no `cwd` is now flagged as the failure it is.
- `sextant claims check` after a shared claim tells each session the truth (SEX-066, AG143). Before, both sessions of an agreed share were told "Held" with exit 3. Now the session that asks reads which claims are its own, which are another session's shared claim (exit 0, go on) and which are another session's exclusive claim (exit 3, stop). `list` marks the asker's own claims "(yours)". `claims_who_tool` adds `shared_with`, `exclusive`, `blocked` and `verdict` to its `check`; `held` and `holders` keep their meaning.
- A tool that fails says so on the MCP wire: 19 failing tool calls (a missing path, an unknown scope, project, persona, skill or ticket, an empty title, a missing key) answered with an `"error"` payload and the error flag unset, so a client that looks at the flag saw a success. The result is flagged now; its text and structured payload are byte for byte what they were, on MCP SDK 1.x and 2.x, so a client that reads the `error` key keeps working. A claim refused because another session holds the path stays an answer, not a failure. `memory_remember` drops a UTF-8 byte-order mark the way `memory_confirm` does and says so in `converted`. The MCP server's and sync's messages name a setting the way the user spelled it and name docs a package install can open. `temporal_build_tool` accepts `source="sextant"` as the same source as `"atlas"`. `sextant upgrade` prints the upgrade line for this install and exits 0 (it began "No such command 'upgrade'." and exited 2 while the docs said it prints the line); typo hints no longer offer redirect-only words.
- Sync hub: a client that stopped sending in the middle of a push or check-in body held a hub request open for good, with nothing in the log, and it did not need a token to do so (the body was read before the token was checked). After `ATLAS_SYNC_BODY_TIMEOUT` seconds (default 300) with no new bytes the hub now answers 408, logs one warning line and writes nothing of that request. It is an idle limit: a slow link that keeps sending is not cut off. Not covered yet: a client that stops READING a download.
- `memory_confirm_tool` on a note with no frontmatter answered ok with a confirmed date, rewrote the file (a UTF-16 note was converted) and recorded nothing: the note was absent from `memory_list_confirmed_tool`. It now refuses with the reason before any write or version copy, and the contradiction mark no longer reports a mark it could not make. Confirm's `source` argument was documented and never stored: it is written as `confirmed_by` and listed beside `source` (which stays the note's writer). When a confirm or a remember rewrites a note in another encoding or with other line ends (UTF-16 or a UTF-8 byte-order mark becomes UTF-8, CRLF becomes LF), the result says so in a `converted` field and names the kept original. `sextant doctor` names notes saved as UTF-16 without a byte-order mark (search cannot find their words; the index still holds them unread: not fixed yet). `sextant verify --skip-remember` ("write nothing") created the state folder on a fresh install: it creates nothing. Sync explains its lines to a first-timer: the manifest hash, "device(s) or peer(s)" for "principal(s)", "last completed sync" for "last sync base", column headers and the meaning of rw and ro in `devices`, how to set the token and the hub address on Windows and on macOS/Linux after `pair`, what "denied" counts, and that an unresolved conflict is why `checkin` reports a difference. A message that names a doc (`docs/HOWTO-sync.md` and others, 14 places) points a package install, which has no docs folder, at the published copy.
- A user whose environment spells settings `SEXTANT_<NAME>` sees that spelling everywhere `sextant setup` prints a setting (the "baked in" line, every registration form and hook line, the HTTP section), in `sextant init`'s relocate hint, in `sextant doctor`, in `sextant components` and in `sextant verify`'s next step; the registration written that way serves (it printed `ATLAS_` names for such a user: 48 mentions of the old name in setup's output, 11 now, all of them module paths). An environment with only `ATLAS_` names, or with no setting at all, prints exactly what it printed before. `python -m atlas_plus.hooks.run --env SEXTANT_<NAME>=...` wins over an inherited `ATLAS_<NAME>` (the inherited one won), and a re-run of `sextant setup --client hooks --out` treats a hook written in either spelling as the same install (it would have kept two Stop hooks). `sextant verify --env SEXTANT_MEMORY_ROOT=...` (or a workspace root) no longer sends a failed run to the home corpus. `sextant components` below 120 columns prints one block per component, so a setting name or a path is never cut in the middle and can be copied.
- The session-end hook no longer destroys an `updates.txt` that Windows Notepad saved as "Unicode"
  (UTF-16 with a byte-order mark) (AG138, sweep 41). It read the file with replacement characters and
  wrote that back with the new entry above the header. It reads the file as text now and writes UTF-8.
- Tickets, inbox items, intake drops, doctor's note scan, the corpus side of `import`, the session
  narrative and the curation passes (tag suggestions, health, decay, reverify, rederive, the reference
  graph, the link check, contradictions, suggested facts, the weekly report and synthesis) read a UTF-16
  note and a note that starts with a UTF-8 byte-order mark as text (AG138). Before: a ticket saved as
  UTF-16 was "not found" and one with a UTF-8 mark had "no frontmatter block"; a dropped file saved as
  UTF-16 lost its `project:` line and stayed unsorted; `reverify` skipped such a note silently.
- `memory_remember` adds a fact to a UTF-16 note; it refused the note as "not UTF-8" and told the user to
  re-save a note that search reads fine (SEX-053). A note that is neither UTF-8 nor marked UTF-16 is still
  refused and left untouched.
- `sextant doctor`'s hints for a corpus without identity files name the `init` command this install has;
  two of them said `atlas-init` (AG138).
- `memory_confirm` and the contradiction, stale-confirmation and rejection marks no longer destroy a note
  that Windows Notepad saved as "Unicode" (UTF-16 with a byte-order mark) (AG137, sweep 41). Each read the
  note with replacement characters and wrote that back: the mark and every non-ASCII letter were lost, and
  the call reported success. They read the note the way the index does now and write it back as UTF-8; the
  version copy made before the write holds the original bytes.
- `memory_confirm` on a note that starts with a UTF-8 byte-order mark (what Windows PowerShell 5.1 writes)
  reported success and wrote nothing, because the mark hid the frontmatter; the same mark hid a note's
  frontmatter from `memory_frontmatter`, the list tools, skills, personas and decisions. Fixed (AG137).
- The MCP tools that read a note (`memory_read`, `memory_frontmatter`, `memory_list`,
  `memory_list_confirmed`, the decision, skill, persona and rejection tools, the embedder), the prime hook
  and the identity lookup return the text of a UTF-16 note; they returned replacement characters (AG137).
  Not yet: the identity block of the session-start context still asks you to re-save a UTF-16
  `identity/user.md` as UTF-8.
- If you ran 0.1.1 or older and an agent confirmed or marked a note that Notepad saved as "Unicode", that
  note now starts with two replacement characters and its non-ASCII letters are gone. The original is in
  the version copy beside your corpus (`versions/<same path>_<date>_v1.md`): copy it back (MN100).
- `memory_confirm` and `memory_remember` refuse a note saved as UTF-16 WITHOUT a byte-order mark (its
  text holds NUL characters) and leave it untouched; they reported success, turned every CRLF into two
  line ends, and `memory_remember` appended UTF-8 behind the UTF-16 bytes (MN100, sweep 41).
- A tool write to a UTF-16 note saves it as UTF-8 with LF line ends (the text is kept exactly).
- A sync that stops because the network dropped or a request timed out no longer tells you to start a
  hub that is running (MN99, sweep 41). The line says to check that the hub is running and that this
  machine can reach it; a timeout says `did not answer within N s`, that a slow link or a busy hub is
  the cause, and that `ATLAS_SYNC_TIMEOUT` sets the limit (it applies to one read or write, not to the
  whole run). Walked with a real hub behind a proxy that stalls, drops and slows the connection: six
  kills and drops in both directions left no partial note and no state that claims a missing note, and
  every rerun sent exactly the rest.
- The dashboard reads a note saved as UTF-16 (Notepad's "Unicode") as text (lane AG134; lesson LES-100): the
  note viewer, the session viewer and download, the weekly narrative, the session search and the folder search
  showed it as replacement characters while search and import already read it. They use the reader the index
  uses. Guardrail G26 holds the rule as a baseline: a NEW read of a note that decodes with replacement
  characters fails; 100 older readers (several MCP tools, the prime and session-start hooks, curation and doctor
  passes) are on a reviewed list that only shrinks, and each of them still shows such a note garbled. New tests
  for device sync: a peer's edit of a shared hub file the hub did not change becomes a proposal and the hub's
  copy stays; a file the hub refused is not sent again after a run with a narrower `--share`; a hub that goes
  away between the batches of a 600-file push leaves nothing partial and the resume sends exactly the rest.
- Two fetch paths no longer trust a second answer (lane AG135; ticket SEX-061). Semantic search never follows
  a redirect from the embeddings URL: a 301, 302 or 303 sent the request to whatever address the redirect named
  and its answer was stored as the vector; a redirect is an error now and search stays keyword-only. The inbox
  fetch, the research link checker and the research web search connect to the address the public-address check
  approved: the check resolved the name and the HTTP client resolved it again, so a name that answered public
  first and 127.0.0.1 second reached a loopback service (DNS rebinding). The URL, the Host header and the TLS
  server name stay the name (checked at the fold against a real public HTTPS page). Two limits, said plainly:
  with a proxy configured the proxy resolves the name and the pin does not apply, as before; the pin uses an
  internal hook of the HTTP library, and a test fails first if a new version moves it. Guardrail G1's redirect
  layer scans urllib openers too.
- A backup that stops says so (lane AG136; found by the operator walk MN98; older than 0.1.1). A
  `sextant-backup now` that refuses or stops early (rclone missing, the remote missing or unset, a config
  rclone cannot read, for example an encrypted config whose password did not reach a scheduled task) records
  the failed run before it exits: `sextant-backup status` says FAILED with the reason and keeps the last real
  success, and doctor's Backup line shows the refusal. Before, both kept saying OK with the last good run and
  only the task's exit code told. A config rclone cannot read is reported as that by `verify` and by `now`,
  with rclone's own last line in full (redacted) and a next step that names `RCLONE_CONFIG_PASS` and says not
  to re-create the remote; before, `verify` said the remote did not exist and `now` cut rclone's text right
  before its own advice and said to create a remote. The pre-compact hook takes the session folder from the
  hook payload's `cwd`, as the session-start hook does. The review step accepts an `EDITOR` with arguments
  (`code --wait`, a quoted path with spaces); an editor that cannot start is one line with a next step, not a
  traceback, and the temporary note is always removed.
- A command's usage line names what was typed on every supported Python (lane AG133 and its fold). On Python
  3.14, argparse builds the program name from how the interpreter was started: an installed command on Windows
  printed `usage: python.exe C:\...\Scripts\sextant-doctor [-h]`, a full path, and `sextant dashboard --help`
  printed the interpreter's name; on every Python it said `usage: sextant web`. The shared parser names the
  program from the command typed; a `python -m ...` start keeps argparse's own answer. The import report prints
  CJK file names readably where the output can carry them and keeps `\uXXXX` on a pipe that cannot (a cp437 or
  cp1252 redirect printed `????` otherwise); docs/CONFIGURATION.md says a piped output on Windows needs
  `PYTHONIOENCODING=utf-8`. `sextant review convergence` names this install's re-check command (it said
  `atlas-review-memory contradictions`), and its table has a test for a note type that carries markup.
- The research web search no longer follows a redirect blindly (SEX-060, lane AG127; lesson LES-044). A 302
  to a loopback address was fetched and its body went into the research snippets. Redirects are followed by
  hand now and every hop passes the public-address check the inbox fetch and the link checker use; the check
  has a resolver hook so tests need no hosts file. The MCP round trip's `close()` uses the same no-redirect
  opener as its requests. Guardrail G1 has a redirect layer.
- A search that arrives while another search of the same process is rebuilding the index no longer rebuilds
  it a second time (SEX-056; lesson LES-097). A rebuild clears the index in one step and fills it in the
  next; a search that looked in between saw "no notes", waited for the rebuild to finish and then built
  everything again: the same result, twice the wait (about a minute at 20,000 notes). The "is it empty"
  answer is now read again once the rebuild lock is held, as the format tag beside it already was. Seen as
  one failed macOS job on the 0.1.1 release commit (two forced rebuilds where one was expected); the test
  that showed it by luck now has a companion that forces the order with events
  (`tests/test_sex056.py`). Searches from two separate processes were not affected: the second one resumes
  the first one's build.
- Sync: a federation peer no longer sends its unchanged proposals again, nor puts ones the hub's owner
  already reviewed back into the hub's inbox, after a sync run with a different or narrower `--share` (MN95,
  two devices and a real hub; lesson LES-098). The proposals and refusals the peer remembers keep the paths a
  run could not see, as the anchors already did. No note was lost; a rejected proposal came back for review.
- Sync: when the hub stops answering before it confirmed any file, the progress line says "the hub confirmed
  no file" instead of "stopped before any file was transferred" (MN95: a hub killed mid-request had stored
  113 of 300 notes; the summary line already said "unknown 300"). The resume sends only what is missing.
- Sync: `sextant-sync accept-restore` lists the notes the restore removed on their own: devices KEEP those
  copies (deletes never sync) and report them as deleted remotely, where the message said every device
  would pull them (MN95).
- With numpy installed, the memory server no longer holds one 32 MB buffer per processor core (Q25). numpy is
  an optional accelerator for semantic search, and the OpenBLAS inside its wheel reserves a buffer per logical
  core when it loads. Every MCP client session starts its own server process, so on a 24-core Windows machine
  each session's server held about 840 MB (measured: 845 MB at start, 961 MB after one call of every tool);
  it now holds 103 MB at start and 135 MB after the same calls. numpy is loaded with one BLAS thread, which
  is also faster for the one matrix-vector product a search makes (0.13 ms against 0.29 ms at 3,000 vectors
  of 768). A thread count you set yourself (`OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS`) is left alone, and child
  processes do not inherit the setting. Search answers are unchanged. Running servers keep what they hold
  until they are restarted (close and reopen the client session).
- After the first semantic search the server kept every vector twice, once as a numpy matrix and once as
  Python lists (54.6 MB beside 6.8 MB at 2,323 notes). It keeps the matrix.
- Every `sextant review` table and line escapes note metadata too (SEX-048, AG128): a note whose frontmatter
  `type:` held `[bold]` or a right-to-left override reached the terminal as markup in `review decay`, and so
  did a gap query, a suggestion, a ticket id and a ticket title in `review gaps --autoticket` (36 lines now go
  through the same helper as the paths did since AG122). `sextant versions` prints its oldest date through
  the guard as well. Guardrail G22 has an AST layer over both files: every printed argument is a literal, a
  number, wrapped, or on a reviewed list with its reason. `sextant setup` tells a Windows client that has
  only the `py` launcher how to type the HTTP verify line (it named a bare `python`).
- A note a Windows editor saved as UTF-16 (Notepad's "Unicode") is found by search (MN96, the impatient CJK
  walk). The index read every note as UTF-8 and stored such a note as replacement characters, so a search
  silently missed every fact in it, although `sextant import` already decoded UTF-16 by its byte-order mark
  and `sextant doctor` named the note. The corpus reader decodes it the same way now. An index an earlier
  version built heals on the first search (`fts.PARSE_REVISION` 2: every note is checked once, only the
  differing ones are re-indexed; about half a minute once at 20,000 notes, announced from 2,000 up).
  Simplified against traditional forms of one word stay a documented limit. Not yet changed: the
  dashboard's note viewer still shows such a note garbled.

## [0.1.1] - 2026-11-27

In short, since 0.1.0: the first minutes of a new install. Every failure ends with what to type next; the README no longer dead-ends on a default Windows PowerShell; `pip install sextant` (another project's name) is detected and has a remedy that works; Linux key hints run as printed; a read-only corpus, a Windows drive under WSL and a new terminal without the location variables each get a true next step; child processes no longer inherit standard input; and the curation report on a large corpus (20,000 notes) answers in about a minute where it did not answer in six. No change to the note format or the index format; upgrade with `pip install -U sextant-ai`. The first search after the upgrade checks an index that 0.1.0 built against the new parser once and re-indexes the few notes it affects (a note that opens with a rule line over text; about half a minute at 20,000 notes, said on screen).

### Changed

- A dashboard panel that cannot load says which panel, the kind of error and the next step (AG125, sweep 38;
  lesson LES-096). Twenty-four HTML panels answered a failure with the caught exception's own text
  (`maintenance unavailable: ...`, `Error: ...`): a host path, a module name or an SQL message on the page,
  no next step, and in fifteen of them the text was not escaped. Each now reads "The <name> panel hit an error
  and could not load (<error class>); the details are in the dashboard log. Next: run `sextant doctor`.", and
  the detail goes to the dashboard's log with its traceback. The chat history panel also names "Brain not
  running" on Windows, where a refused local connect arrives as a timeout. A new tree-wide check (G23) fails
  on any HTML body under `web/` that interpolates a caught exception. JSON routes are a different surface and
  are unchanged (21 of them return the exception text in `detail`, `error` or `reason`).
- A question is asked only when someone can answer it (AG126, sweep 38; lesson LES-082). On Windows the NUL
  device passes the usual terminal test, so `sextant review archive <path> < NUL`, the temporal graph's
  `reset` and the database backup's `restore` printed their yes/no question to nobody and then refused; a
  piped answer printed the question too. One module, `atlas_plus/_prompt.py`, now holds the console check
  (console mode on Windows) and the question helpers: without a console no question is printed, a piped line
  still answers, and an empty or closed input ends with the sentence that names the `--yes` form. The session
  summary review ended in a Python traceback (EOFError) on a closed input and the suggested-facts review in a
  bare "Aborted."; both now end with a next step and write nothing. A new tree-wide check (G24) fails on any
  question asked outside that module, and on a terminal test that decides whether to ask.
- The shared type-fuzz list (lesson LES-071) also runs against the maintenance panel and the auth-failures
  page, through their routes; both held (nothing to fix), and both are pinned.
- The README's command table says how the dashboard starts (`sextant web`, and that it prints how to make its
  key and where to open the page); a walk on Python 3.13 found the dashboard named only as a table row.
- Dashboard cards that read a file another program wrote hold against a wrong-shaped file (KL7, sweep 37;
  lesson LES-071). One shared list of awkward values (a string where a number belongs, a list, a mapping,
  NaN, Infinity, a huge integer, a 1 MB string, HTML) is now placed at every key the Security audit card and
  the Build loops card read. Before, a count that was a string, a list or Infinity raised inside the card and
  the route showed the raw exception text, and a 1 MB field made a 2 MB fragment on every refresh. Wrong-typed
  counts now read as 0 and long fields are cut before they are escaped.
- `python -m atlas_plus review --help` and `python -m atlas_plus ingest --help` (the form `sextant setup`
  prints) showed a usage line naming `python -m atlas_plus.sextant review` and `python -m
  atlas_plus.sextant-transcripts`, modules that do not exist. The usage line now names what was typed.
- Printed paths, titles and facts in `sextant review` and `sextant versions` (AG122, sweep 37; SEX-048). A file
  name can hold a right-to-left override or a zero-width space, and a name can hold `[bold]`. Eleven commands
  printed such a path raw, so the line a user read could be reordered, and the nine that print through the
  styled console also ate `[bold]` as styling, so the printed path was not the file's name. Every note path,
  title, fact, query and URL these commands print now goes through the escaping helper, with the console
  markup escaped after it: U+202E prints as `\u202e`, `[bold]` prints as written. `review report` prints its
  Markdown as text. A new tree-wide check (G22) runs the commands on a corpus with such file names.
- A question that cannot be answered names the next step. `sextant review archive`, the temporal graph's
  `reset` and the database backup's `restore` printed only "Aborted!" when their yes/no question met a closed
  input (a script, a scheduled task, `< NUL`). Each now says that nothing was changed and how to run it with
  `--yes` (AG122 and its sibling paths).
- `sextant versions --prune --yes` on a history folder that is read-only (walked on Windows with a deny entry
  and read-only files): it printed the system's raw error with the path twice for every copy and then advised
  to "close whatever holds them open". It now names the folder once, says it is read-only or belongs to
  another account, and says to check its permissions; a file that really is held open keeps the old advice.
  `sextant ingest` was walked on the same corpus: it writes to the state folder and the drop folder, never to
  the corpus, so there is nothing to refuse.
- Dashboard and summaries that add up (AG123, sweep 37; MN93 F4 and F5). The curation panel showed "Duplicates:
  1000" on a 254-note corpus: the two duplicate scans stop at 500 each and the panel printed the caps as a
  total. It now says "1000 or more (the scan stops at 500 repeated facts, 500 note pairs)", and so do the
  Brain chat's and the Telegram command's summaries. The next-actions panel said "Memory in good shape" beside
  it; it now says what it counts (decayed facts, orphan notes, search gaps). Doctor's Memory Quality line
  `confidence: high:3 medium:1 none:235` summed to 239 of 254 files: notes whose top block could not be read
  were in the total and in no bucket. Two buckets, `no-frontmatter` and `other`, take them, and the line adds
  up to the number of files it names.
- A sync that stopped before its first file says "stopped before any file was transferred (0 of 300: see
  below)" where it said "0/300 files transferred (300 not: see below)", which read as 300 failures.
- A forced `sextant-fts-rebuild` normalises text faster (SEX-046). The sentence-break step puts a private
  marker into the text, the marker is not ASCII, and every later step (the folds, the emoji clusters, the
  prefix split, the CJK split) then skipped its own "plain ASCII, nothing to do" shortcut and scanned the whole
  note. An ASCII note now returns right after the break step: 15.5 s to 6.4 s of normalisation on a
  20,000-note corpus where 19 notes in 20 are ASCII (the whole rebuild 57 to 60 s before, 48 to 52 s after,
  back to back on a busy machine). The 20,000 stored rows are identical (one sha256 over every row, old code
  against new), and a test holds the two paths equal on every ASCII character.
- CI runs the Python versions the package claims (AG124, sweep 37; SEX-054). The package has claimed Python
  3.13 since 0.1.0 and no job ran it. The test job now runs 3.11 and 3.13 on Linux, macOS and Windows, and
  3.12 and 3.14 on Linux; the 3.14 classifier is added; a test fails the day a classifier is added without
  its job.
- After an update that changes what a note contributes to the keyword index, old indexes heal by themselves (AG121, sweep 36; lesson LES-092). MN93 upgraded a lived-in 0.1.0 install to the head and found the other side of the fix above: a note with a rule-line top block kept its 0.1.0 index row, so a word in that block gave "No hits" until a forced `sextant-fts-rebuild`, and `--if-stale` called the index fresh. The index now carries a parse revision tied to its last write. When the stamp is missing or stale, the first search checks each indexed note once against what the current parser would store and re-indexes only the notes that differ; an index this build wrote never runs the check. Proven with the released 0.1.0 from PyPI: the head's first search finds the words in an index 0.1.0 built, and again after 0.1.0 rebuilt it. Cost, measured: 0.5 s at 2,000 small notes; 35 s once at 20,000 notes (warm), with one line saying so from 2,000 notes up. `sextant-fts-rebuild --if-stale` rebuilds such an index. The index format is unchanged.
- The semantic index embeds the same text as the keyword index: it had its own frontmatter cut and dropped a rule-line or list top block before embedding. The next `sextant-embed-index` re-embeds only those notes (AG121).
- Guardrail G21: the rows a fixture corpus stores (a rule-line top block, a list top block, the init template, CJK, real frontmatter, CRLF) are pinned beside the parse revision; a change to what is stored without a new revision fails with the instruction to raise it.

- Printed note paths escape Unicode format characters (U+202E and the other bidi overrides and isolates, U+200B, U+FEFF) the way control characters are escaped: a file name could reorder the line a user reads (AG120, sweep 36; SEX-048). The joiners U+200C and U+200D stay, so emoji sequences and Persian and Indic words print whole; CJK, Hebrew, Arabic and accented letters are unchanged. Doctor's convergence paths and every `sextant-sync` path line now go through the helper.
- The MCP read of a note whose top block is not key/value pairs shows that block as text, as search does: search found the word and the read of the same note returned the body without it (AG120, found while proving AG119 through the real commands: every `sextant review` subcommand that does not call a model, doctor, search, context, twenty dashboard routes and the MCP tools run clean on such a corpus).
- `sextant-import` and `sextant review archive` refused by a read-only corpus name the folder and the next step, where they printed a raw `[WinError 5]` or a traceback; archiving a path that does not exist is one line. The dashboard's 503 without a key names the next step. `sextant-sync serve` prints a start-up line with its address (it printed nothing, so a redirected log stayed empty; MN92 finding 8). `docs/HOWTO-sync.md` states the exit codes with a parked conflict (`plan`, `sync` and `status` exit 0; `checkin` exits 1 while the corpora differ); the key one-liners in HOWTO-docker and HOWTO-ntfy-control say `python3` on Linux (AG120).
- `sextant upgrade` on a copy installed with `pip install .` inside a clone (not editable) names `git pull` and `pip install -U .` in that folder; it printed the PyPI line, which answers "Requirement already satisfied" for such a copy (MN93 walked an upgrade from the released 0.1.0 to the head: searches, doctor, verify, the hooks, the dashboard and the MCP server carried over; finding 2).

- `sextant-sync`: a hub that stops answering in the middle of a sync no longer leaves the client working through every remaining file in silence (MN92 walked two devices against a real hub process and stopped the hub mid-pull: the client printed nothing for 2 min 44 s and would have gone on for tens of minutes; AG118, sweep 35; SEX-052). Once the hub has answered in a run, the first refused, reset or timed-out request stops every per-file loop (the pull, the push batches, the conflict fetches, the restore check of `plan`): one line says how many files were transferred, how many are unknown and how many were not transferred, and names the next step (start the hub, run `sextant-sync sync` again: it resumes); the check-in is skipped and the exit code is 1. Measured against a real hub with 300 notes: still running after 183 s before, exit 1 after 5.6 s now. An HTTP answer for one file (too large, not found) is still that file's error and the rest goes on.
- `sextant-sync`: a push whose answer was lost reports those files as "unknown (the hub did not confirm: run `sextant-sync plan`)" where it said "pushed 0" while 196 of 1,500 files had landed; the hint about a TLS proxy is printed only when the first request of a run is dropped, not once per file after a hub that had answered went away; a rejected token names the next step (on the hub `revoke` and `pair`, then the device's token variable); `checkin` (still exit 1) says when the only differences are ones sync will not act on (deleted on one side, too large for the hub). `docs/HOWTO-sync.md` explains the plain-http warning beside its tailnet example, what happens when the hub stops mid-sync, and `checkin` after a delete (AG118; MN92 findings 2 to 6).
- An index built before the init-template fix kept the untouched template of `identity/user.md` as a search hit until that note changed or the index was rebuilt (AG117, sweep 35; SEX-052). The incremental update now re-indexes that one note once, and the embeddings pass drops the vector of a note that became empty to the index. A healed or never-affected index costs one row lookup and writes nothing; the index format is unchanged.
- A note that opens with a rule line and a sentence (`---`, text, `---`) or a list made the health scoring raise, and with it the orphan scan behind `sextant doctor`'s orphan check, the dashboard's next-actions panel and the curation report: the top block parses as text, not as key/value pairs. Seven `sextant review` commands (`stale`, `unconfirmed-decay`, `convergence`, `health-score`, `suggest-tags`, `orphans`, `report`) exited 1 with `AttributeError: 'list' object has no attribute 'get'` on a five-note corpus holding one such note. Such a block is now text, not frontmatter: the commands run, the search index keeps the block's words (it dropped them), and the MCP list, skills and personas readers return an empty mapping. Every frontmatter load goes through `atlas_plus._yaml.load_mapping`; guardrail G20 refuses a YAML load anywhere else that is not on a reviewed list (found by the session while testing the orphan scan; AG119, sweep 35; LES-094).
- The orphan scan walks the corpus once, builds no tokens shorter than the shortest name it looks for, and scores a note's metadata only when the result loop reaches it (SEX-046): about 12.2 s became about 7.7 s warm at 20,000 notes for the dashboard panel's call, about 8 s for the report's; the results are identical to the old code on seven parameter sets at 20,000 notes and equal a plain reference scan in the tests.
- Guardrails: G19, no daemon thread reads through `sys.stdin` (LES-090; the crash behind `sextant context` exit 139); G18 also scans the files under `web/static`; G15 also refuses the async ways of starting a child outside the bounded helper. The peer-breaker test no longer depends on port 9 being closed on the machine or on the wall clock (AG117; it failed in two lanes' own venvs).
- `atlas_plus._proc.run_bounded_async`: the coroutine form of the bounded child helper (same arguments, result and exceptions; it waits on the child's exit, not on its pipes; at the deadline or on cancellation the whole process tree ends; the pipes are closed before it returns). Keel (KL6, sweep 35; private modules): the two async callers run through it, so a timed-out call no longer leaves a grandchild running.

- `sextant context` and the SessionStart hook crashed at exit when their input was inherited and never closed, as in a script or a CI step: the whole output, then `Fatal Python error: _enter_buffered_busy` and exit code 139 (AG116, sweep 34; SEX-052). A helper thread was still blocked reading standard input through Python's buffered reader when the interpreter shut down. The payload is now read from the file descriptor; a piped payload is read as before.

- Outside a project folder, `sextant context` names the corpus's project notes and says where their facts appear (inside the project's folder, or any time through `search <words>` and `context <words>`). A fact remembered under `project:<name>` was found by search and silently absent from the context (AG116; SEX-052).

- `sextant doctor` parses each note's frontmatter once, shared by the contradiction, decision, quality and untagged checks (AG116; SEX-052). Output is byte-identical; the gain is small (about 6 percent warm at 2,000 notes).

- The decay scan behind the next-actions panel and the report skips the YAML parse for a note whose frontmatter cannot carry `half_life` (SEX-046): about 6.2 s became about 3.3 s warm at 20,000 notes; the result equals the scan without the skip on every frontmatter shape tested.

- Guardrail G18 (lesson LES-089): every `sextant <word>`, `sextant-<word>` and `atlas-<word>` that a message names must be a console script or a subcommand; it fails if `sextant fts-rebuild` comes back. A persona test accepts the full program path that the next-step line prints when the environment is not on PATH.

- Keel (KL5, sweep 34; private modules): the remaining nine capturing calls of `brain/executors.py` (the pytest and verify runs, the gaps, convergence, curation and suggest-facts reports, the shared reporting helper, both research runners) run through the bounded helper; a child's captured output is capped at 4 MB. Guardrail G15's list no longer holds `brain/executors.py`.

- The MCP SDK, both majors (AG114, sweep 33; ATL-072). `serverInfo.version` is now Sextant's own version on the MCP SDK 1.x and 2.x: it was the SDK's version on 1.x and empty on 2.x. One helper in `mcp/memory_server/_sdk.py` sets it. Correction to the entry below: the CI test job installs without `constraints.txt`, so since the dependency reads `<3` CI has run the whole suite on SDK 2.3.0 on Ubuntu, macOS and Windows, and it was 1.x that went untested. A new CI job, `mcp-sdk-1`, forces `mcp>=1.28.1,<2` on the three systems and runs the MCP and round-trip tests. `sextant verify` starts the server with the interpreter it runs on, never a `sextant-mcp` found on PATH (checked, unchanged).

- `constraints.txt` regenerated from a clean environment on 2026-11-25 (Python 3.11): fastapi 0.165.0, pydantic 2.14.4, pydantic-core 2.50.5, typer 0.29.2, watchdog 7.1.1, PyYAML 6.0.4, anthropic 2.14.0, annotated-doc 0.0.7, certifi 2026.11.20, packaging 26.4, sse-starlette 3.7.1 and `mcp` 2.3.0 with its new `mcp-types`; `httpx-sse` and `pydantic-settings` left with the 1.x SDK. pip-audit finds nothing. These are the versions the CI test job had already installed and passed on.

- `sextant verify` prints one plain line per step and then the verdict (AG115, sweep 33; SEX-052). The four raw JSON step lines it used to print are behind `--json-lines`; `--json` still prints the one `{ok, steps}` object. Exit codes are unchanged. A script that read the step lines from the default output needs `--json-lines`.

- Small truths (AG115, sweep 33; SEX-052). The search-index error in the MCP search reply and on the dashboard said to run `sextant fts-rebuild`, which was never a command: they and the components row now name `sextant-fts-rebuild` as this install types it. `python -m atlas_plus.mcp.memory_server.fts` prints the same success line as the console script. `sextant init` names the full path of `identity/user.md`. The MCP remember tools report the scope as stored when lowercasing changed what was typed.

- Rebuilding a search index that is already built clears it with a drop and re-create inside the same transaction instead of deleting row by row (SEX-052): at 20,000 notes the clearing step took 10.0 s and takes 1.6 s; the rebuilt index is row for row the same at 2,000 and 20,000 notes, and a failure before the commit leaves the old index whole.

- The dashboard's next-actions panel at scale (SEX-046). Its decay scan and its orphan scan read notes ahead on threads through `atlas_plus._readahead`. With the corpus outside the system's file cache the decay scan alone took 152 s at 20,000 notes, one open at a time; the same scan was not re-measured cold afterwards (the read-ahead's own measurement is 36.9 s to 6.0 s per 5,000 cold notes). Warm, nothing changes (about 6 s and 13 s). Results are identical.

- Keel (KL4, sweep 32; private modules): the Brain supervisor's and claude_task's `claude --print` calls, the predicate sprint, the GitHub intake page, the brand-kit validator and doctor's PowerShell probe run through `_proc.run_bounded` (the whole process tree ends at the timeout, output is capped); `run_bounded` gains `no_window`. Tests: nothing in the suite can find a real `claude`, `codex` or `opencode` on PATH any more (guardrail G17): one supervisor test had been starting the real `claude` on machines that have it.

- Doctor and the topics panel at scale (AG112, sweep 32; SEX-024, SEX-019). `sextant doctor` reads every note once, ahead on threads: the orphan, reference-graph, health and decisions checks take their text from the one scan instead of opening each note again (8,107 file opens became 2,000 on a 2,000-note corpus; at 20,000 notes a warm run went from about 42 s to about 31 s on the test machine, both measured back to back; a first run on a corpus that was not in the system's file cache took 219 s before, not re-measured cold after). The output is identical line for line except the timestamp, as text and as JSON, at 2,000 and 20,000 notes. The dashboard's topic cloud takes each note's tags from the search index, as the MCP topics tool does, and reads only the notes the index does not hold; it never builds an index itself: same tags, counts and order, about 13 s became about 6 s at 20,000 notes.

- Small truths in sync, tickets and the Agents tab (AG113, sweep 32; SEX-023, SEX-026, SEX-025, SEX-020). `sextant-sync sync --dry-run` names every file it would pull or push, not only the counts. `sextant-sync checkin` exits 1 when this device is not current (0 in sync, 2 refused): it answered the question in text only and always exited 0, so a script could not use it. `sextant-sync status` warns when the hub address is plain `http://` on another machine. `devices --all` columns line up when ids are shown. `tickets list <project>` (and `open`, the MCP tools and the dashboard) includes `<project>/done/`, as the plain list does. An id that names several tickets is answered 409 on a status change, as it already was on dispatch and detail. Ticket JSON carries `folder` when the folder differs from the frontmatter project after a rename. The Agents tab disables Dispatch on an agent that is offline and says why (the task was queued and failed later). docs/CONFIGURATION.md says that the duplicate-scan budget starts after the notes are read (measured: 21 s against a budget of 5 s with a slow reader).

- Search index build at scale (AG108, sweep 30; SEX-046). The index build reads notes ahead on eight threads through a new shared module `atlas_plus._readahead` (the curation report uses the same one): the first index of a 2,000-note corpus that is not in the system's file cache took 24 s and takes 8 to 9 s on the test machine (Windows), measured back to back twice; at 20,000 notes one cold first build took 128 s on a busy machine where 220 s was measured the day before. Index rows and the results of ten searches are identical at 2,000 and 20,000 notes. The splitter for scripts without word spaces returns text that has no such character untouched (10 of 113 s of a 20,000-note rebuild went there); its output equals the old one on every case of an oracle test. NOT faster: a rebuild of an index that is already built (about 95 s at 20,000 notes; the time is in the index writer and in text normalisation).

- `sextant-fts-rebuild --if-stale` said "already fresh" after a note was removed, renamed, or copied in with an older timestamp, and the index kept the old path until the next search healed it. The staleness check now also compares the set of note paths with the set the index holds (AG108).

- The MCP server runs on the MCP SDK 1.x and 2.x (AG109, sweep 31). SDK 2.x renamed its server class and moved the Host policy from the constructor to the HTTP app; on 2.x `sextant-mcp` did not start at all (`ModuleNotFoundError: No module named 'mcp.server.fastmcp'`). The class is imported in one module (`mcp/memory_server/_sdk.py`) and the dependency reads `mcp>=1.28.1,<3`. Tested on Windows with 1.30.0 and 2.3.0: the MCP tests, `sextant verify` over stdio, and over HTTP initialize, tools/list, a tool call and the 401 without a key. (This entry first said CI installs 1.30.0 from `constraints.txt`; it does not, see the AG114 entry above. `serverInfo.version` was empty on 2.x until AG114.)

- Sweep 31 fix wave (AG110; SEX-051, SEX-043, SEX-048): the key hints of `sextant web`, `sextant-mcp` and `sextant-brain` name the interpreter this install runs on, one line each for PowerShell, cmd.exe (new) and Git Bash. On a Windows that has only the `py` launcher, the bare `python` in the old hint was the Microsoft Store stub and the key came out empty. A leading `~` in a path argument is expanded (`sextant-import` PATH and `--path`, `setup --out`, `--confirm-path`, `--confirm-state-path`): PowerShell passes it through as typed. `sextant-uninstall` and `sextant-reset` no longer print the "Type the FULL path" prompt when there is no console (on Windows a redirected NUL input passed for a terminal); a piped path still confirms, and the refusal names the exact `--confirm-*` flag and path. The Next line after a removal that stopped part way keeps the area flag (`--state`, `--corpus`, `--all`). One minimum key length (16) for the three servers, and every message that refuses a short key says it. Every section header of `sextant setup` starts with `[required: one client section]` or `[optional]`. `sextant remember` and the Brain's save line show the scope as stored when lowercasing changed it; docs/USAGE.md says scopes are lowercase. A state directory that is a file is no longer logged as a busy or locked database: the log names the cause and the next step.

- For someone who installed with pip (AG111, sweep 32; SEX-044): `sextant upgrade`, which is not a command, now prints the upgrade line for this install as `sextant update` does. The untouched identity template that `sextant init` writes is no longer a search hit: the keyword index and the embeddings skip its instructions, and a fact appended under it stays searchable (an index built earlier keeps the old row until that note changes or the index is rebuilt). The README links the files that exist only in the repository (the hook files under `deploy/`, `docs/ARCHITECTURE.md`, `docs/adr/`), gives the constraints file as a URL that `pip install -c` accepts, marks the hand-typed `claude mcp add` lines and the load-bearing clone path as clone-only, and says how the autonomous switch reaches the Stop hook.

- `atlas_plus._proc.run_bounded` takes `input=` (KL3, sweep 30): text or bytes fed to the child's standard input from a thread, then closed. A child that never reads still ends at the deadline; one that exits before reading is not an error. Without `input=` standard input stays closed.

- docs/NEW-TO-GITHUB.md (SEX-045): python.org's download page now leads with the Python install manager, which has no "Add to PATH" box, so the page names the standalone installer link; a list with only older Pythons means install now; `mkdir` run twice is harmless; winget's first-run question; the saved log goes to the current folder, and the `NativeCommandError` lines Windows PowerShell wraps around a program's first notice are not the error.

- Sweep 29 fix wave (AG107; SEX-043, SEX-047, SEX-048, SEX-050): `sextant reset --corpus` and `--all` on a corpus that does not exist exited 0 after creating one ("absent -> fresh init skeleton"); they now refuse, change nothing and name `sextant init`: a reset never creates what was not there. The next steps printed by `sextant init` and the closing Verify line of `sextant setup` spell every command one way, the way this install must type it (init printed bare `sextant verify` where `sextant` was not on PATH, setup printed two forms). A next step is now named where there was none: a `sextant setup --out` file that cannot be parsed, `sextant context` before `sextant init` (on standard error; the block the hooks read is unchanged), an empty search in the MCP search tool (a new `hint` field in its result) and in the dashboard's search box. `sextant-brain`'s own save line says a `preference:<topic>` fact is stored in the feedback folder, as `sextant remember` does. `docker-compose.yml` no longer only says to set the two keys: the message points at the command that makes them (top of the file, docs/HOWTO-docker.md). Four file-mode tests skip, with the reason, on a mount where chmod changes nothing.

- Docs walk (MN91, sweep 29): a literal reader ran every command of the README, docs/GETTING-STARTED.md and docs/NEW-TO-GITHUB.md that can run without Docker, a client or Linux, on this tree and on the released 0.1.0 package, and compared docs/CONFIGURATION.md with the code (160 variable names, none missing in either direction). Two lines were wrong and are corrected: the README and the beginner page said `sextant-doctor` names a `sextant` command taken over by the unrelated `sextant` package, which is true from 0.1.1 and not of 0.1.0, the release those lines install; and the error table quoted the old Command Prompt's message for a `.venv` path that is not found where PowerShell prints "The term ... is not recognized".

- Sweep 28 fix wave (AG106; SEX-048, SEX-050, SEX-047): `sextant-mcp` (HTTP mode) and `sextant-brain` started without a key now print the command that makes one as whole PowerShell and bash lines on standard error, outside the log record; before, the log handler folded the command at 80 columns in the middle of a path and it could not be copied (`sextant-brain` printed no `export` line at all). A key that is too short gets the same lines, on the MCP server, the Brain and the dashboard; a key that is set but empty keeps its own wording. `sextant web` names the address it binds in this start (it named only the default, 8766, while binding the port from `ATLAS_WEB_PORT`) and prints where to open the dashboard: `http://127.0.0.1:<port>/?key=<your ATLAS_WEB_API_KEY>` once in a browser, or the `Authorization: Bearer` header for a script. The key itself is never printed. `sextant reset` and `sextant uninstall` no longer end in a Python traceback when the system stops a removal part way (a file another program holds open, a read-only folder): the outcome line says where the removal stopped, that files before it may be gone, and what to do, followed by the next command; this holds for the state folder, the derived state and the corpus. `sextant remember --scope preference:<topic>` says that a preference is stored in the feedback folder.

- One bounded way to run another program (AG105): new `atlas_plus._proc.run_bounded`. `subprocess.run` with a timeout ends only the program it started and then reads the pipes again without a limit, so a program that leaves a child of its own holding the output kept the caller waiting until that child ended (a 2 second timeout returned after 30 seconds in the test), and the whole output was read into memory before any size check (42 MB held for a 1,000-byte limit). The helper ends the whole process tree at the timeout (Windows: a job object and `taskkill /T`; Linux and macOS: a new session and `killpg`), reads the output in chunks up to a byte limit and discards the rest so the program never blocks on a full pipe, keeps a bounded end of the error output, and closes standard input. A program that cannot be found raises `FileNotFoundError` as before. Two callers are moved (the dashboard's service list is one); the calls that predate the helper are on a reviewed list, and a tree-wide test fails on a new call that captures a program's output without it.

- Curation report at scale, third part (SEX-046). Notes are read ahead on eight threads: opening a note that is not in the system's file cache cost 7.4 ms on the test machine (5,000 notes: 36.9 s one by one, 6.0 s on eight threads), which made the first report on a 20,000-note corpus spend minutes on opens alone. The duplicate scan remembers the candidate pairs it has already yielded as numbers (up to two million, then it falls back to comparing band keys) instead of comparing up to 69 keys per pair, filters the distinct words of a note rather than every occurrence, orders a note's words only when the exact walk needs them, and the repeated-facts scan skips two regular-expression scans on plain ASCII lines. Measured back to back on the same machine under the same load, 20,000 notes: the duplicate scan 40 to 42 s before, 30 to 31 s after. The report text is byte-identical before and after at 2,000 and at 20,000 notes. The 15 second target for 20,000 notes is still not met.

- Linux walk in WSL (MN90, SEX-048): the Linux fixes of the first wave were run for real on Ubuntu (the key hint runs from a venv path with a space and gives a non-empty key, a set-but-empty key is called that, a newline or ESC in a note's file name is printed as an escape by `sextant search`, `sextant doctor` and the MCP search tool). New from the walk: on a corpus under `/mnt/<drive>` (a Windows drive, where chmod does nothing) `sextant doctor` no longer answers the permissions warning with `Fix: chmod 700 <path>`, which could never clear it; it says why and what works (the Linux home, or a mount with the metadata option). And day 2 in a terminal without the location variables: the "no corpus yet" messages of `sextant search`, `sextant verify` and the first screen said only "run init", which starts a second, empty corpus beside the one made with `ATLAS_WORKSPACE_ROOT` set; they now say to set the variable again (shown only when the location comes from the defaults).

- Curation report at scale, second part (SEX-046): one pass over the corpus for the whole report. Its sections (duplicate notes, repeated facts, stale files, never confirmed, contradiction flags, topic coverage) each listed the corpus, opened every note and loaded its frontmatter for themselves: 120,000 file opens for one report on 20,000 notes, and on a busy disk the opens were more than half of the time. They now share one listing, one read and one frontmatter load per note for the length of a report (a command that runs one section alone is unchanged and keeps nothing in memory). Repeated-fact normalising skips the Unicode folds for ASCII lines, and the topic index resolves the corpus root once. Same report text; measured figures are in the release notes.

- PyPI everyman leftovers (SEX-050, from MN89): when a fact arrives split by the shell (PowerShell 5.1 drops the inner double quotes of `'Always run "pytest -q" first'`, so `-q` read as an option), `sextant remember` now ends with the form that works (`echo "<fact>" | sextant remember -`); the `sextant uninstall` report names the unhook commands instead of "Unhook the client first."; the removal steps in docs/GETTING-STARTED.md say what a PyPI install removes (`pip uninstall sextant-ai`).

- Install path audit (SEX-047 row 7): a failed `sextant verify` pointed at a Troubleshooting section of docs/GETTING-STARTED.md that does not cover it; it now says that `sextant doctor` gives a Fix line for each failed row. Three `sextant setup --out` failures (no table to write, a file it will not merge into, a path it cannot write) end with what to do next. The README said the offline dashboard's panels stay empty; they stay at "loading...".

- Sweep 27 (AG103, SEX-047): `sextant update` names the upgrade line for how this copy was installed (`pip install -U sextant-ai` for PyPI, the `--force-reinstall` git line only for a git install, `git pull` for a clone; docs/GETTING-STARTED.md shows the PyPI line first); `sextant versions` errors go to stderr with a Next line, and a prune that could not delete a copy exits 1; `sextant reset` and `sextant uninstall` refusals go to stderr and end with a safe Next (`--dry-run`, `--help`; `reset` gains `--dry-run`); `sextant context` before init adds a one-line `sextant init` pointer on stderr at a terminal only (hook output unchanged); `sextant search ""` backticks the command; `atlas-pre-compact --help` prints usage instead of running the hook. Guardrail G8 now checks stderr on every non-zero exit and `--help` on every command.

- Linux first run (AG104, SEX-048, from MN88's Ubuntu walk): the key hints of `sextant-web`, `sextant-mcp`, `sextant-brain` and `sextant setup` print the key command with this install's interpreter on Linux and macOS (Ubuntu has no `python`, so `export ATLAS_WEB_API_KEY=$(python -c ...)` set an empty key and the server repeated the hint), and a set-but-empty key is called that, not "not set". A control character in a note's path (a newline or ESC, possible on Linux) is printed as an escape by `sextant search` and `sextant doctor`. A refused write (read-only corpus, wrong owner) in `remember`, `verify` and the MCP remember and confirm tools names the folder and the next step instead of a raw errno, and `sextant doctor` probes that the corpus and the state dir are writable (FAIL with the fix line; `--strict` fails too).

- Curation report at scale (SEX-046): the duplicate scan's MinHash signatures come from a walk over each hash column's tokens in ascending order instead of one minimum per note per column (the same signatures, so the same pairs: 2,000 notes of about 900 words went from 33 s to 12 s for the whole report, text unchanged); the repeated-facts scan no longer tokenises and indexes every fact when exact repeats already fill its list, and the index build before its near-repeat walk has the same time budget as the walk (`ATLAS_DUPLICATES_BUDGET_SECONDS`), reported as partial when it stops; one report runs the confirmation-decay pass once, not twice.

- PyPI install on Windows, from a stranger's walk of the released package (MN89): section 4 of `sextant setup` prints the token lines as PowerShell types them on Windows (`$env:ATLAS_MCP_TOKEN = ...; & python ...` and `Bearer $env:ATLAS_MCP_TOKEN`; the bash forms were "not recognized" and sent an empty token); `sextant-doctor` fails with the fix when the `sextant` command in the environment belongs to another package (what `pip install sextant` leaves), and docs/NEW-TO-GITHUB.md gives the remedy that brings the command back (`pip uninstall -y sextant`, then `pip install --force-reinstall --no-deps sextant-ai`: the old one left no `sextant` at all); the README says every new window needs the Activate line again; `sextant-doctor`'s memory health counts every note (a 9,999 cap read as the whole corpus).

- `--help` and a mistyped argument on every `python -m` entry point: `python -m atlas_plus.transcripts.sources.ollama_native` and `...openai_proxy` started the capture proxy on any argument (`--help` never returned) and `...claude_code` started the tailer; they now print usage or refuse with the `--help` pointer, as `python -m atlas_plus.hooks.run` does for its two refusals. Guardrail G8 discovers every such entry point at test time.

- First run, from a clean install of 0.1.0 on a second machine: `sextant init` (and its dry run) now says when it
  finds an existing corpus and that it is kept and reused; it says the corpus and state folders sit outside the
  install and outlive a removed virtual environment; its next steps are numbered 1 to 4 and say that
  `sextant verify` writes one small test fact to `projects/demo.md`. `sextant setup` says that only the section for
  your client is needed, and its Verify line names the short `sextant verify` form.
- **Every failure names the next step.** A command that refuses or fails now ends on what to type next, not on
  the bare complaint. Every usage error (a mistyped option, a missing argument, an unknown subcommand) ends with
  the `--help` line for that command, for all command-line programs in the package. `sextant verify` and
  `sextant doctor` before `sextant init` end with a `Next:` line naming init; `sextant import` with a missing path
  says what to give it; a bare `sextant-mcp` says that a client starts it and that `sextant setup` prints the
  line; `sextant web` without a key points at the getting-started section. `sextant --help` ends with where to go
  next. Refusals with a non-zero exit (`No corpus yet`, `Not stored`, `Give a query`, the redirects for `install`,
  `save`, `recall` and similar words) print to standard error, where a script looks for them. A tree-wide test
  runs every command with a bad argument and without a corpus and fails on a traceback or an ending with no next
  step, so a new command is held to the same rule.

### Fixed

- `sextant init` printed a Python traceback when the corpus folder or the state folder was a link whose target no
  longer exists, or when a file stood at that path (or above it). It now says what is at the path and how to go
  on, and the dry run says the same instead of listing the folder as one it would create.
- `sextant-fts-rebuild` and `sextant-embed-index` before `sextant init` reported an index of 0 files, exited 0 and
  created the state folder. Both now refuse, name `sextant init` and create nothing.
- `atlas-narrative --help` ran the report instead of showing help, and the command exited 1 even after writing a
  report. It has a real `--help` and `--days` now and exits 0 on success.
- `python -m atlas_plus`, the form `sextant setup` prints, named the wrong program in its messages on an install
  from the public package.
- Child processes started by the hooks, the doctor, the dashboard, the backup and the Brain's task runners no
  longer inherit standard input (24 calls). Without a terminal, a child that asked a question waited on input
  nobody could give, and a detached worker started by the Stop hook kept the client's pipe open. A tree-wide test
  holds every new call to it.
- The daily session digest counted Brain jobs by the UTC date of their finish time while the rest of the digest
  uses the local date. West of UTC, a job that finished in the evening was counted in the next day's digest. Jobs
  and scheduler runs are now matched by local date.
- Dashboard, Browse tab on a large corpus: the file tree was rebuilt on every load and checked every entry for
  links with two extra disk calls. At 20,000 notes a load took 3 to 5 seconds and sent 3.5 MB. The tree is now
  cached until a note is added, changed or removed (`ATLAS_WEB_PANEL_CACHE=off` still recomputes) and sent
  compressed: about 0.2 seconds and 224 KB for the same corpus. A new file that is not a `.md` note can take up
  to five minutes to appear in the tree.

## [0.1.0] - 2026-11-23

### Search: questions as people type them, and find-and-read in one call (2026-11-20)

Both changes came out of measuring Sextant on LongMemEval (500 questions over long chat histories).

- **Fixed: a question typed as a sentence returned nothing.** Keyword search required every word of
  the query to appear in a note, so "What was the first issue I had with my new car after its first
  service?" matched no note at all (406 of 470 benchmark questions came back empty). When no note
  holds every word, search now ranks notes by the words they share; a sentence-like query with only a
  few full matches lists partial matches after them. Partial matches carry `loose_match: true` and
  stay in the low confidence band. Queries in search syntax (quotes, `AND`/`OR`/`NOT`, `*`) keep their
  exact meaning. On the benchmark the evidence note is in the top 5 for 96.4% of questions, up from
  12.6%, with no model or embedding involved.
- **Tightened after a code review (2026-11-23).** The partial-match fallback is requested only by the
  search tool and `sextant search`; duplicate checks, session priming and the bots keep strict
  matching. A partial match counts as low confidence only when it holds at least two of the question's
  content words and 40% of them; fewer, and the search reports `starved` as it should for a question
  memory cannot answer. Notes sharing only stopwords are not returned. A search answered only by
  partial matches is logged as a miss, so the gap reports still see it. Results carry `coverage`.
- **Added: `memory_search_tool(..., full=N)`.** Returns the whole note for the top N results (0 to 5,
  24,000 characters each, `body_truncated` when cut) in a `body` field, with its `frontmatter`. An agent shown only snippets
  tends to answer from them; in the benchmark most of one model's misses were answers given with the
  evidence note found and never opened. `full=3` removed most of those. The default (`full=0`) is
  unchanged.

### Ticket lifecycle (2026-11-21)

- GitHub intake: bot-authored PRs and comments (Dependabot) no longer open a human ticket (ledger only); when an
  item we ticketed closes upstream its ticket and its comment tickets go `done` (ledger event `upstream-closed`);
  a CI-failure ticket goes `done` once a later run on main succeeded (`ci-green-after`). Nine of the 37 open
  tickets were intake tickets whose PR or thread had closed days earlier.
- Scheduler: `ticket-sync` nightly 11:10 UTC (the `ticket_sync` executor existed but nothing ran it) and
  `ticket-health` Monday 05:00 UTC; catch-up, maintenance panel and `/scheduler/run/<job>` know both.
- `ticket_sync` also archives tickets `done` for more than `ATLAS_TICKET_ARCHIVE_DAYS` (14) into
  `_archive/<YYYY-MM>-auto/<project>/` with status archived (170 archived files still said todo because the move
  and the status were two hand steps).
- Session digest and the weekly supervisor context carry a tickets snapshot: open by assignee, agent tickets
  untouched for a week, done-but-not-archived count.
- `scripts/bulk_archive_tickets.py` run: 170 statuses normalized.

### Helm pass (2026-11-21)

- Proposals desk: Approve on a `ticket` proposal failed under `ATLAS_AUTONOMOUS=off` ("autonomous ticket create
  blocked") and, once past the gate, on the default assignee `agent`. The click is the consent: `approve_proposal`
  creates the ticket with `interactive=True` and maps `agent`/`operator`/`brain` onto the store's assignee
  vocabulary (`claude-code`/`human`/`local`). Test with the gate off.
- Brain `/diagnostic`: the Ollama probe ran as a sync `httpx.get` inside the async route and blocked the event
  loop up to 3 s per Helm panel refresh; it runs in a worker thread now.
- Helm: a connect or read timeout against a listening Brain is reported as "busy", not "not running" (chat
  preflight, 503 details, the 30 s task poller whose connect timeout rises from 0.75 s to 2 s). Failed toasts stay
  9 s, are selectable, and are mirrored to the browser console.
- The maintainer's Web UI launcher script (not shipped): when another process holds `atlas-web.log` the append redirect failed and the service
  exited 1 before logging anything; the launcher now probes the log and falls back to a dated sidecar.
  The maintainer's service control script's `stop` also ends orphaned `multiprocessing.spawn` workers (the curation-report process
  outlived its killed parent and held the log handle).

### Brain learning loop (ATL-073, 2026-11-20)

Brain watches and measures, Claude synthesizes weekly, every session reads the result, a desk approves
writes. The autonomous write gate stays off.

- New `brain.learning`: a nightly `session_digest` lane (11:00 UTC, worker kind `session_digest`) writes a
  deterministic digest of the previous local day (session-log and updates entries, session-close notes,
  commits per repository, Brain jobs by kind and outcome, scheduler heartbeats) to
  `<state>/brain/digests/<date>.json` and `.md`. No LLM. `python -m atlas_plus.brain.learning digest|note|proposals`.
- Proposals desk: `brain_proposals` rows (lesson / ticket / fact) with Brain endpoints `/proposals`,
  `/proposals/{id}/approve` (optional edited body), `/proposals/{id}/reject`, `/proposals/count`, and a
  Helm Memory-tab panel with Approve / Edit / Reject. Approval is the loop's only write path: a lesson
  appends a `proposed` row to `docs/lessons/LESSONS.md`, a ticket goes through the ticket store, a fact
  through memory_remember.
- The weekly Claude supervisor runs headless (`claude --print`, prompt on stdin, one turn, no tools) on
  `ATLAS_SUPERVISOR_MODEL` (default `claude-sonnet-5-5`), reads the last seven digests, the lessons ledger
  and past proposals, writes the report with fixed headings (1 Patterns, 2 Root causes, 3 Recommendations,
  4 Lessons for the ledger, 5 Health) and files the proposals from its fenced JSON block.
- The dream prompt carries a RECENT WORK section built from the digests ahead of the memory corpus.
- The reflexion loop files proposals (kind `ticket`) instead of writing human tickets; report key
  `proposals_created` replaces `tickets_created`.
- SessionStart `## Brain` adds the pending proposals (top 3 titles) and the newest digest's counts.
- Scheduler: `research-batch` unscheduled (the runner has been a no-op since 2026-05; manual trigger
  `research-batch-manual`); `ticket-dispatch` registers only with `ATLAS_TICKET_DISPATCH=on`, `sla-check`
  only with `ATLAS_NTFY_URL` set and `ATLAS_SLA_MINUTES` > 0. Maintenance surface tracks `session-digest`.
- GitHub intake: bot-authored items (`dependabot[bot]`, `github-actions[bot]`) classify as `normal`
  whatever their body says (release notes quote CVE wording by nature), so they run on Sonnet and do not
  page; a bot pull request is investigated once, not on every rebase. The Dependabot alert source keeps
  GitHub's severity and still pages.
- Retired the orphaned nightly-curation Task Scheduler script (archived with a MANIFEST); the service
  registration script no longer defines it.
- Tests: `tests/test_brain_learning_loop_atl073.py` (30 functional tests: digest from fixtures incl. a
  real git commit and Brain ledger rows, proposals lifecycle and each approval path, scheduler registry
  with and without switches, executors through run_executor, dream prompt, intake bot rule, SessionStart).

### Brain lanes reach the session (Brain review, 2026-11-20)

- SessionStart primes a `## Brain` section: failed or blocked Brain jobs in the last 7 days by kind, the
  pending-fact count, the newest weekly supervisor report's top three recommendations and the newest dream
  file. Until now those artifacts had no reader: the supervisor diagnosed the nightly curation crash on
  2026-11-15 and the crash repeated for a week. Read-only, bounded, silent when the state dir is absent.
- Fixed: Brain's python child processes (curation report, suggest-facts, dream, reflexion, research runners)
  inherited the console code page; on Windows a right arrow in Rich output killed the curation report after it
  had produced the whole report. Every such `subprocess.run` now passes `PYTHONIOENCODING=utf-8`,
  `PYTHONUTF8=1` (`_utf8_env`).
- Fixed: session co-occurrence patterns read zero sessions for months. The history parser accepted only
  `## YYYY-MM-DD - title`; `_history.md` entries carry a time and two dashes. Both shapes parse now.
- Fixed: the reflexion loop stops after three consecutive LLM errors and records `aborted` in its report
  instead of retrying every batch against an unreachable provider until the worker's time limit.
- Tests: `tests/test_brain_learning_loop.py` (functional: a child printing U+2192 succeeds through the fixed
  helper; the abort path; the primed section from a synthetic state dir).

### Sweep 26 (AG99): index truth

- Provenance is metadata, not text: `human`, `direct`, `source` and `high` matched every remembered or imported note
  through the `<!-- source:... -->` tag and the frontmatter stamps (the raw frontmatter column was tokenised, keys
  included). The tag and the stamps (`source` when it is a bare label, `confidence`, `updated`, `first_observed`,
  `last_confirmed`, `source_session`, `source_task`, `imported_*`, `original_path`, `import_vault`) stay in the file and
  are no longer indexed; the embedding text and `sextant context` matching drop the tag too. A body word `source`, a
  writer's own `source:` sentence and the title are still found. INDEX_FORMAT 11: every index is rebuilt once.
- An interrupted index build keeps its progress: notes are committed in batches (500 notes or 2 s) with their
  bookkeeping rows, the index reads `building:11` until complete, and the next search or `sextant-fts-rebuild` resumes
  where the kill left off instead of starting over (first build, format-change rebuild, and a pull that lands many notes).

### Lessons become tree-wide checks (sweep lessons, 2026-11-20)

- `tests/test_guardrails.py`: six rules learned in the sweeps now run over the whole source tree with `ast`, each
  with an allowlist that states its reason: every outbound HTTP call and every blocking subprocess call carries a
  timeout; a state directory is created 0700 through the one helper; no operator paths in source or tests; vendored
  static files keep `-text` in `.gitattributes` (SRI survives a Windows checkout); only `atlas_plus.autonomous` reads
  `ATLAS_SESSION_AUTONOMOUS`. A new hit is fixed or allowlisted with a reason in the same commit.
- The first run of those rules fixed what the sweeps had not reached: eight lazy state-directory creations left after
  AG98 (the curation jobs, doctor, the pre-compact hook, reset, intake state); the research job's reference stub no
  longer treats the session variable as a write permit (the sibling of the 2026-11-15 gate fix); `sextant-backup`
  bounds rclone (6 h) and the Task Scheduler registration (5 min) instead of waiting forever.
- CI actions bumped to the current SHA-pinned releases (checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2,
  download-artifact v8.0.2; each SHA checked against its tag). `constraints.txt`: anthropic 2.9.0, fastapi 0.163.1,
  httpx2 and httpcore2 2.16.2, pydantic-settings 2.16.3, pytest-asyncio 1.5.0, python-multipart 0.0.34. `mcp` stays
  at 1.30.0: the 2.x major waits for a client-contract pass.

### Sweep 25 fix wave (AG98: hardening follow-ups from the paranoid lane, MN86)

- `sextant init` creates the corpus and state roots mode 0700 on Linux and macOS (they were 0755 under umask 022:
  every note, the index and the sync device registry were readable by any local account); the sync state dir is
  created 0700 too, also on a hub paired before init. An existing root is not changed: `sextant-doctor` shows a
  Permissions warning with the `chmod 700` line. Windows is unchanged.
- The sync hub's unauthenticated `/health` and `/sync/v1/health` answer 421 to a Host that is not loopback or listed
  in the new `ATLAS_SYNC_ALLOWED_HOSTS` (the MCP server's rule; a bind beyond loopback with no list keeps the check
  off). Behind a proxy or tunnel that you probe through, set it to the public name. Device routes are unchanged.
- The dashboard serves Tailwind 3.4.17 from the package with subresource integrity; the CSP no longer allows
  cdn.tailwindcss.com (htmx still comes from unpkg.com, SRI-pinned). See NOTICE.
- A symlink or junction that leads out of the corpus is left out of the dashboard's file tree, the MCP list tool, the
  `atlas://memory/` catalog, tag suggestions and the topic index (the list tool used to read its title).
- The research link checker checks every redirect hop against the public-address rule and never probes loopback,
  LAN or metadata addresses (such a link is reported as skipped, never removed).
- `.github/dependabot.yml`: weekly grouped updates for the SHA-pinned actions and the pip dependencies.

### Sweep 25 second wave (AG97: the stranger's first fifteen minutes)

- README quickstart names the interpreter (`py -3.12`, any 3.11+) and stops when `pip --version` does not name `.venv`; GETTING-STARTED says the same.
- The status bar shows a grey `mcp: stdio` (not a red `down`) when no MCP HTTP server is configured, and no `maint`/`sec`/`loops` pill for a feature that never ran; the Map's MCP node matches.
- `sextant remember` (CLI, MCP tools, dashboard capture, Brain `/save`, Telegram) of a fact already in the note says "Already remembered" and writes nothing.
- Search snippets (fts, so the CLI, the MCP tool and the dashboard; the dashboard's grep fallback and session search too) drop HTML comments, including a provenance tag the snippet window cut open.
- The dashboard has a "Keyboard shortcuts" list: `?` or the palette entry.
- The Services tab labels its Atlas-* rows as Windows Scheduled Tasks found by fixed name and offers start/stop only for a task whose command runs this install; the endpoint refuses the others (409).
- Brain chat with no Brain answers with the not-running sentence at once instead of "Brain is thinking...".
- `sextant setup` section 4 uses `ATLAS_MCP_PORT`; `sextant context` matching notes (and the temporal facts' scoring) tokenize every script with search's folds; `sync --dry-run` prints "would pull N, would push N".

### Fixed: a hub corpus restored without its state dir is caught per file (SEX-017, sweep 25 AG94)

- A corpus restored on its own over a live state dir left the generation and its marks untouched, and the corpus-hash
  bump (MN77) made the older corpus look like a new hub edit: every device pulled the older copies over its newer ones
  with rc 0 and a note born after the backup read as "deleted on the hub". The hub now keeps a short history of each
  file's content (`<state>/sync/file-history.json`, eight per file) and reports `hub_older` in its manifest; a device
  holding a newer copy refuses to pull it in `plan`, `checkin`, `sync --dry-run` and `sync` (exit 1, one sentence),
  and keeps its base so the next sync says it again. `sync --push-newer` puts the device's copies (and notes the hub
  lost) back; `sync --pull-older` takes the hub's; `accept-restore` on the hub accepts a deliberate rollback. A revert
  pushed by a device is recorded as new content, not a restore.

### Fixed: the session override no longer opens the general write gate (ATL-068)

- `ATLAS_SESSION_AUTONOMOUS=on` reached `require_autonomous_writes()` through an early return added
  with the AG40 fix (sweep 15), so any process that inherited the variable, the Brain and its worker
  included, passed every unattended write with `ATLAS_AUTONOMOUS=off`: on one install the weekly
  unconfirmed-decay job lowered the confidence of 47 memory notes and the nightly tag job tagged 290
  files. The general gate reads `ATLAS_AUTONOMOUS` only again; the Stop hook's writers (summarizer,
  `atlas-suggest-facts --auto`) use the new `require_session_write()`, which is the only place the
  session variable is honoured. Tests pin both directions. If you set the session variable in a
  shared service environment, set it in the hook command's `--env` flag instead.

### Sweep 25 (AG96: digraph spellings find the Nordic and German letters, SEX-021)

- Search: a query typed in digraph spelling now finds the note written with the letter: `aarhus` finds `Århus`, `oere`
  finds `øre`, `goeteborg` and `vaesteraas` find `Göteborg` and `Västerås`, `muenchen` finds `München` (CLI, MCP and
  dashboard; before, all found nothing). The index keeps each `å`/`ø`/`ö`/`ä`/`ü` word of a note once more in its
  digraph spelling, in a tail after the note's text, so quoted phrases are unchanged and snippets show the note's own
  word. A typed `aa`/`oe` is still never folded onto the letter, so ASCII words stay apart. Measured on wordfreq's
  top-300 Danish, Norwegian, Swedish, Finnish and Dutch words (1,500 notes, 1,182 real-word queries): no hit lost;
  13 new real-word pairs, 11 of them the same word or a cognate (`gjør`/`gjøre`, `hjælp`/`hjälp`, `længe`/`länge`)
  and 2 unrelated (Dutch `naar` finds `når`, Finnish `saa` finds `så`); each of the 191 digraph spellings that is not
  itself a word finds its letter word. `ü` joins the query side as well (`München` finds `Muenchen`). INDEX_FORMAT is "10": the first
  search, `sextant verify`, the MCP server and the dashboard rebuild an older index once, with the usual notice.

### Sweep 24, agentic wave (AG91: the Nordic languages)

- Redaction: Danish, Norwegian (bokmal and nynorsk), Swedish, Finnish, Icelandic and Faroese key names (`kodeord`,
  `nøgle`/`nøglen`/`nøglerne`, `API-nøgle`, `hemmelighed`, `lykilorð`, `loyniorð`, `nyckel`, `avain`, PIN and passphrase
  words) in their definite and plural forms, the same words on the keyword-line pass with `er`/`on` as copulas, the
  `til`/`till`/`för` qualifiers after a definite ending (`Adgangskoden til den nye database på serveren er V`), NFD text
  (`Lösenordet är V`) and the Nordic status words (`påkrævet`, `saknas`, `puuttuu`) as labels: 153 of 202 probe lines
  leaked, now 0; 89 ordinary sentences unchanged before and after.
- Search: a query word with `å`/`ø`/`ö`/`ä` also finds its `aa`/`oe`/`ae` spelling (`Ålborg` finds `Aalborg`) on the
  CLI, MCP and dashboard; the reverse is not folded (measured: it merges 5% of running Finnish text). The syntax
  fallback no longer AND-s an empty phrase (`Ålborg (` found nothing). No index rebuild (INDEX_FORMAT stays 9).
- Duplicates: the file and fact scans fold Latin diacritics as search does (`Göteborg`/`Goteborg`, `päivää`/`paivaa`).

### Sweeps 16 to 24 (2026-11-13 evening to 2026-11-15; bullets are not in date order)

- Redaction: camelCase and long-prefixed key names (`dbPassword`, `MY_APP_PROD_EU_WEST_DB_PASSWORD`), `SECRET_KEY_BASE`, `*_HASH`, `*_v2`, `bearer`, `csrftoken`, `credentials`, Korean and Chinese key names, quoted values with spaces, CLI flags (`--token`), `Authorization: Basic`, passwords holding `@` in URLs; full-width folding touches only the masked value; a placeholder like `********` is left alone.
- The dashboard and the sync hub count an auth failure against the forwarded client only (the proxy's other clients no longer inherit it), ignore a forwarded value that is not an IP address, and lock a listed proxy after ten times the per-client limit when its clients rotate names; the sync hub reads `ATLAS_SYNC_TRUSTED_PEERS` and logs a lockout; compose passes the list to it. The MCP 401 body no longer carries the token fingerprint (the startup log does).
- Sync: devices pull `_atlas/routing.yaml` again (only the hub refuses a push of it); the client prints why a file was denied.
- Stop hook: the summary is refreshed in `updates.txt` too and across local midnight (one entry per session); a plain-text model reply is a failed run, not an entry; the facts stage has its own per-session lock and treats a non-JSON reply as a failed run (no `.done`); a mistyped gate value is reported; the review queue is deduplicated and capped; the exact-dedupe rule keeps letters of every script and sign characters (`-5`, `C++`, `€`).
- Console: text to a Windows console goes through the console stream again (the code-page bytes of the previous build showed replacement characters); pipes get the code page, hooks UTF-8. `review report` and `import` survive a C locale (the import refuses, with the reason, instead of writing duplicates); doctor names the locale instead of the files; `atlas-tickets` output is pipe-safe and a bad project name is one sentence with its characters; `alpha:beta` is two search words.
- Stop hook (MN39): a single-chunk session (the map schema carries no title) is a summary again (every short session had been refused as "not a summary"); a junk or echoed map reply is never cached; `--dry-run` writes no cache; `ATLAS_SESSION_AUTONOMOUS=off` is a silent opt-out and values are stripped; a failed facts stage records `suggest_facts_failed`; doctor's last event is its own line with the full hint; the facts script is found on PATH and in `~/.local/bin`; fsdiff snapshots are capped at 200.
- Versions: `scripts/bump_version.py` (`--part`, `--set`, `--release`, `--check`) is the one way to change the version; `tests/test_version_drift.py` fails when pyproject, the `__init__` fallback and the CHANGELOG headings disagree; public builds between tags carry `X.Y.Z.devN` and `sextant --version` names the source revision once the maintainer turns the stamp on (every build of 2026-11-13 had said 0.1.0 and `pip install -U` was a no-op); `docs/RELEASING.md` describes the scheme and who releases.
- Sweep 23 agentic wave (AG85, expert review of sweep 22): the banded duplicate scan yields candidates band by band and checks its own deadline (on 3,000 template notes it overran a 5 s budget by 47 s and reported 0 pairs where the exact scan finds 500); thresholds below about 0.11, where the bands cannot reach the promised 99% recall, use the exact scan; status words after a key name stay readable (`API key: revoked`, `token: pending`, `La clave API: pendiente`); the setup hook parser folds case only for Windows paths (on Linux and macOS `/home/u/WS` and `/home/u/ws` were merged into one install), treats `//srv/share` and `\\srv\share` as one workspace (on Windows only since MN79), and keeps `/`.
- Sweep 23 agentic wave (AG88, sync): `plan`, `checkin` and `sync --dry-run` warn about a hub restored from an older backup (only a real `sync` did, after parking conflicts; `plan --json` carries `hub_restored`); a file over the hub's 20 MB limit is left out of the push and named with its size and the limit (it was re-sent every sync with "file too large"; the manifest advertises the limits, an older hub's refusal is remembered per content), and HOWTO-sync states the limit; the push half prints progress per 500-file request and its count leaves out refused files; a hub address without `http://` gets one sentence in every command; `devices --all` shows the id beside a re-paired name; a progress line covers the final check-in.
- Sweep 23 agentic wave (AG87, the Stop hook's cost and the hooks' scope): the facts stage decides "nothing new" before it loads and redacts the transcript (it read the whole session on every reply: 72 s and 290 MB on a 97 MB, 30,000-turn session; it now reads only the bytes written since the last Stop, or stops right after counting when no transcript is named), and runs exactly as before when something is new; the mining stage skips a transcript whose size and mtime are unchanged without reading it and reads a grown one from where it stopped, with the same facts as a whole read; SessionStart takes the session's directory from the payload's `cwd` like the Stop hook (an install primed a session its own Stop hook then left alone, and the other way round), and both hooks say so when an `ATLAS_HOOK_SCOPE` value carries its own quote characters.
- Sweep 24 agentic wave (AG92, optimization pass before launch, no behaviour change; 20,000 notes): a cached dashboard panel answers in 70 ms instead of 0.8 s (its cache key no longer stats every note on a hit); doctor's index count 1.6 s -> 59 ms and its orphan check reads each note once (whole doctor 24.4 s -> 21.5 s); the search freshness sweep 137 -> 89 ms (one SQLite connection, one scan); every `sextant` command loads ~60 ms faster (the package version is looked up only by `--version` and the overview); importing redaction no longer builds its mark-tolerant pattern up front. Open: the Stop hook spends 1.5 s on a refused connect when autonomy is on and no local model runs; the dashboard topic cloud parses every note's frontmatter cold.
- Sweep 23 manual wave (MN83, the dashboard in a real browser): the ticket detail's "Dispatch to Brain" button sends the folder the ticket lives in, like Start, Done and Block (after a folder rename it answered 404, or dispatched another ticket with the same id); the Brain's automatic dispatcher qualifies an id that two folders share, so both tickets are dispatched and each finished task closes its own ticket (both had stayed todo). axe: colour contrast only, both themes.
- Sweep 23 manual wave (MN80, locales): a Hebrew or Arabic query word whose stem starts with a prefix letter finds its prefixed forms and the other way round (`לילה` meets `בלילה`, `הבעיה` meets `בעיה`, `برنامج` meets `البرنامج`): an unquoted word that loses a prefix searches its stem, the whole word and the stem's two-token index form, in the main query, the first syntax fallback and the CJK bigram path; quoted words stay exact; no index rebuild. Over 200 common and 200 prefix-initial words per language, false hits are unchanged and the prefix misses went to 0.
- Sweep 23 manual wave (MN79, expert): a ticket moved into any underscore folder (`alpha/_archive/`, `_done/`) keeps its number (ALP-005 had been issued three times); ids whose prefix holds a digit, which the store mints itself (K8S-001, S3B-001, ABC2-001), are accepted by `--requires`, Telegram `/verify`, the Brain and the dashboard, and a finished task closes them; a dashboard dispatch sends the folder-qualified ticket to the Brain, so the finished task closes THAT ticket; the duplicate scan's signature pass checks the time budget; a quoted status word after a key name stays readable; the setup hook parser normalises `ws\.` and `tmp\..\ws` and treats `//x` as a share only on Windows; doctor and `suggest-tags` leave `_archive/` out. Open: the duplicate scans read every note before the budget clock starts.
- Sweep 23 manual wave (MN81, the Stop hook): when a reply brings something new, the facts stage redacts only the tail of the session it actually sends (plus 64 warm-up turns for the cross-turn carry) instead of every turn (a 60 MB, 34,000-turn session: 107.6 s before, 4.9 s after, the same prompt to the model); the mining cache re-reads a transcript rewritten in place at the same size (it kept the old counts); with no `cwd` in the payload both hooks fall back the same way (payload `cwd`, then the transcript folder, then the process directory).
- Sweep 23 manual wave (MN82, two devices for a week): after a hub restore, archiving the parked folder and syncing now pushes the device's newer file, as HOWTO-sync says (every sync re-parked the same conflict and the edits never reached the hub); it pushes only when the file still holds every line of the hub's copy, and only while the hub still holds the copy it was parked against. A hub address with spaces or quotes around it, or a misspelt scheme (`http//`, `https:/`), gets advice that fits it. CONFIGURATION no longer calls the state dir "safe to wipe", and HOWTO-sync says to restore a hub's corpus and state dir together. Open: a corpus restored without its state dir is not detected.
- Sweep 23 agentic wave (AG86, tickets): ticket numbering covers every live and archived folder that uses the prefix, at any depth, so a new folder under a renamed project's old name gets a prefix of its own (`ALPH-` beside the renamed folder's `ALP-`) instead of reissuing ids that exist under the new name, and a ticket moved into a dated archive folder (`_archive/2026-11-15/`) or an archived renamed folder keeps its number; a renamed folder keeps its original prefix (it minted a second one); dashboard dispatch of a renamed folder's ticket sets THAT ticket in progress (it changed its namesake); `show` matches ids case-insensitively and names the folder; Telegram `/done`, `/priority`, `/status` and `/ticketstatus` give the ambiguity hint and keep a `folder/` qualifier's case. 8,000 creates in one process stay as fast.
- Sweep 23 agentic wave (AG90, doctor and small CLI truths): the repeated-facts scan uses an exact rarest-first prefix filter (2,500 facts: 50 s before, 0.27 s after, the same pairs; 10,000 facts: 1.9 s, where the 60 s budget used to stop after 448 facts); doctor's top untagged scopes count what its untagged total counts (scaffold `_README.md`, archive and versions left out, a singular `tag:` honoured); the dashboard's start banner prints only after every refusal has passed; `--help` no longer shows `<bool>` on flags that take no value; the README says a non-editable install from a clone leaves `build/` behind and to delete it before reinstalling; a delegated command (`sextant doctor`, `sextant web`) restores `sys.argv` afterwards.
- Sweep 23 agentic wave (AG89, search parity and Hebrew): the dashboard search says "No hits" where `sextant search` and the MCP tool do (its substring grep answered `لله`, `רגיש` and `💻` when the index found nothing); the grep now runs only when the keyword index cannot answer, says it is a substring search, folds like search and prints `/` paths. A Hebrew acronym is one word across its gershayim or an ASCII or curly quote (`בצה״ל`, `בצה"ל`), so `צה״ל`, `צה"ל` and `צהל` find it behind a prefix and the ASCII-quote query no longer brackets every ל-prefixed word (index format 9: every index rebuilds once). The duplicate scans (files, facts, and the `remember` hint) drop the Arabic/Hebrew prefixes and see emoji the way search does. Open: a query word whose first letter is a prefix letter that belongs to the stem (`לילה`, `בדיקה`) loses it and misses `בלילה`, `הבדיקה`.
- Sweep 22 manual wave (MN78, newcomer + upgrade): ħ, ŧ, æ and œ fold for search too (`hamrun`, `aeroskobing`, `coeur`; index format 8: every index rebuilds once); `sextant verify`, the first command of the documented post-update path, passes the server's one-time index-rebuild lines on to stderr (they went to a log it deleted); `sextant setup` run before `sextant init` says on stderr that the memory root does not exist yet; GETTING-STARTED no longer says most updates leave the tokenizer alone.
- Sweep 22 manual wave (MN76, the dashboard by keyboard in a real browser): Ctrl+K while the dispatch dialog is open no longer sets the two focus traps against each other (a stack overflow, and keys typed into the palette went into the hidden agent instruction); a ticket card, inbox row or task row keeps keyboard focus when its list refreshes (every 8 or 30 s it fell to the page body); the capture scope has the focus ring the MN64 entry promised; Enter on a palette query with no match and a palette command that only switches tab return focus; the palette no longer lists a Watchtower tab that is not installed; the board's cap sentence no longer asks for a project when one is picked, and the cap keeps the newest tickets of a single day (the id breaks the date tie). axe: colour contrast only, both themes.
- Sweep 22 manual wave (MN73, expert): `sextant setup --client hooks --out` no longer drops another install's hooks when a workspace path holds a single quote, no longer adds a second Stop hook when the same Windows workspace is spelled with forward slashes, and an explicitly empty variable (`ATLAS_HOOK_SCOPE= sextant setup ...`) removes a value an earlier run baked in; the weekly report puts each time-budget note under its own scan (the repeated-facts scan's stop was shown under file duplicates, and its partial count as complete); `review duplicates --json`, `--facts` and the dashboard panel say when the MinHash bands ran or a scan stopped early; a ticket dropped flat into `tickets/_archive/` keeps its number reserved; an ambiguous ticket id names each folder. Open: after a project folder is renamed, a new folder with the old name reissues ids.
- Sweep 22 manual wave (MN77, a restored hub): a note the hub wrote itself (its own assistant, `remember`, an editor) never changed the hub's generation, so after a restore every device silently pulled the older copy over it; each fresh manifest now records the corpus hash and a different hash at the same count bumps the generation. HOWTO-sync has a section on what to do after a restore (the parked copy is the OLDER one); GETTING-STARTED's restore line names the state dir.
- Sweep 22 manual wave (MN74, locales): the dashboard search's grep fallback no longer follows a symlink (it showed the text of a file outside the corpus); đ, ł, ø, ð and þ fold for search (`da nang` finds "Đà Nẵng", `lodz` finds "Łódź"; index format 7: every index rebuilds once); a skin-toned ZWJ emoji (`👩🏽‍💻`) is one token and its untoned form finds it; a note over 60,000 characters brackets the whole word in its snippet; two-word key names are redacted (`API key: V`, `secret key: V`, `access key`, `private key`, `client secret`, `clave API`, `API-ключ`, `API anahtarı`, `API 키`, `API कुंजी`, `الرمز السري`).
- Sweep 22 manual wave (MN75, the Stop hook): the mining stage no longer drops the tool calls of a turn holding a raw U+2028 or U+2029 (the sibling of AG84's loader fix); with `ATLAS_CLAUDE_CODE_ROOT` set, a Stop payload whose transcript lies outside it, under another `.../projects` folder, is summarised from that folder with one stderr line saying so, instead of silently summarising another (stale) copy of the session or recording "no turns found".
- Sweep 22 agentic wave (AG83, search across languages): Arabic article and preposition prefixes (`الخادم` meets `خادم`, guarded by stem length so `الله`, `بيت` stay whole) and Hebrew ו/ה/ב/ל prefixes (`השרת` meets `שרת`; a bare מ is left alone, it is usually a participle) are split for search; Persian plurals written without the zero-width joiner meet the joined spelling; emoji, flags, keycaps, ZWJ sequences and skin tones are searchable; snippets show the note's own letters and punctuation (`Straße`, `İSTANBUL`), not the folded index text; the syntax-error fallback folds like the main query. Index format 6: every index rebuilds once.
- `sextant setup --client hooks --out` on Linux and macOS: re-running it replaced, rather than duplicated, the workspace's own Stop entry only on Windows (the unquoted POSIX path was read to the end of the command line); the path parser now honours quotes before or after the variable name and stops a bare value at whitespace.
- Sweep 22 agentic wave (AG80, dashboard accessibility): the tab bar is a real tablist (arrow keys, Home and End move between tabs; one tab stop); every select has an accessible name; the capture and palette inputs show a focus ring; a detail pane takes focus when a row opens it and gives it back on Escape; the command palette focuses its input at once, matches words in any order, keeps Tab inside and returns focus when closed (the dispatch dialog too); the Tickets tab has the project picker its cap sentence asks for (`/api/tickets/projects`); the page has a main landmark and focusable scroll regions. axe now reports only colour contrast.
- Sweep 22 agentic wave (AG81, the Stop hook and setup): re-running `sextant setup --client hooks --out` keeps a hand-added `--env` (setup's own hint told you to add `ATLAS_SESSION_AUTONOMOUS=on`, and the next run removed it); `ATLAS_HOOK_SCOPE` scopes an install's hooks to its own directories, setup warns when it merges a second unscoped install, and its text says one settings file runs every install's hooks; the moved-workspace guard also refuses a missing state dir, and the gate-typo path no longer writes an activity log into it; the facts stage counts turns, not text lines, so one long reply no longer re-runs the model.
- Sweep 22 agentic wave (AG82, sync user experience): the sync client gives verify's URL hints (a redirect to https, a path after the hub address, https to a plain-HTTP hub, plain HTTP to a TLS port) instead of bare 308/404 codes or "no hub answering" while the hub runs; a file edited here and deleted on the hub is the same in `plan` and `sync` (kept, not pushed, never pulled over); a dry run no longer says it parked anything; pairing never issues a token that starts with `-` and `--token -X` still works for old ones; a first sync of 200 files or more prints progress on stderr; `devices` hides revoked rows (`--all` shows them) and `pair` on an active name says to revoke first.
- Sweep 22 agentic wave (AG79, the expert on the sweep 21 fold): a qualifier of up to 60 characters between the password word and its cue no longer hides the value (`the password for the staging database is V`); a value behind a list or quote mark, or after a commented cue line, is masked; the facts prompt carries a cue across turns; a hub restored from a backup is caught even after it has been pushed back to the count a device saw (each count carries a random mark); a push batch that fails half-way reports only its own files, keeping the batches that landed.
- Sweep 21 manual wave, open items: doctor's Backup row reads the log `sextant-backup` writes and knows its success line (it said "never" after a successful backup); GETTING-STARTED says the backup leaves out `logs/` on purpose; the ticket board's cap keeps the most recently updated tickets (it had cut exactly the newest, so a ticket just created was invisible); the header counts read up to 5,000 tasks; memory search results and other fetched content are reachable by keyboard; the fact-level duplicate scan honours `ATLAS_DUPLICATES_BUDGET_SECONDS` too.
- Sweep 21 manual wave (MN70, MN71, MN72, MN69, MN67): task ids, agents, instructions and ticket frontmatter are escaped in the task list, task detail, ticket board and ticket detail (markup sent through the Brain API or a synced ticket file ran in the dashboard); a hub counts its applied pushes and a device that sees a lower count than it last synced (a hub restored from a backup with its pairings) parks every difference as a conflict instead of pulling older notes over newer ones; a device pushes more than 500 changes in batches; a device that syncs with two hubs keeps one base per pairing; the text doctor shows the crash-leftover and conflict-copy hints and knows `.tmp`; a `??` run in a piped fact is refused; the import report survives file names outside the console code page; `.MD` notes are indexed; `reset --state` right after init says there is nothing to clear; the facts stage redacts a bounded slice of each turn, so a long session no longer costs minutes per Stop.
- Sweep 21 manual wave (MN68, locales week eleven): the keyword-line redaction knows the value cue in every language it covers (Italian `è`, Czech `je`, Polish `to`, Finnish `on`, Vietnamese `là`, Indonesian `adalah`, Greek `είναι`, Hebrew `היא`, Arabic `هي`, Thai `คือ`, Japanese `は`, Chinese `是`, Korean `는`, and Hindi `है`, Persian `است`, Japanese `です`, Korean `입니다`, Azeri `-dir` after the value): a letters-and-digits value in that slot is masked in any case (`Natsu2024`, `blue7horse42` had leaked in 18 languages, into the search log and the facts prompt); outside a value slot only a long mixed-class run is masked, so `Python3.11`, `OAuth2.0`, `Argon2id` and `GPT-4o-mini` on a line that mentions a password word stay; a value on the next turn (`USER: V`) or with a trailing comment is masked; a value on the line after `password is` keeps no name exemption; key names are no longer matched inside Arabic and Hebrew words; the search log redacts far more of a long query before its cut; the remember-time duplicate hint reads Greek, Arabic, Hebrew, Thai, Hindi and Vietnamese facts.
- Sweep 20 manual wave (MN61, the expert's eleventh sitting): the autocommit lock gets the summarizer lock's fixes (breaking a dead owner's lock is re-checked under a guard, a failed release is retried, a pending-delete error waits instead of writing unlocked, waiters back off with jitter): four concurrent writers no longer produce "another writer held the lock for 30 s" notes or two committers at once; a write a peer's commit already carried is not reported as "not auto-committed"; a state dir that refuses writes is named instead of blamed on another summarizer run; `project_state_tool` kills the whole process tree of a hung `docker compose ps` instead of leaving it running.
- Sweep 21 agentic wave (AG74, crash durability): a hundred kills each during remember (CLI and MCP), import, sync, the index rebuild and `reset --state` never tore or lost a note; what crashes left behind is now handled: temporary files (`.w-tmp`, `.imp-tmp`, `.v-tmp`, `.tmp`) never cross sync (a killed write's copy had been pushed to every device) and doctor names them; an empty or torn lock token is treated as a dead writer after two seconds instead of a 30-second wait blamed on another writer; `sextant init` writes its scaffold atomically, repairs a zero-byte file on the next run and says a full disk in one sentence instead of a traceback; import accepts `reference:<topic>` like remember.
- Sweep 21 agentic wave (AG73, the expert's twelfth sitting): three dashboard routes (ticket detail, task detail, session) escape the id they echo in a "not found" fragment (script in the id ran in the dashboard's origin); `reset --all` and `uninstall --all` check the corpus target, junctions included, before touching the state dir (with a junction corpus the state was removed and then the corpus refused); a token revoked mid-sync stops the push and conflicts passes too and skips the check-in; the cheap snippet maps folded positions back to the stored text (CJK terms and length-changing case folds); dispatch normalises ids like its sibling routes; a Word+digits value after a value cue (`is`, `lautet`, `:`) is masked (`Summer2024`, `Admin1234`) while product names elsewhere stay; the next-line value rule skips blank and fence lines and does not chain from an already-redacted line; typing a space in the command palette no longer closes it.
- Sweep 22 agentic wave (AG84, performance): on a corpus whose notes share one vocabulary the file-level duplicate scan takes its candidates from MinHash bands once the exact prefix walk would touch more than 8 million posting entries (2,500 / 5,000 / 10,000 / 20,000 notes: 2.0 / 7.1 / 25.9 / 99.8 s before, 2.1 / 4.4 / 9.7 / 21.3 s after, the same pairs at every size); similarities stay exact, a pair at the threshold is found with probability 99% or more, the CLI and the weekly report say when the bands were used, `ATLAS_DUPLICATES_EXACT=on` forces the exact scan; ticket creation remembers the highest number while the project and archive folders are unchanged (8,000 creates in one process: 139 s before, 22 s after); the Stop hook's summarizer decides "nothing new" from the bytes written since the last Stop (a 95 MB session: 1.5 s and 363 MB per reply before, 0.4 s and 38 MB after, for the summarizer; the facts and mining stages still read the whole file) and no longer walks the transcripts tree when the payload names the file; a turn holding a raw U+2028 or U+2029 is no longer dropped; the first search that builds or largely re-indexes the index says so on stderr and in the MCP result (`index_rebuilt`).
- Sweep 21 agentic wave (AG75, scale, part two): the duplicate scan stops at a time budget (`ATLAS_DUPLICATES_BUDGET_SECONDS`, default 60) with the strongest pairs found so far, and the CLI and the weekly report say so (20,000 notes with a shared vocabulary took 250 s and 3 GB; the dashboard's curation panel never finished at 5,000).
- Sweep 21 agentic wave (AG75, scale): tickets parse their frontmatter with the C YAML loader (listing 5,000 tickets spent 9.9 of 10.9 s in the pure-Python one); the ticket board renders at most 500 tickets and says how many more a project or status filter would show (5,000 tickets made a 3 MB response and a page that took 55 s to settle).
- Sweep 21 agentic wave (AG76, every client config): one refused piece no longer fails every piece (`--client hooks` stays JSON on stdout with a quote in the workspace path; WSL lines that print are not failures); `--client codex --out` appends the TOML table to an existing `config.toml` after a backup instead of replacing it with a shell line; `--json` no longer turns off the `--out` merge (it had wiped `permissions` and the user's own hooks); `--name` refuses a dot (Codex read it as a nested table and dropped the whole config); a UTF-16 target gets a sentence; a second install's hooks merge keeps the first install's hooks.
- Sweep 21 agentic wave (AG78, backup, restore and moving machines): a device whose base was made with another pairing no longer pulls a restored hub's older notes over its own newer ones (every difference is a conflict, your copy kept); the Stop hook with a moved workspace writes nothing and says so instead of growing a new corpus at the old path; doctor names a sync tool's conflict copies (`name (1).md`); GETTING-STARTED says which parts of the state dir are not derived (the hub's pairings, transcripts), to restore into an empty folder, and that a moved workspace needs `sextant setup` again.
- Sweep 21 agentic wave (AG77, the docs truth audit): the `ATLAS_DISABLE_*` stop-hook opt-outs take `on` like every other switch (with `on`, transcripts were still mined and sent to the model); the summarizer reads `ATLAS_MODEL_SUMMARIZER_PROVIDER` as documented, `anthropic` means Claude, and an unsupported value runs Ollama only with a sentence instead of a silent cloud fallback; default-on switches turn off for `no` and `0` too; twelve number variables are refused with a sentence instead of a traceback; the Map tab probes the ports `ATLAS_MCP_PORT` and `ATLAS_SYNC_PORT` name; the clock line's day markers compare with the lead zone; `sextant components` no longer calls Telegram ready on a token the bot does not read; CONFIGURATION, README, HOWTO-litellm and HOWTO-ntfy-control corrected where they disagreed with the code.
- Sweep 20 manual wave (MN64, the dashboard on day eleven): Dispatch to Brain on a ticket id two projects share is refused with the choices, the button sends the qualified id, and a status that did not change is said instead of "ticket set to in-progress"; every tab, task row and ticket card is reachable by keyboard (Enter or Space), and the command palette opens Map, Operator, Inbox, Services and Watchtower; "done today" counts the local day (west of UTC it read 0 every evening); the quick-capture list no longer offers the owner's own project; a ticket-detail error shows the server's sentence; the sign-in page is readable on a phone, declares its language and says when the key given was wrong; the capture scope keeps a focus ring.
- Sweep 20 manual wave (MN66, the newcomer and the upgrader): a search for a common word in a very large note no longer takes minutes (FTS5 built a snippet over every hit; notes over 60,000 characters get a cheap snippet instead); `reset --all --yes` checks the state step before it wipes the corpus (it wiped the corpus and then refused the state); `reset --state --yes` run twice says there is nothing to clear; the dry-run import counts a CRLF note after normalising its line endings, like the write; the ChatGPT and claude.ai imports' cap counts the note, not the frontmatter; a byte-order mark before a piped confirmation path is ignored; `sextant -h` is help; `sextant-mcp --port` names ATLAS_MCP_PORT; `search -n` above 50 says it is capped.
- Sweep 20 manual wave (MN65, the self-hoster's eighth round): identical bytes are never a sync conflict (two overlapping syncs from one device parked 150 byte-identical copies on both sides); a token revoked mid-sync stops the run with one sentence instead of one 401 line per file; device names refuse invisible format characters, `.` and `..`, trailing dots, Windows device names and NFD duplicates; two peers whose names slug alike get distinct inbox folders; a zero or negative `ATLAS_SYNC_TIMEOUT` falls back to 120; verify's HTTP-to-HTTPS hint quotes the server's Location instead of keeping the http port; on Windows the taken-port check also sees a program listening on 0.0.0.0.
- Sweep 20 manual wave (MN63, the Stop hook on day eight): a day log saved with a byte-order mark (PowerShell 5.1 `Set-Content -Encoding UTF8`, Notepad's UTF-8 with BOM) is refreshed in place instead of gaining a duplicate entry at every Stop; a control character in `session_id` is dropped (a NUL crashed the hook); the hook's messages are UTF-8 when piped and print paths plainly; a payload in the wrong encoding is named as such, with the PowerShell fix; two workspaces sharing one state dir no longer block each other's summary or facts; GETTING-STARTED describes PowerShell 5.1's real pipe failure.
- Sweep 20 manual wave (MN62, locales week ten): the keyword-line redaction pass normalises before it compares (NFKC, then casefold, then marks and tatweel out), so uppercase Turkish, half-width and full-width words, NFD Korean and Japanese and Arabic with tatweel are caught; Azeri, Danish and Swedish words are covered on all-ASCII text; a value on the line after `password is below` is masked; product names such as `Windows11` or `iPhone15-on` on a password line are left alone (35 of 69 ordinary sentences had been mangled); Turkish `ı` no longer matches the ASCII value class; Turkish status words are not values. Search folds Greek tonos and dialytika, capital `ẞ` and Azeri `ə` (index format 5: every index rebuilds once); the Thai bigram fallback recomposes sara am like the index; `review duplicates --facts` normalises like search; the remember-time duplicate hint reads words of every script.
- Sweep 20 agentic wave (AG67, the expert's tenth sitting): the summarizer's write lock really keeps writers apart on Windows (a failed release was swallowed, breaking a dead owner's lock was check-then-unlink, and any other OSError meant writing with no lock at all); a refresh no longer cuts an entry at a session heading quoted inside a code fence; the blank-line fold leaves fenced blocks alone; `project_state_tool` no longer hangs the stdio server when `docker compose ps` hangs; the per-session lock is released only by its owner; every ambiguous-ticket refusal names the choices, per thread.
- Sweep 20 agentic wave (AG69, the Stop hook on day seven): the hook reads its payload as bytes (UTF-8 or UTF-16 with a BOM), so a transcript path with an accent is no longer refused under a default Windows Python; a payload that cannot be read is refused instead of summarising the whole day; a transcript path at a drive root is refused instead of scanning; the facts stage really gives up after three failures; an absurd pid in a lock file no longer crashes the writer.
- Sweep 20 agentic wave (AG71, the self-hoster's seventh round): `sextant verify` names a missing, empty, directory or non-PEM `SSL_CERT_FILE`, suggests https when a TLS port resets a plain-HTTP connection or redirects to https, and names `/mcp` for a 405 at the root; `sextant web` prints its banner only when it will start; the hub refuses a taken port with a sentence naming `ATLAS_SYNC_PORT`; the Dashboard's Recent Tasks panel is reachable on a phone; device names are validated (no empty, control characters, separators or case-only duplicates); `ATLAS_SYNC_TIMEOUT` (default 120 s) replaces the fixed 30 s client timeout.
- Sweep 20 agentic wave (AG72, the newcomer, locales and upgrade): a last structural redaction pass masks secret-shaped tokens on any line that holds a password word in about forty languages, marks and joiners ignored (qualified prose had leaked in nine languages, English included); a `?` at the start of a word or a lone `?` in a piped fact is refused; `doctor --strict` fails before init; `reset --state` recognises a stock state dir and clears the search index; the import cap counts the note, not the frontmatter it adds; Turkish dotted and dotless i fold for search (index format 4: every index rebuilds once).
- Sweep 20 agentic wave (AG70, an agent over stdio and HTTP on a git corpus): autocommit commits only the note it wrote (a bare `git commit` took the whole index, so a file the user had staged by hand was committed under Sextant's message); autocommits are serialised by `.git/sextant-autocommit.lock` and git gets 30 s instead of 5 (a killed commit had left `index.lock` and `HEAD.lock` behind and later writes reported success without committing); every skipped or failed autocommit is returned as `autocommit_note`; the unmerged-path check re-reads git when the index changes; an ambiguous bare ticket id names the qualified ids over MCP and in `atlas-tickets show`/`status` too; tickets are written with LF; a decision's project refuses path shapes; the budget meter honours `CLAUDE_CONFIG_DIR`. `sextant verify` no longer raises a raw connection-reset error when a server closes after an error status.
- Sweep 20 agentic wave (AG68, the redaction red team's third wave): the facts prompt redacts before it cuts the transcript (a key before the cut sent its value to the model bare) and sends nothing when redaction fails; TOML triple-quoted values, YAML anchors and core tags before a value, YAML double-quoted values folded over two lines, JSON values with escaped quotes, XML CDATA, Terraform variable defaults, `--password-stdin` pipes, glued `curl -uuser:pw`, `az login -p`, prose forms in Vietnamese, Indonesian, Turkish, Polish, Ukrainian, Greek, Hungarian, Swahili and Tagalog, curly and corner quotes, soft hyphens and zero-width spaces inside a value, full-width text, `I set the password to V` and `the client secret is V` are masked; a URL after `-U` keeps its host.
- Sweep 19 agentic wave (AG66, stdio on a git corpus, upgrade, newcomer): a dry-run import lists the notes `--yes` would cut under `truncated`; the sign-in page's title says "sign in"; the modify/delete refusal says `git add` keeps the file and `git rm` deletes it. (AG66's two MAJORs, the gitsafe probe inheriting stdin and the config hardening failing open on its timeout, were the MN59 fix already shipped in 3a4a879.)
- Sweep 19 manual wave (MN56, the dashboard on day ten): a bare ticket id that names tickets in several project folders is refused with the qualified ids to choose from (a status change had rewritten whichever file the walk met first); the auth-failures table shows the source first and the time to seconds (the microsecond time column had filled the card on a desktop); the port check runs before the start line is logged; the chat error names `sextant-brain` like the panels; the Map tab's refreshed stamp hides below 412 px.
- Sweep 19 manual wave (MN57, the Stop hook on day six; MN60, the newcomer's re-run): the write lock's owner refreshes it every fifteen seconds while writing and a lock whose owner process is gone is broken at once (a 130 s hold had been broken as stale and lost an entry; a dead owner had blocked every Stop for two minutes); the per-session lock carries its pid, is broken when that process is gone, and a skipped run is recorded (a killed summarizer had blocked its session for fifteen minutes with no trace); a payload with a byte-order mark parses; a refused transcript path is named on stderr and in an event instead of falling back to a full scan; a dry run writes no failure counter; the day log no longer accumulates blank lines; `sextant web --port` says to set `ATLAS_WEB_PORT`; the sign-in page is headed "Sign in"; a `?` between letters in a piped fact is refused like a run of them.
- Sweep 19 manual wave (MN59, the self-hoster's round six): gitsafe's own `git config --list` probe, which runs before every hardened git call, no longer inherits the MCP server's stdin (the real cause of the five-second stall on every stdio write into a git-tracked corpus, fifteen with autocommit; MN53's fix had reached the callers only); `sextant verify` names a missing or unreadable `SSL_CERT_FILE` instead of calling the certificate untrusted.
- Sweep 19 manual wave (MN55, the expert's ninth sitting): the day-log rollback takes its snapshot under the write lock and never writes after a lock timeout (it had read the log before the lock and written that stale copy back after a timeout, erasing the live writer's entry), and updates.txt rolls back with it; the end-marker search stops at the next session heading (unbounded, it reached a later duplicate entry and deleted the entry between); a cut-off PGP key whose armor starts with `Comment:` or `Hash:` is masked again; a capitalised word followed by more words (`password: Dragonfly for both boxes`) is a secret, only a lowercase word is prose; `/usr/bin/mysql -pV`, `./mysql`, a quoted `"mysql ..."` and a Windows path mask; the facts stage gives up after three failures at the same transcript length like the summarizer; prepositions of place and direction and the personal pronouns count as content in the rewording rule (`to Postgres from MySQL` and `they` for `we` had been dropped); joiners between Indic letters are dropped from index text and query (`राम` meets its ZWJ spelling again, Persian ZWNJ stays a separator) and the duplicate scan agrees; an all-capital CLI value is a secret unless it is a short or underscored metavariable; a folded `Authorization: Bearer` header is masked; only a value that is all x's is a placeholder; a non-ASCII value with a digit is a secret; an unquoted subscript key skips identifier values only; `sextant verify` tells a closed connection from a TLS alert and gives the IP advice only for an IP; `#1 priority` keeps its hash; the dry run says "Would write".
- Sweep 19 manual wave (MN58, the non-English user's week nine): `the password for the server is V`, `Passwort für den Server: V`, `mot de passe du serveur : V`, `contraseña del servidor: V`, `senha do banco: V`, `пароль от почты: V`, `رمز عبور سرور: V`, `הסיסמה לשרת: V`, `รหัสผ่านเซิร์ฟเวอร์: V` and the adjective-after-noun forms (`كلمة المرور الجديدة: V`, `รหัสผ่านใหม่: V`) are masked (a qualifier between the key word and the value had defeated every rule, English included); the prose rule covers `كلمة المرور هي V`, the Persian suffix pronouns (`رمز عبورم V است`), Thai `ของคุณ`, bare German `Passwort lautet V`, `das Token ist V`, French `c'est` and `le jeton est`, Spanish `mi token es`, Hebrew `הטוקן שלי הוא`, Chinese `我的令牌是` and curly quotes; the bare Russian and Portuguese prose lines are really gone (an earlier edit had missed them); `Passwort: abgelaufen`, `mot de passe : expiré`, `senha: expirada`, `contraseña: caducada` and their siblings are status words, not secrets; search folds `ё` to `е` and `ß` to `ss`.
- Sweep 19 (AG65, the remote operator behind Caddy): `sextant verify` names a TLS alert as a refused handshake (an IP address the certificate does not name) instead of calling the server plain HTTP, ends no hint with a colon, and suggests `https://` first for a scheme-less URL; the sync hub names each locked client once per window with the dashboard's five-per-peer cap and summary line; the dashboard's auth-failures table scrolls inside its card.
- Sweep 19 (AG64, summarizer sixth sitting): the Stop hook no longer passes `--skip-similar 0.8` to the facts stage (that whole-note gate dropped `room B` to `room C` before the per-line rule ran); a waiter that times out on the write lock skips this Stop's write (retried next Stop) instead of breaking a live writer's lock and writing unlocked (a slow holder's stale copy had erased another session's entry), and a lock is broken only once it is 120 s old; a failed `updates.txt` write rolls the day log back so the session is not left "done" with its updates entry missing; the end marker is found before any quoted `## ` line in the body and no item starts a heading; a run that fails without writing an entry (one rejected chunk, every chunk rejected, a junk reduce reply) stops calling the model after three failures at the same turn count; a partial entry in a session under six turns is retried; the summarizer reads the transcript the payload names instead of every transcript under the root (a 200 MB sibling file cost 70 s per Stop); a derived transcript root must look like `.claude/projects` (a payload could choose the scanned tree); the dry run prints the entry it would have written into its stamped log; a second workspace on a shared state dir no longer duplicates the updates entry; the hook's `--help` is rewritten.
- Sweep 19 (AG61, the expert's eighth sitting; AG62, redaction eighth sitting; AG63, search quality across scripts): the search index lists Sinhala anusvara and visarga, the Malayalam, Bengali, Tamil and Kannada length marks and the Tibetan subjoined letters as token characters (`ලංකා` had met `ල කා`, `കൗമാരം` had split, Tibetan stacks had conflated) and no longer lists the joiners (Persian `کتاب` finds `کتاب‌ها` again and `राम` finds its ZWJ spelling); the duplicate scan's word regex gains the same marks; a passphrase such as `Tr0ub4dor&Rising` after `my password is` is masked again (the English-suffix veto applies to all-letter words only); `RUN mysql -u root -pV`, `run: mysql ...` and `- mysql ...` mask again; a `.netrc` line keeps its indentation; `XXXX` is a placeholder like `xxxx`; the bare Russian and Portuguese prose forms (`мой пароль V`, `meu token V`) are no longer rules (they masked identifiers); a lesson with a newline is one line like every other item (it had left orphaned headings and end markers); the Pending line says "retried when the session grows" once the cap is reached; every git call goes through gitsafe (three raw calls had run a corpus repo's `core.fsmonitor`); the write lock is owned by pid and only its owner releases it, stale after 120 s; the dry-run block does nothing when autosummarise is disabled and its log starts over past 1 MB; the port check does not set SO_REUSEADDR on Windows (it bound beside a live listener); the guessed-command redirects accept arguments (`sextant save "a fact"`) and are registered before the module's main; `status` is the components alias, not a redirect; the facts rewording rule treats tense, modality, quantity and direction words as content and requires the content words in the same order; AG62's redaction patch: a PEM header mentioned in prose no longer swallows the text, `Bearer authentication` in prose is not a token, a `Password:` prompt no longer eats the next line's first word, label sentences in fourteen languages (`密码：必须至少包含八个字符`) are left alone, quoted placeholders and `$VAR` are skipped, `config.secret` and URL userinfo prose are code, `--token TOKEN` and `curl -u $USER:$PASS` usage text are placeholders, ordinary cookies stay; and it masks subscript assignments (`os.environ['DB_PASSWORD'] = 'V'`), `master_key`/`encryption_key`/`signing_key`/`hmac_key`/`jwt_key`/`license_key`, bare JWTs and `ya29.` tokens, forty command-line shapes (`openssl -pass pass:`, `keytool -storepass`, `smbclient -U u%V`, `redis-cli -a`, `vault login`, `aws configure set aws_secret_access_key`, `htpasswd -b`, `zip -P`, `sqlcmd -P`, `ldapsearch -w`, `cmdkey /pass:`, `setx`, `ConvertTo-SecureString` ...), `redis://:V@host`, Oracle JDBC, Java `setPassword("V")` and the Persian `شما` possessive.
- Sweep 18 manual wave (MN50, the dashboard on day nine): the Memory search box takes its own row at every width (it was 26 px wide beside four buttons on a desktop); the ticket, task and inbox lists keep their width through tablet portrait (at 641 to 768 px the detail pane had taken the whole row and the list collapsed to nothing); the routing panel names the Brain URL and how to start it when the Brain is dead; a locked-out client refused at the chat socket's handshake is named in the log like one refused over HTTP.
- Sweep 18 manual wave (MN52, the non-English user's week eight): Thai and Lao sara am are recomposed after normalisation, so `น้ำ` no longer meets `นา` and snippets show the note's own letters; `API-Schlüssel`, `Geheimnis`, `คีย์ API`, `กุญแจ API`, `एपीआई कुंजी`, `कूटशब्द`, `מפתח API`, `קוד גישה`, `توکن`, `کلید API`, `رمز عبور` (with a ZWNJ too), `گذرواژه`, `رمز` and `سر` are key names; the prose form is masked in the word orders Thai, Hindi, Arabic, Hebrew and Persian use, in bare Russian (`мой пароль V`), German `lautet` and Portuguese `meu token V`; the facts dry run names near-duplicates with the same threshold `--auto` uses; the Memory search box keeps a width beside its buttons on a desktop.
- Sweep 18 manual wave (MN49, the expert's seventh sitting; MN51, the Stop hook on day five): the search index keeps the vowel signs and other marks of the Indic and South-East Asian scripts inside their tokens (unicode61 had split every Devanagari word into its consonants, so `दिन` matched `दान`; the changed tokenizer rebuilds every index once); the day-log entry ends with the end marker too, so a line typed under it survives a refresh; a partial entry is retried at the next two Stops at most, then waits for new turns (an unsummarisable chunk had cost a model call per reply for ever); the facts stage treats a proposed fact as a rewording only when the tokens that differ are function words (`room B` to `room C` had been dropped); dotted XML property names such as `spring.datasource.password` are masked; `AccountKey=xxxx...` and other placeholders are left alone by the Azure and webhook rules; the `.netrc` rule matches a netrc line, not prose about a login page; the `mysql -p` rule needs the command itself (`find -name '*.mysql' -print` had lost its `-print`); a quoted prose word after `the token is` is not a secret; the duplicate scan uses bitsets up to 131,072 shared tokens and folds Arabic and Hebrew points like search does (a pointed copy pairs with its plain one again); a crashed writer's lock is broken after the wait instead of stalling the next Stop too; an atomic write retries a Windows sharing violation; the unmerged-path cache follows the writer's root; `ATLAS_SUMMARIZER_DRY_RUN=on` is dry (the facts stage is skipped, the child's output goes to `<state>/logs/summarizer-dry-run.log`, an event records it); an empty stdin payload is refused instead of summarising every transcript of the day.
- Sweep 18 manual wave (MN53, an agent over MCP and two people through git): git children started by the MCP server never inherit its stdin pipe (on Windows every write into a git-shared corpus had hung five seconds and the unmerged guard then failed open, so the write landed in the conflicted file); a refused write re-checks git on the next call (`git add` then a write within two seconds had been refused again); the umbrella `sextant doctor --strict` exits 1 like `sextant-doctor --strict` (it printed FAIL and exited 0); `sextant verify` never follows a redirect (urllib had carried the bearer token to the redirect target) and names the Location, names a non-TLS answer however OpenSSL words it, and tells a scheme-less URL to add `http://`; the Stop-hook writer refuses a day log git holds as unmerged; the same-file duplicate check ignores case; ARCHITECTURE's rows for `memory_search_tool` and `tickets_open_tool` say what they return; GETTING-STARTED says dot-folders are skipped by `import`.
- Sweep 18 manual wave (MN54, the newcomer's first hour): `sextant install`, `save`, `store`, `recall`, `list`, `forget`, `update` and `status` answer with the command meant (`install` had suggested `uninstall`); `sextant web` on a taken port says so and names `ATLAS_WEB_PORT` before uvicorn starts; the first visit to the bare dashboard URL no longer calls itself an expired session; `sextant review report` before `init` refuses instead of writing a clean-looking report; the uninstall report names the curation report; the README's activate line covers Git Bash and its priming sentence says what the hook injects.
- Sweep 18 (AG56, AG57): `memory_remember` reports `possible_duplicate` when the same fact already stood in the note it wrote to (a retry after a timeout had stored fifty copies with no warning); it refuses a path git holds as unmerged (a modify/delete or add/add conflict without markers) and says when the autocommit was skipped for an open merge; `sextant doctor` lists a marker note once, flags notes that repeat a frontmatter key, and `--strict` fails on unresolved conflicts; the Stop-hook writer refuses a day log that holds conflict markers; `memory_remember_decision_tool` and `memory_anti_remember_tool` cap their text like their siblings; the MCP server answers `/mcp/` with 404 instead of a redirect that echoed the Host and dropped TLS; `sextant verify` refuses non-HTTP schemes, names a plain-HTTP server behind an `https://` URL, a redirect, and an HTML page that is not an MCP server; `sextant import` writes LF bodies from a CRLF vault; the capped `review duplicates` footer says what to do.
- Sweep 18 (AG59, the dashboard on day eight): a page the Stop button ended sends nothing at all afterwards (the `/events` reconnect and the facts-badge poll had kept going); a forwarded address that is itself loopback, from a proxy on this host, is the operator and is never counted (the operator through a same-host proxy had been locked out; a forwarded loopback behind a listed proxy elsewhere stays counted); `[::1]` and `::ffff:127.0.0.1` are loopback; the lockout WARNING names each locked client once per window (five per peer, then one summary line); the Brain chat names the unreachable Brain instead of an empty `Error:`; phone layout: the status header in a two-column grid (277 to 162 px), the Memory search box full width, the Sessions tab inside the viewport, the Map drawing visible; a stripped optional tab no longer blanks the page; the mixed-line-ending toast says what a save does; the Stop confirm names Sextant.
- Sweep 18 (AG60, the expert's sixth sitting): combining marks stay inside their words in one word regex shared by the search index, the duplicate scan and the facts stage (deleting them had merged different Hindi words into a false 1.00, and the facts stage had never been fixed); `PASS=`/`export PASS=` mask while `pass:` in prose does not; `renderPass:`, `firstPass:` and the other render-graph words are not key names and `--compass=` is left alone; the Arabic key names match across tatweel and the hamza marks and Hebrew `סיסמא` is a name; the search index's format pre-check runs under the (now re-entrant) rebuild lock and fails open on a read error (four concurrent searches had each rebuilt in full); session-log fences are tracked by character and length like CommonMark; `ATLAS_SUMMARIZER_DRY_RUN=on` is honoured by the hook and its `--help` names the right command; a garbled payload's recorded reason matches stderr; doctor cuts the env line as well as the Gate line, with an ASCII ellipsis; two more monotonic-zero sentinels in the Brain; the Brain panels say how to start it; CONFIGURATION no longer claims `REQUESTS_CA_BUNDLE` is read.
- Sweep 18 (AG58, summarizer fifth sitting): a chunk whose reply is unusable is recorded (`summarizer_chunk_rejected`), never embedded in the reduce prompt, named in the entry's Pending line and retried at the next Stop (it had been dropped silently, with the prompt's placeholder in the entry); the echo check counts whole template lines of either prompt (six or more) instead of five phrases, so a reply that quotes a prompt phrase is accepted and a reduce reply that is the schema block is refused; placeholder strings are stripped from real replies; the refusal reason names what was wrong and what to do; the map prompt sends no part number (cached replies are position-independent); the entry template ends with an end marker so a hand-written line after it survives a refresh; an emptied old-day log is removed after a midnight move; a proposed fact is skipped when a line of the note already says it (per-line Jaccard, `ATLAS_FACT_NEAR_DUP`); concurrent Stops on different sessions share one write lock for the day log and `updates.txt` (four at once had lost one entry with a PermissionError the hook discarded) and a write failure is recorded before it is raised.
- Sweep 18 (AG55, redaction seventh sitting): the leak list that six sittings carried is closed: YAML block scalars with CRLF, inside a list item or after a blank line; Kubernetes `- name: API_TOKEN` / `value:` pairs; `.netrc`, `.pgpass` and `.npmrc` `_authToken` lines; XML `key`/`value` attributes and `<entry key>` elements; PHP and Ruby `=>` rockets; escaped JSON; `**Password:** V` and Markdown table cells; Cookie and Set-Cookie headers; Slack and Discord webhooks; Azure `AccountKey`, `SharedAccessKey`, `SharedAccessSignature`, `client_secret`, `sig`; `mysql -p`, `docker login -p`, `sshpass -p`; `npm_`, `SG.`, `dop_v1_`, `pypi-`, `whsec_`, `rk_live_`, `shpat_` tokens; Russian, German, French, Spanish, Portuguese, Turkish and Persian key names; the prose form `my password is V` in those languages when the value looks like a secret; a lowercase passphrase after `my password:` at the end of a line is masked while `The token: refreshing the page` is not; placeholders (`<your-password>`, `{{ }}`, `${ }`, `%X%`, `xxxx`) are never masked. Each rule is gated by a substring test; the whole pass costs about one second per megabyte on hostile shapes (it was half that).
- Sweep 17 manual wave (MN48, performance round seven): the duplicate scan uses bitsets only while the shared vocabulary is at most 16,384 tokens and falls back to set intersection above it (on a 100,000-word vocabulary the bitsets took 77 s and 2.3 GB against 60 s and 411 MB), and each note's bitset is built in a bytearray; key names after nine or more dash segments mask again; the convergence panel is cached like the other Memory panels; the dead-peer breaker holds a host for 10 s instead of 20; the startup warning no longer names the exception type.
- Sweep 17 manual wave (MN44, MN45, MN47): the chat socket stops retrying on a page the Stop button ended (its handshakes locked the remote user out after a restart); `ATLAS_WEB_PANEL_CACHE` follows the on/1/true convention; an unreadable `SSL_CERT_FILE` is named by the sync client instead of a traceback; `sextant doctor` shows `suggest_facts_skipped`; a Stop payload that is not JSON is refused with a sentence instead of summarising the whole day; GETTING-STARTED's hand-test recipe says the `session_id` must be the transcript's own.
- Sweep 17 manual wave (MN43, the expert's fifth sitting): the mid-sentence prose rule reads a bounded window (it was quadratic on a long single line: 26 s on 256 KB); `--secret-key=`, `-Dpassword=`, `-ApiKey:` and other dashed flags are masked again; `dbPass`, `adminPwd`, `PGPASS` are key names again and only the English words (`bypass`, `compass`) are skipped; the dashboard's unchanged-note check over 1 MB is live (the clause had been inside a comment); the index format tag is `3` and the search path honours it; Hebrew maqaf, paseq and sof pasuq are no longer folded away; the duplicate scan's token table holds bit indexes (its memory was quadratic: 799 MB on 98,000 tokens); the breaker clears on any answer; the Brain-not-running panels name `ATLAS_BRAIN_URL`; one quoted prompt phrase is not an echo; `~~~` fences and a fence at the file start are recognised; two updates entries without a blank line between keep the second's rule; doctor cuts a long gate value.
- Sweep 17 manual wave (MN46): the index format tag is honoured on the search path (an upgrade now re-indexes once at the first search; it had been read by `sextant-fts-rebuild --if-stale` only); the duplicate scan folds combining marks and splits Thai-like runs (vocalised Arabic and Hindi notes had shattered and scored 1.00); token, API-key and secret names in Arabic, Hebrew, Thai and Hindi are masked and the Arabic and Hebrew names match with vowel marks between their letters; `remember` names the locale on a codec error in every branch; the similarity note and `--skip-similar` see every script and a dry run says which facts `--auto` would skip; the editor and snippets carry `dir="auto"` for right-to-left text.
- Sweep 17 (AG49, AG50, AG51, AG52): a `key: value` secret at the start of its line is masked again (the prose rule had unmasked YAML, INI and compose values), `bypass =`/`compass =` are not secrets, a YAML block scalar mask keeps sibling entries, the Arabic, Hebrew, Thai and Hindi words for password and `暗証番号`/`비밀키` are recognised, `[::1]` is an address; the chat WebSocket stops reconnecting on a dead session (each retry had counted as an auth failure and locked the remote user out) and a draft on a hidden tab counts as unsaved; a root-level ticket is named by its bare id even when a folder holds the same id; only a reply shaped like a chunk summary and not an echo of the prompt is cached (a JSON list crashed, JSON junk and echoed prompts were cached), items and titles are one line each, a quoted heading-plus-marker inside a code fence and a hand-written `NOTES:` line survive a refresh; doctor prints unmerged git paths in text, reads them NUL-separated, shows facts-stage events and names a bad gate value; a missing facts script and a payload without a session id leave a trace; `[1, 2, 3]` is a junk facts reply; the hub logs one lockout per peer; the sync client sanitises the hub's text; the exact fact dedupe and the duplicate scan tokenise every script (a fact with no ASCII was never "already there"; unrelated non-Latin notes scored 1.00); Thai, Lao, Khmer and Burmese runs are searched like CJK, Arabic/Hebrew marks are folded, and the index carries a format tag so the change re-indexes every note; `remember` in a C locale names the locale; `--check` refuses a dev build of a released version; the dashboard's peer probes share a 20 s circuit breaker (thirteen panels paid 1.2 s each per poll and stalled /health), the phone ticket list shows titles, tapping a ticket scrolls to its pane, an unchanged note over 1 MB is "No change". Performance (AG54): the duplicate scan compares notes as bitsets (`review report` on 5,000 notes was 148 s with the set intersection; a proof of concept ran in 16 to 44 s), every peer client and the Ollama client share one TLS context (building one per client cost 0.43 s on the dashboard's event loop, 27 times a page cycle), the summarizer keeps its chunk cache when a later call fails, dash-dense text redacts in under a second per megabyte, and a refused Brain connect says "not running" instead of a timeout name.
- Manual wave 16 (MN37, MN38, MN41, MN42): redaction masks quoted values of any length (an 837-character JWT leaked), unterminated quotes, `pwd=`/`DB_PASS=`, `--db-password`, `curl -u`, `Authorization: Token`, YAML block scalars and XML elements, leaves code expressions (`token = tokens[0]`) and `PWD=/path` alone, and the full-width pass is one join (97 s per MB before); a forwarded value that is not an IP is its own bounded source (it had switched the throttle off) and a port suffix is dropped; the sync hub has the proxy-flood rule and its audit names the forwarded device; the dashboard stops every poll when a dead session meets unsaved text (the 401s locked remote users out), ticket refs fall back to the bare id for root-level and moved tickets, the Memory tab stacks and the tab bar wraps on a phone, the ticket list hides the project column there, effort XL; a summary refresh removes only an entry whose heading is followed by the marker line and stops at the next entry (hand-written text was deleted); `_norm_fact` keeps combining marks and comparison signs; a plain-English "no facts" reply is an answer; weekly synthesis unpacks the candidates tuple; the sync client prints the hub's denial reason and names a certificate problem; doctor lists unmerged git paths; `atlas-tickets create` refuses a bad project with one sentence; `atlas-suggest-facts` output is pipe-safe; `review report --scope` has help and a hint; dev builds advance to the next patch once the current version is tagged.
- Performance (AG48, 5,000 notes): the duplicate scan bisects its postings and raises its working threshold to the cap's weakest pair (`review report` and `review duplicates` were 135 to 149 s); the JSON curation-report endpoint uses the panel's isolated worker and cache (it ran in-process and stalled search); the summarizer caches chunk summaries per session and re-runs only changed chunks (a 5,000-turn session paid 78 calls per refresh); untagged-scopes is cached.
- Dashboard: every ticket action carries `project/ID` (two projects with the same id acted on the wrong ticket); the form sets `requires`, `verified` and `effort`; a browser opening `/` with a dead session sees the expired page; an expired session never discards typed editor text; a lone-CR note is a no-op save; Brain Chat uses `wss://` behind TLS; the services cache clears after an action; detail panes stack on a phone.

### Contributor entries

(one bullet per change: what changed, for whom, PR number)

**Post-flip sweep 13, agentic wave (2026-11-13, the first wave against the public repository)**: the HTTP MCP server now honours `ATLAS_MCP_ALLOWED_HOSTS` and turns the Host check off on a wider bind (the SDK's DNS-rebinding guard answered 421 to every documented remote route: Caddy, cloudflared, LAN); an MCP caller can no longer claim `human-direct`/`human`/`telegram` provenance (it is written as `agent`, so high confidence stays the operator's); the dashboard in `--no-auth` mode refuses browser cross-site writes and chat sockets (a foreign Origin on a mutating request is 403); the ntfy command listener refuses a shared secret under 16 characters; primed text drops zero-width and bidi format characters, replaces an inline provenance comment with a space instead of gluing the words around it, quotes file names and project names in headings, and `sextant context` says when identity/user.md is still the template; `sextant-init` turns a permission error into one sentence naming the Docker uid; `sextant remember ''` is refused; `sextant search` before init creates no state dir; `sextant verify` accepts the whole registered command after `--command` and stamps the verification fact with the time so a second run is not an exact repeat; the MCP server logs at WARNING by default (`ATLAS_MCP_LOG_LEVEL=INFO` restores the per-request lines). Docs: the README's first screen is the four-command install and says the package is not on PyPI until `v0.1.0`; SECURITY.md names the trusted-peers exemption and the ntfy rule; SUPPORT.md drops the mailing list that never existed; the PowerShell stdin example parses; HOWTO-self-hosting and the cloudflared template name the Host setting. Packaging: the hybrid-search test no longer inherits `ATLAS_SEMANTIC_SEARCH=off` from the environment (the publish workflow's own test gate failed on it); the sdist grafts the whole `tests/` tree so the shipped tests run with their fixtures; Python 3.13 is a classifier (the wheel, every entry point, the dashboard and the suite were exercised on 3.13.13); `atlas-plus` from a package install no longer prints `docs/` paths that do not exist. Manual wave: the README's install block is one command per line with no `&&` (PowerShell 5.1 refused the whole line) and says that `sextant setup` prints the registration line rather than writing it; `sextant find` is an alias of `search`; Ctrl-C at an uninstall prompt prints one line (exit 130, nothing removed); related-fact snippets in primed text drop provenance comments. Later in the same wave: every entry in `ATLAS_MCP_ALLOWED_HOSTS` matches the bare name as well as `name:port` (a client on 443 sends no port, so the documented proxy and tunnel routes still answered 421), IPv6 entries are bracketed, names are case-folded, the 421 body and log name the setting, and `--no-auth` refuses a list; a proxy listed in `ATLAS_MCP_TRUSTED_PEERS` is trusted to forward the real client and a listed source is exempt through a proxy too; Recipe B sets `Cf-Connecting-Ip`; the MCP provenance check compares the value as written (`human--direct` no longer reaches the file as human-direct); primed text keeps ZWNJ/ZWJ and the LRM/RLM marks (Persian and emoji sequences were broken) and strips only bidi overrides, isolates, ZWSP and BOM; the provenance-comment pattern stays on one line; the project `Path:` line is quoted; one identity-template rule for the hook and `sextant context`; a non-UTF-8 note primes a one-line notice instead of mojibake; `sextant-init` reports a permission error on file writes too, with the Windows fix on Windows, and writes LF on every OS (Windows scaffolds and appends were CRLF, which made every synced file a conflict); notes are written with LF; `sextant remember -` refuses a pipe that arrived mangled (PowerShell 5.1 pipes ASCII) and names `$OutputEncoding`; empty facts are refused over MCP as well; the duplicate hint and the weekly duplicate report tokenise CJK bigrams (unrelated Japanese notes scored 1.00); a Japanese sentence that matches no phrase falls back to its bigrams; the dashboard can create tickets again; `--command` accepts `--transport stdio`, repeated `--stdio` and a `sextant-mcp` launcher; the verify fact carries seconds; the ntfy secret must be one word; the Windows-side WSL hook commands carry `MSYS_NO_PATHCONV=1`; `sextant-backup verify` passes on a remote whose folder does not exist yet; HOWTO-sync describes the CRLF conflict and the ten-second manifest cache; HOWTO-self-hosting adds the WSL linger note and a 421 line. Dashboard (sweep 14): Edit loads the whole file so a save never truncates a note over 8,000 characters (and the viewer says when it is cut); the header's file count ignores version copies; a stale session cookie no longer feeds the lockout and a tab that gets 401 leaves for `/expired` instead of polling the owner out through a tunnel; the curation panels count the "Repeated facts" section (the Brain and Telegram summaries too); an "Auth failures" panel exists; the ticket form reports a refused ticket instead of "created: undefined" and keeps the text; the status bar honours `ATLAS_MCP_URL` and `OLLAMA_BASE_URL`; dead peers answer in under a second (connect timeout); the ticket and file-write routes answer 400 with a sentence on bad JSON, a missing field or a too-deep body; an empty search shows the corpus layout instead of blaming `ATLAS_MEMORY_ROOT`; creating a ticket with no corpus is refused like a capture; the capture dropdown no longer offers the maintainer's own project. Transcripts and the Stop hook: the summarizer module gained its entry point (the hook's child had been a silent no-op on every install), the hook probes the same Ollama the summarizer uses (`ATLAS_OLLAMA_URL` first) and summarises the finished session only (`--conversation-id` from the Stop payload); transcript mining targets this workspace's own Claude Code project folder (it was hard-coded to the maintainer's); `sextant-transcripts search` prints previews and retries a non-FTS5 query as a phrase; the drop importer reads UTF-8 BOM and UTF-16 exports and accepts Claude Code's own JSONL line shape; a bad `--since` is one line. Resilience: `sextant search` says when the index could not be opened (disk full, read-only state dir) instead of "No hits"; `sextant-fts-rebuild` fails in one line; a zombie lock holder counts as dead; a lock whose token could not be written is removed; doctor's disk row measures the state dir's filesystem. Locales: `İstanbul` and `istanbul` are one note; the leap-day crash in `review unconfirmed-decay`; POSIX non-UTF-8 stdout replaces instead of raising. Imports at scale: a vault file named `aux.md` or `con.md` is skipped and named instead of blocking the import forever on Windows; doctor's inbound-reference scan matches multi-word note names as token n-grams in one pass per file (8 minutes on a 3,000-note vault, now seconds); a ChatGPT or Claude conversation that gained turns is updated in place behind a version copy instead of being skipped as "an older build"; notes cut at 4,000,000 characters are listed under `truncated` in the report; imported notes carry an `import_vault` stamp and `--archive-stale` judges staleness per vault; `sextant-backup` passes `--no-unicode-normalization` so NFC and NFD siblings both survive, and a fresh state dir counts as a real source; GETTING-STARTED says all of this and names the restore command. Scale (100,000 facts, 5,000 notes): the file-level duplicate scan in `review report` takes its candidates from an inverted index and reads snippets only for the pairs it keeps (it was killed at 621 s and 1.4 GB); history copies can be coalesced within `ATLAS_VERSION_MIN_INTERVAL_SECONDS` (opt-in; the default is a copy per write); every frontmatter read in curation, the weekly report and the dashboard uses libyaml when present. Shared corpora: `remember` refuses to write into a note that holds git conflict markers, autocommit stays out of an open merge, init writes a `.gitattributes` (LF) and ignores the sync conflict and inbox folders; the docs say plainly what two people on one corpus get (hand merges, no per-user identity, `source` is a claim); CONTRIBUTING names the audit and packaging lanes and the style and commit expectations, the PR template and CLA have an actionable path and "n/a" escapes, SUPPORT promises no business-day turnaround, NOTICE carries the LGPL third-party notice for the optional Telegram extra. Expert review of the day's fixes (MN25): the three curation-count parsers are one `curation_counts()` (two of the hand copies crashed on every run); the Stop hook reads its payload whether or not `ATLAS_CLAUDE_CODE_ROOT` is set, so one Stop summarises one session; the summarizer and suggest-facts redact keys before prompting and before writing, name the finished session (a re-fired Stop writes nothing twice), use the Brain's model by default and record `summary_written` / `summarizer_failed` in the activity log; the hook's probe says when the model is not pulled; `sextant-transcripts search` escapes Rich markup, quotes tokens on a retry and scans for CJK; `.txt`/`.md` drops read UTF-16 and BOMs; an unopenable search index is reported over MCP and in the dashboard; a loose CJK bigram match is never above `low`; a C locale's argv is re-decoded; dashboard raw loads keep CRLF bytes and answer 404 for a missing note; JSON bodies with a list or object field answer 400; `/expired` answers HEAD; the status bar and the summarizer probe the same Ollama endpoint; an import claims its unchanged notes so `--archive-stale` can tell whose a note is; ChatGPT notes carry `conversation_id`, so a retitled export is one note; the orphan n-gram path takes only stems made of tokens and spaces; the first write to a CRLF note rewrites it as LF (a version copy keeps the old bytes). Returning user (MN30): identity facts remembered under the init template are primed (the hook read 400 characters); a `git+` install needs `--force-reinstall --no-deps` to update, the docs say so; the repeated-facts count says when it is capped; `atlas-tickets ... | head` ends quietly. History copies are made on every write again (`ATLAS_VERSION_MIN_INTERVAL_SECONDS` is opt-in). Dashboard day two (MN29): the Tailwind tag drops `integrity`/`crossorigin` (cdn.tailwindcss.com sends no CORS header, so every real browser rendered the page unstyled) and the offline banner names the library that failed; a new project's ticket prefix is unique across projects (`proj1` and `proj2` both minted `PRO-001`; `project/ID` addresses an old collision); every Brain call uses a 0.75 s connect timeout (a dead peer cost 2 to 5 s per panel); the editor sends the etag of what it loaded and a note another writer changed since is a 409 instead of silently overwritten, an unchanged save writes nothing, a non-UTF-8 note is refused for editing, and a failed save shows the reason; the stop button reports a refusal; the browse tree hides `versions/` and state folders; a repeated-word query is one word to the index; the six remaining raw JSON routes answer 400 on a bad body; `atlas-tickets create` is interactive like the form; refused attempts show as `locked_out` in the auth panel; the empty security card says why. Sweep 15, agentic wave (the third post-flip wave): refused-while-locked attempts are counted per source outside the failure log (they had evicted the counted failures and lifted the lock after about 500 requests); redaction covers `NAME_PASSWORD=`/`NAME_SECRET=` shapes, AWS, Slack, Stripe, GitHub and Google keys and PEM private-key blocks; an agent-sourced MCP write is capped below `high`; the incoming Host header is case-folded and its trailing dot dropped before the allowed-hosts check; `get_ticket("project/ID")` applies the one project-name rule (`C:` escaped the tickets root on Windows) and a project may not start with `_`; one conflict-marker rule for the writer, the MCP tools and doctor (BOM, tab, bare markers), and a FACT that would introduce markers is refused instead of bricking its note; `memory_health` is degraded when the state dir is a file or the index cannot open; `tickets_status_tool` is an operator action like create; `sextant setup --out` creates parent folders and `--client hooks` prints the gate hint; `ATLAS_SESSION_AUTONOMOUS=on` reaches the fact writer (suggest-facts wrote nothing under the documented gate), suggest-facts redacts before it cuts a turn, runs once per session, skips a fact already on a line of the target note and never auto-writes `identity`; the summarizer checks the gate and the session marker BEFORE any model call and takes the whole session rather than `--since today`; a 404 from Ollama names the missing model; the probe accepts the exact tag only; the session-start hook primes the newest summary (it skipped a log whose first line was the entry) without the marker line; the prompts fence the transcript as data; an import judges only its own vault's notes (two vaults with a `README.md` ping-ponged under `--archive-stale`); a renamed conversation that also gained turns is updated in place; the editor keeps a note's CRLF and BOM through a save; JSON bodies over 2 MB are 413 and booleans or non-finite numbers are 400; the Pending Facts panel says the Brain is optional instead of a bare `Error:`; compose names `ATLAS_MCP_TRUSTED_PEERS`; the backup refusal points at the volume recipe. Performance round four (AG42, 5,000 notes): the index deletes a changed note's row by the rowid it recorded instead of a scan of the FTS table per note (a corpus whose mtimes all changed, after a pull, sync, restore or copy, stalled the first search for 2 to 11 minutes); the file-level duplicate scan uses prefix filtering on document frequency (exact, and a fraction of the posting-list walk that still cost 150 to 190 s); the file-level heading and the CLI say when the 500-pair cap was hit; the repeated-facts section shows at most three lines per note pair; `downgrade_stale_confirmations` reads frontmatter with libyaml; `/api/agents` has the connect timeout its siblings got; the dashboard's curation panel computes its report in a spawned worker process (`ATLAS_WEB_REPORT_SUBPROCESS`), so a long report no longer stalls search and the other panels.

**Pipeline sweep, agentic wave (2026-11-11)**: six more strangers (uv-only PowerShell with a non-ASCII path, a wheel package user, WSL reached from Windows, a container in HTTP mode, the returning user, Claude Desktop JSON on a hostile path). Fixed: `sextant verify` before init no longer makes init refuse its own directory (the server's runtime artifacts count as Sextant state); `verify --env NAME=VALUE` carries the registration's variables to a `wsl` launcher through WSLENV, and setup prints a `Verify from Windows` line and Windows-side hook commands for a WSL install; WSLENV appends drop empty entries; wsl.exe's UTF-16 errors are decoded; captured CLI output is UTF-8 on Windows and setup warns on non-ASCII paths; the doctor is plain text when piped or under NO_COLOR; `--version` reports the installed distribution; the uninstall report sees `CLAUDE_CONFIG_DIR`, Claude Desktop and Cursor and names the confirm flags; the publish-tooling test skips in the public tree; PyPI metadata gains a Documentation URL and the README badge links out; `uv.lock` ignored; the session-start hook distinguishes a commit-less repo from a missing git.

**Pipeline sweep, agentic wave, round 2 (2026-11-11)**: the Windows `claude mcp add` line is single-quoted for PowerShell and Git Bash (a double-quoted `$100%` lost its `$100` to variable expansion and the server served a corpus that did not exist while the client said Connected); Windows hook commands carry their variables as `set "NAME=value" &&` prefixes (no `setx`, no `.cmd` wrapper); `setup --client json|claude-desktop|cursor` exits 0 when only the shell line is unprintable; Cursor's file is named; `sextant verify --url http://host:8765/mcp --token ...` proves an HTTP install over Streamable HTTP; setup section 4 shows the container form (`ATLAS_MCP_HOST=0.0.0.0`, port published on the host's loopback), the LAN URL, the health probe, token hygiene and the lockout; `ATLAS_MCP_TRUSTED_PEERS` exempts peers you own from the lockout (a container's Docker bridge gateway locked out the operator), a correct token clears a source's failure count, and the 429 says how long; HOWTO-docker gains a one-container recipe with `--restart unless-stopped` and the read-only-mount note.

**Pipeline sweep, manual wave (2026-11-11)**: six human personas on docs/GETTING-STARTED.md. Fixed: hook commands carry their variables as `--env` flags through `atlas_plus.hooks.run` (Claude Code runs hooks through bash, Git Bash on Windows, so a `set "K=V" &&` prefix primed the wrong corpus while reporting success); `sextant-init` no longer adopts a user's folder as state because one entry happens to be named `backups` (every entry must be something Sextant creates), and `uninstall --corpus` refuses a folder with none of the scaffolded directories and refuses symbolic links instead of following one with chmod and reporting "removed"; scope names reject control characters, leading dots and more than 120 characters; the version copy is taken under the write lock so concurrent writers keep every state; the rename is fsynced through the directory on POSIX; the configured MCP token is trimmed with a warning; `sextant remember` under the write kill switch prints Not stored; quarantined search indexes are capped at three; `sextant setup --out FILE` writes without a BOM; the verify fact reads "Sextant install verified on <date>"; README no longer claims the summarizer falls back to the Anthropic API (it is local-only unless ATLAS_LOCAL_ONLY=off).

**Pipeline sweep, manual wave, round 2 (2026-11-11)**: paranoid, Docker Compose and stock-Ubuntu personas. Dashboard: /docs, /redoc and /openapi.json no longer answer unauthenticated; the two CDN scripts are pinned with subresource integrity (htmx 1.9.12, Tailwind 3.4.17); a Content-Security-Policy, X-Frame-Options, nosniff and no-referrer headers; the bootstrap `?key=` is scrubbed from the address bar. Workflows: every action pinned to a commit, CI token read-only, the publish input never interpolated into a script. constraints.txt is the real dependency closure (an unrelated package and a vulnerable certifi are gone). The session-start hook frames corpus text as the user's notes, not instructions. The uninstall report names a stray default ~/.memory or ~/.atlas, refuses symlinks and junctions, and checks that a corpus looks like one only after the stronger refusals. `sextant components` before init creates nothing; `sextant search ""` asks for a query. Tests skip where git is absent. Docs: HOWTO-docker (`ports: !override`, Git Bash path rewriting, `${PWD}`, the exported-token symptom, loading .env before the one-container recipe, a teardown section), HOWTO-self-hosting (env-file comments on their own lines, the venv fallback), GETTING-STARTED (get-pip without curl), SECURITY.md (a reporting path that exists before the flip), setup section 4 (LAN bind, token generation, the client's own interpreter, container hint).

**Pipeline sweep, manual wave, round 3 (2026-11-12)**: the impatient lane, starting on Python 3.10, hit an `ensurepip` failure from a plain `python -m venv` and never saw the version floor, which the README stated only in a trailing comment on the `py -3` line. The Windows quickstart now opens with the same "Before the block" lead-in the Linux block has: check `py --list`, name the interpreter by number, the symptom on an older Python, pip's clean refusal (`requires a different Python ... not in '>=3.11'`, verified: nothing installed), and that `--no-build-isolation` needs setuptools 77 or newer for the SPDX license field.

*Maintainer verification notes follow: how this build was tested, wave by wave. Skip them if
you only want to know what changed.*

**Pipeline sweep 12, agentic wave (2026-11-12)**: an installer agent on the docs-as-API, two people on one corpus through git, the optional layers without keys, a curator's month-old corpus, a second performance round and a fourth security round. `sextant setup --out` MERGES into an existing JSON config (backup written first) instead of replacing it (an opencode.json lost its other server and a settings.json its permissions); `--client X --json` prints that piece; `sextant verify --json` is one object; `sextant doctor --json --strict` is one object with a `strict` key; `sextant uninstall --dry-run` is a safe preview even with `--all` and `--json` prints the report; an unwritable `--out` path is one line, not a traceback. Corpus in git: `sextant-init` writes a `.gitignore` (history copies, locks, index); a fact appended to an imported note no longer makes the next re-import call that note "edited in the vault" (the import stamps the vault body's hash and compares against it; older stamps get a cautious wording); a lock file last touched over 30 minutes ago is broken at once (a committed lock from another machine cost every write 30 s); doctor names notes holding git conflict markers; the search miss line counts corpus notes, not history copies. Optional layers: the Anthropic provider retries without `temperature` when the SDK refuses it (the summarizer's cloud path failed on every call); `local_only` is a real boolean in the Brain's routing JSON (doctor said "off" while it was on); `sextant components` reads `ATLAS_TELEGRAM_BOT_TOKEN`; the nightly research batch skips when the runner is absent; the four listed-but-untriggerable scheduler jobs can be triggered; the Telegram bot prints one line when Telegram is unreachable; doctor says when tasks wait and no worker has ever claimed. A `\s` in a non-raw regex string no longer prints a SyntaxWarning on the first run. The MCP handshake now names the server `sextant` (it said `atlas-memory`; the version beside it is the MCP SDK's). Performance round two: doctor's `_N` copies check was quadratic (54 s on 8,000 `entry_<i>.md` notes, now one set lookup); the provenance-comment strip in the session hook and `atlas-prime` was quadratic on a run of whitespace (80 KB of spaces cost 11 s before every session) and scanned whole multi-megabyte files for a 600-character block; frontmatter is parsed through libyaml when it is installed (most of the rebuild time on tag-heavy notes); the control-character scrub on every write is two regexes instead of a per-character loop (3 s per 5,000 imported conversations). Known: an Obsidian dry run now costs what the real run costs (about 0.8 ms per note, warm) because it classifies every note; the CJK index adds 15 to 30 percent to a rebuild; the first run over freshly written files is 5 to 10 times slower on Windows (the antivirus reads them first). A version copy whose claimed slot could not be replaced because another writer held it open for a moment (Windows) is written into the slot instead of being left as an empty file. Final readiness pass (six personas on the flip candidate): on Windows the CLI no longer expands `$VAR`, `${VAR}`, `%VAR%` or glob patterns inside a typed fact or query (Click's cmd.exe emulation stored the operator's PATH into a note); piped output follows the console's output code page (a Japanese PowerShell 5.1 console decoded forced UTF-8 as mojibake; UTF-8 with no console); `duplicates --facts` and the weekly report count an ideograph as three letters and split CJK into bigrams, so an 11-character Japanese sentence repeated across scopes is reported; import ids and file names keep letters of any script (`東京旅行の計画` was `untitled`); `memory_remember_tool_v2` provenance values (`source`, `session_id`, `task_id`) are one defused token each (a `source` holding `---` closed the frontmatter early and a `session_id` holding `-->` broke out of the provenance comment); `setup --out` replaces a same-name registration or hook entry instead of merging it field by field (the merge appended the new interpreter as a stray argument and kept the old corpus variable); a dead-lock break puts the file back when it turns out to be a fresh lock another waiter took in the gap (two holders at once on Linux); decisions, anti-memories and tickets are scrubbed of control characters on write and primed text and ticket listings defuse them on read; a second `setup --out` in the same second no longer overwrites the backup of the original, and an unchanged merge writes nothing; `sextant-backup verify` says `ATLAS_RCLONE_REMOTE is not set` instead of `Remote '' not found`; doctor's `_N` copies hint fires only for imported notes; frontmatter with a tab after a colon is parsed the way every reader parses it; search snippets drop provenance comments; a fact typed as `---x` gets a sentence instead of `No such option`; docs: the uninstall step names the hook commands setup prints today, AGENT-INSTALL's update note says what verify writes, the Docker override example covers the sync port, HOWTO-self-hosting points container users at HOWTO-docker up front. Curation (a month-old corpus with planted problems found none of them): `atlas-review-memory duplicates --facts` lists repeated FACTS across notes (exact and near; the file-level scan diluted them away) and the weekly report opens with them; `unconfirmed-decay` counts a never-confirmed note from its last edit (they were skipped) and `stale` no longer flags a note confirmed last week; `contradictions` says when no model answered and exits 2 instead of "none detected", and shows the model 1,200 characters per note; `suggest-tags --write` and `unconfirmed-decay --write` run for a person at the terminal without `ATLAS_AUTONOMOUS` (and the decay write makes a version copy); a `memory_remember` that repeats a rejected idea carries an `anti_warning`, `atlas-prime` lists matching rejected ideas and decisions with their revisit conditions, and anti-memory propagation needs most of the pattern's words (two shared words flagged a note saying the opposite); confirming a decision sets `last_reviewed`; empty revisit conditions are stored as an empty list, not the words "(none recorded)"; the weekly report is written under the state dir, names real commands, and `sextant review report` is the documented weekly check. Security round four: the lock token's host field carries the OS and machine id (a Windows writer judged a live WSL writer dead because both report the same hostname, and broke its lock); a dead lock is broken by rename-then-delete so two waiters cannot both clear it and one delete the other's fresh lock; a directory planted at a lock path is an immediate error instead of a 40 s stall; a slash topic cannot name `_atlas`, `versions`, `archive` or `_sync` in any segment (such notes were searchable but unreadable), and a three-level topic no longer fails with a false "run sextant-init"; the import's corpus index never follows links, reads the origin and stamps from the frontmatter block only (a 4 KB frontmatter made a note "new" every run; `original_path:` in a fact's body made a note look imported), picks the latest copy by import stamp (a note named `meeting_2024.md` was taken for copy 2024 and archived in favour of its old copy), and `--archive-stale` refuses a junctioned `archive/` and any note that is a link or resolves outside the corpus; the closed-pipe wrapper swallows only stream errors with no file behind them (a failed init on a bad path had exited 0 in silence); `sextant remember -` tolerates invalid UTF-8 and a BOM; frontmatter over 256 KB is not parsed and at most 64 KB of it is indexed (one 50 MB tag list cost a minute per search).

**Pipeline sweep 11, manual wave (2026-11-12)**: six human passes on the morning's build. Import: the dry run now predicts the real run (every note classified as new, unchanged, edited or renamed before any write; the destination sample lists only files `--yes` writes); a renamed note is imported under its new name and the old copy named as stale; the stale list names the real previous copy after a second edit, older copies of a note, and notes no longer in the vault, and `--yes --archive-stale` moves them into `archive/`; a CRLF vault was re-imported whole on every run (line endings are not content now); a top-level templates folder is skipped and non-markdown files counted; a ChatGPT or claude.ai conversation an older build filed under another name (both branches, or the run date) is recognised by id and first turn, not filed again. Search: CJK characters glued to Latin letters or digits (`2025年`, `Python编程`, `東京tower`) are separated in the index and the query; sentence punctuation and line breaks break phrase adjacency (`河北。京剧` no longer answers `北京`); non-ASCII frontmatter (a title `大阪城の歴史`, a tag `café`) is indexed as text, not as `\uXXXX` escapes; a file whose name is not valid UTF-8 is skipped by the indexer instead of crashing every search, and doctor names it; the rebuild log names the new format. Hooks: a BOM on `identity/user.md` or `house-rules.md` no longer hides the title or the first rule; house rules accept `- `, `* `, `+ ` and numbered lines and say when a file has text but no list lines; the active project is also detected for a plain folder under the projects root that has a note (not only a git root); git commit subjects, ticket titles and assignees and the compaction timestamp are quoted like notes; provenance comments are stripped from primed text; the clock line says it is a snapshot. CLI: a closed pipe (`| head`) ends quietly; `sextant context` and `sextant web` appear in `--help`; `sextant remember -` reads the fact from stdin (PowerShell quoting); a fact is refused only when a LINE starts with `---`; `reference:obsidian/README` addresses a subfolder note. `sextant uninstall` no longer reports a correct hook command (with arguments) as a stale registration, and finds stale Codex (single-quoted TOML) and opencode (array) registrations. `sextant versions`: refuses a `versions/` that is a link or a file (a prune through a junction deleted a file outside the corpus), `--older-than 0` includes today's copies, the empty plan says why, unparsed files are counted, and the report shows how to restore a copy; doctor counts `_N` import copies. Route targets: internal-folder names are matched case-insensitively and `.MD` is refused; the lock release retries for 3 s and logs when a reader kept the file. Self-hosting: the lock token carries the holder's process start time, so a restarted container (the server is PID 1 again) clears the crashed PID 1's lock at once instead of after 30 s; lock files are created 0644; the uninstall "running?" line probes the dashboard port too and says whether the port came from the variable or the default; token rotation is documented in CONFIGURATION.

**Pipeline sweep 11, agentic wave (2026-11-12)**: six more strangers (a Claude Desktop and Cursor user with only PowerShell, an Obsidian vault and ChatGPT/claude.ai export import, two clients over two transports on one corpus, a hostile-corpus review, a Japanese-locale Windows user, an air-gapped install with a footprint audit). Import: a file symlink pointing outside the vault was followed into the corpus and a linked directory skipped silently (links are never followed and every one is named in the report; a file whose real path is outside the vault is skipped); a note renamed or moved in the vault was imported again under the new name (recognised by content and skipped, with its corpus path named); an edited note's older copy is named as superseded; a ChatGPT export's abandoned branches landed in the conversation (the live branch from `current_node` is followed); an undated conversation was filed under the run date and imported again on another day (filed under `undated/`); the ChatGPT export zip was detected as a claude.ai export (both zips are read as delivered); claude.ai messages whose words sit in content blocks were dropped; a vault key `original_path` overrode the real provenance; notes whose leading `---` block is not a YAML mapping got no provenance stamp; binary and non-UTF-8 notes were imported as garbage (skipped or decoded, and reported); imported files were rewritten with CRLF on Windows (LF, byte-faithful); the provenance path is vault-relative (the absolute form carried the local user name); the dry run lists the first twenty destinations. `atlas-prime` output carries the same data-not-instructions preamble as the session-start hook. Clients: the Microsoft Store build of Claude Desktop keeps its config under `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\` (docs, `setup`, `uninstall`); `uninstall` sees a project-level `.cursor/mcp.json` and reports a registration whose command path no longer exists (a moved venv); `setup --client claude-desktop|cursor|json` says on stderr where the JSON goes and to restart the client; GETTING-STARTED names Cursor's locations; the moved-clone recipe says `python -m pip` (the venv's `pip` launcher is dead after a move). Dashboard: offline, the page now says that its two CDN libraries did not load instead of showing "loading..." forever; the Brain hint names the right interpreter path per OS. Search: CJK text is indexed character by character (an invisible word joiner between adjacent ideographs, and each CJK run in a query becomes a phrase of its characters), so `東京` finds `東京都` and `人口` finds a sentence (a Japanese user had no working keyword search at all); text is NFKC-folded on both sides (full-width ABC, half-width katakana); the existing index is rebuilt once. Console: `sextant-uninstall`, `sextant-reset`, `sextant-fts-rebuild` (new alias), `sextant-intake`, `sextant-sync`, `atlas-temporal`, `atlas-prime`, `sextant-session-start` and the doctor launcher emit UTF-8 when piped (a Japanese corpus path crashed them with UnicodeEncodeError, and doctor printed `?? ??`). A note that is not UTF-8 is named by doctor and by the write that refuses it (the error used to be the codec's line with no file name). Locks: a lock left by a process that no longer runs on this machine is cleared at once instead of after 30 s of silent waiting, a wait longer than 5 s is logged, and doctor names lock files older than a minute; synchronous MCP tools run in a worker thread, so one writer waiting for a lock no longer freezes `/health` and every other client over HTTP; the HTTP start also refuses a port that already answers on loopback when the bind on 0.0.0.0 would have succeeded beside it. `sextant uninstall` accepts `--dry-run` (the default report), says when something answers on the MCP port or a write lock was touched in the last two minutes, and the dashboard's grep fallback no longer lists one hit per version copy. Hostile corpus (a shared or imported `.memory`): a `routing.yaml` target naming a Windows device (`reference/CON.md`) opened the console device and froze the MCP server for good, and `{topic}/x.md` with `evil:_atlas` wrote into the index directory (every component of a route target is now checked like a scope name, and Sextant's own directories are refused); a malformed `routing.yaml` (routes as a list, a rule that is a string, an integer target) raised a traceback out of every write (bad rules are dropped with a log line); `create_if_missing: "false"` counted as true; a junctioned `versions/` or `_atlas/` carried history copies, locks and the routes file outside the corpus (both are refused as links); the search index followed symlinks and junctions to files outside the corpus while the read tool refused them (links are never indexed; doctor skips them too); the session-start hook and `atlas-prime` printed note text raw, so a note could forge the hook's own block markers and `<system>` tags (every line of corpus text is quoted, markers and tags defused); `skills_invoke_tool` and `personas_adopt_tool` told the agent to obey runbook and persona text (now framed as the user's own notes); the ChatGPT import raised on a crafted `create_time` after partial writes and a lone surrogate left a zero-byte note (imports are scrubbed, capped at 4 MB per note and written atomically; a role with line breaks is cleaned). `sextant context` prints the priming text (with words: the task-matched facts) and `sextant web` / `dashboard` start the dashboard, instead of pointing at other commands; the doctor's corpus scan is one pruned walk (no per-file resolve). History: `sextant versions` reports the size of `versions/` and prunes old copies (`--prune --older-than DAYS --keep-last N`, report first, `--yes` to delete; the live notes are never touched), and GETTING-STARTED states the measured growth (one full copy of a note per write).

**Pipeline sweep 10, expert review (2026-11-12)**: a code review of the sweep-10 changes. The control-character scrub ran AFTER the `---` guard, so `-\x07--` passed the guard and the scrub assembled the delimiter (the guard now runs on the scrubbed text); the search log cut a query to 300 characters BEFORE redacting it, so a token straddling the cut left its first half in the log (redaction runs on a wider window first); two servers rotating the search log at once could move a fresh one-line log over the history the other had just rotated (an exclusive guard file); the no-proxy opener applied to every embedding host, so a remote `ATLAS_EMBED_URL` behind a required proxy went direct and failed silently (loopback only now; `ATLAS_EMBED_TIMEOUT` is new); the FTS tokenizer migration was not one transaction. Names: `reference:null` made a note whose id read back as None, `reference:[a` one whose frontmatter did not parse, and `reference:a #b` a title cut at the comment (the id and title are quoted when YAML would read them as anything but that string); the Hangul fillers and the Braille blank are refused, a name needs a letter or digit, and a name over 200 bytes once encoded is refused before the write (120 emoji failed inside the temp file with an internal path).

**Pipeline sweep 10, agentic wave (2026-11-12)**: six more strangers (a wheel-only uv-tool user, Alpine/musl, a returning user upgrading from an earlier build, a hostile-input hardening lane, a performance lane on a 20,000-fact corpus, and a Codex CLI + opencode user). The write lock: `ntpath.realpath` can hand one thread a `\\?\`-prefixed path for a file that does not exist yet (its two probes see different error codes when another writer creates the directory in between), so that writer took a DIFFERENT lock file and one fact in twenty was lost on Windows; the lock key now strips the prefix and folds case (the one-in-many CI loss, reproduced with a ten-round race test that stays in the suite). Hardening: `CONIN$`/`CONOUT$` and the superscript-digit COM/LPT names are refused (one `project:CONIN$` call froze the stdio server); NEL, line and paragraph separators, zero-width and bidi characters and `* ? " < > |` are refused in scope names, names are NFC-normalised, a trailing dot is refused, `identity:<topic>` is an error instead of a silent write to `identity/user.md`; facts are capped at 65,536 characters and stripped of control characters (ESC/BEL from a note no longer reaches the terminal); a failed temp write leaves no `.w-tmp`; the search log keeps 300 characters of a query and rotates at 5 MB (one 50 MB query made a 50 MB line); search queries are capped at 2,000 characters; the dashboard rejects JSON nested deeper than 200 levels before parsing (a segfault inside a worker thread on musl); a hook that hits a read-only corpus prints one line instead of a traceback. Performance: no embedder call when no semantic index exists (2 s per search for everyone without Ollama), loopback calls ignore proxy variables, doctor probes every service at once after a 0.75 s TCP pre-check (4.3-7.3 s to about 1 s with nothing listening), the distribution lookup is two direct queries instead of a scan of every package (0.4 s), `__version__` is resolved lazily (75-90 ms off every process, hooks included), the orphan scan parses each file once. Search: the FTS tokenizer is `unicode61 remove_diacritics` (`zurich` finds Zürich; an existing index is rebuilt once), a Python without FTS5 is named by doctor and in the search log, `sextant-mcp --transport stdio|http` is accepted, and the vector cache key carries a generation counter (a same-size re-index inside one timestamp tick was served stale). Clients: `sextant setup --client codex` (the `codex mcp add` line and the TOML table) and `--client opencode`; the server sends MCP `instructions` telling any client's agent to search memory first and naming a missing root; `sextant-session-start` is the priming text for clients without hooks; `sextant uninstall` finds Codex and opencode registrations and names the hook command correctly; `setup --client hooks --out` writes one JSON object on WSL. Docs: the Updating section's conflict recipe said `--theirs` for the release (it is `--ours`), gains `atlas-temporal build`, a detached-HEAD note and the hook re-check; a Codex/opencode section; the FTS5 requirement; an Alpine note; the `telegram` tests skip without the extra.


### Final install sweep, 2026-11-11 (six strangers: agentic PowerShell, agentic Git Bash, package user, manual 3.11, WSL, Docker)

- `sextant setup` (aliases `mcp`, `connect`): prints the MCP registration for THIS install,
  filled in: the one-line `claude mcp add` with the interpreter quoted and every `ATLAS_*`
  path variable baked in as `-e`, the `mcpServers` JSON for Claude Desktop and Cursor, the
  hook entries, and inside WSL the Windows-side `wsl -d ... --` form with `WSLENV`. A pipx,
  uv-tool or PyPI install has no clone and no `deploy/` snippets; this replaces them.
- `sextant verify` (also `python -m atlas_plus.roundtrip`): the stdio round-trip now ships in
  the package; `scripts/mcp_roundtrip.py` is a wrapper. `--command` runs the server through
  any launcher (`wsl -d Ubuntu -- /home/me/sextant/.venv/bin/python`), so the exact
  registration a Windows client uses against a WSL install can be tested from Windows.
- `memory_health` always names `memory_root`: an "ok" against a stale `~/.memory` (variables
  that never crossed into WSL) looked identical to a healthy install.
- Doctor is a report: the temporal, exhausted-tasks and spend checks no longer create
  `state.sqlite` or `temporal_graph/` on an empty state dir; the Worker row says "no task
  database yet" instead of "state.sqlite not found"; the title is Sextant Doctor on a
  public install however it is invoked.
- The session-start clock leads with the machine's local zone (or `ATLAS_HOME_TZ`), not the
  author's city.
- A corpus kept inside the clone (`memory/`, `state/`, `.memory/` at the top level) is
  git-ignored. `sextant-init` points at `sextant setup` and `sextant verify`. The overview
  prints doc URLs when no `docs/` is on disk.
- Docs: AGENT-INSTALL rewritten around `setup` and `verify` (package-user path, `py --list`,
  precedence of specific path variables over `ATLAS_WORKSPACE_ROOT`, one-shell-per-command
  agents, WSLENV, quoting for paths with spaces, restart the client, clean no-sudo venv
  route, do-not list aligned with the README prompt); README agent prompt points at the
  runbook; GETTING-STARTED (`sextant-mcp --stdio`, `setup` first, PowerShell `~`, doctor is
  read-only, `ATLAS_HOME_TZ`); CONFIGURATION rows; HOWTO-docker (shell overrides `.env`,
  load `.env` before the `claude mcp add --transport http` line, doctor rows mean little
  under compose, `exec mcp sextant verify`, brain key into `.env`, backup of all of `/data`
  with the real volume name and a restore line, override file for bind mounts and ports,
  Windows `.env` encoding); sdist carries `deploy/*.json` and `constraints.txt`.
- Second wave (real `claude mcp add` in an isolated config dir, upgrade, `pip install git+`,
  clean Debian container, adversarial review): a write into a corpus that does not exist is
  refused with the setup hint (it used to create a stray `~/.memory` when the registration
  lacked `-e`); `setup` quotes with `shlex` on POSIX, refuses a quote or line break in a value
  on Windows, doubles a trailing backslash, quotes the WSL interpreter and distro, appends to
  an existing `WSLENV`, carries `ATLAS_UPDATES_FILE`, puts the hook-only variables on the POSIX
  hook line, names its JSON blocks after the file they go in, accepts `--client claude-desktop`
  and `cursor`; `verify` passes only when the search returns the file the write named, parses
  `--command` the way Windows does, never leaks its log file, tolerates non-UTF-8 and non-JSON
  stdout, and ignores server-initiated requests; the session-start hook prints the corpus it
  read; the MCP temporal search looked in `temporal/` while every builder writes
  `temporal_graph/`; `ATLAS_HOME_TZ` with a bad value degrades instead of raising; the Telegram
  remedy and the uninstall note no longer assume uv or a clone; docs carry the `pip install
  "sextant-ai[extras] @ git+..."` form and the exact `--strict` rule. The public mirror now
  keeps its git history (one commit per publish, pushed fast-forward) so the documented
  `git pull` upgrade works; the Updating section adds `sextant-init` (ownership marker),
  `setup` and `verify`; the agent runbook unhooks the client before deleting data; the
  self-hosting env file names the corpus paths; `setup` prints the HTTP-mode and remote
  registration lines for a machine without Claude Code; a get-pip route without curl.
- Known and left: search snippets bracket the matched words and show the `<!-- source -->`
  comment; `atlas-review-memory summary` counts files differently from the doctor; the
  components table folds long paths at 80 columns; Brain pytest executors assume a clone.

### Persona rerun wave 4, 2026-11-10 night (Linux self-hoster, in-place upgrade, claims verifier)

- Forwarded headers: every server now starts uvicorn with its proxy-header handling off, so
  `auth.forwarded_ip()` is the only rule: `Cf-Connecting-Ip` (or `ATLAS_FORWARDED_IP_HEADER`)
  first, else the LAST non-loopback hop of `X-Forwarded-For`; `none` ignores every forwarded
  header. (uvicorn had been rewriting the peer first, so XFF always won and `none` half
  worked.) SECURITY.md states the rule, the MCP server's five-minute window, the 16-character
  key minimum and the Caddy/nginx overwrite lines.
- `_atlas/` (sync inbox proposals, parked conflict copies) is never indexed, searched or
  primed: a peer's push reaches the assistant only after the operator promotes it.
- Sync: a push conflict parks the hub's copy locally in the same run and names it (no second
  sync needed); bare `sextant-sync` lists its subcommands.
- Doctor: a report never creates `state.sqlite` or `search.sqlite`; `--strict` says why a
  row counted (`MCP down, expected because ATLAS_MCP_TOKEN is set`) and ignores the Brain
  diagnostic sections when no Brain key is configured.
- Temporal: the build manifest carries a rules version; after an upgrade a plain
  `atlas-temporal build` re-reads every file once and retires facts the new rules no longer
  derive (template defaults), and a re-indexed file retires the facts it stopped stating.
- Clip inbox dedupe hashes the bytes it writes (CRLF on Windows had made it inert); the
  Brain's key redaction keeps uvicorn's access-log arguments (no logging traceback per
  `?key=` request); an interactive write refused by `ATLAS_INTERACTIVE_WRITES=off` names
  that switch, not `ATLAS_AUTONOMOUS`; the rclone hint matches the platform; compose gives
  the dashboard `ATLAS_BRAIN_URL=http://brain:8767`; docs (test matrix cookie row, Clip
  permissions, uninstall confirmations, hub port for doctor, Updating section).
- Known and left: an old-build peer proposal is re-sent once after upgrading (then
  remembered); `.ndjson.partial` files from before 0.1.0 are promoted by the next recovery
  walk, not by the upgrade; two stdio writers racing on one file can skip a `versions/` copy
  (facts are never lost).

### Persona rerun, 2026-11-10 evening (three more hand installs on the renamed build)

- Quickstarts show the "choose where it lives" variables above `sextant-init`; the Stop hook
  says on stderr and in the activity log when no model can summarize (and the docs say what it
  needs); `atlas-prime <task>` adds the facts that match the task words from any scope.
- Sync: a federation peer's accepted proposals are remembered (not re-sent, not pulled over,
  counted as "awaiting the hub's review"), so `plan` and `checkin` can say a peer is current;
  the conflict line names the parked file; a clean sync reports leftover parked copies;
  `plan` explains an out-of-allowlist share; a dead hub is "no hub answering at ..."; bare
  `sextant-sync` prints help and a hint; `status` says whether this corpus is a hub or a spoke.
- Keys shorter than 16 characters refuse to start (dashboard, Brain, MCP). `doctor` shows
  Web and Sync rows, probes the configured ports, hides the tunnel row unless
  `ATLAS_TUNNEL_CHECK=on`, never creates the task database, prints `strict: OK|FAIL (...)` on
  stdout, and `--strict` counts a service as unhealthy only when this install is configured
  to run it.
- Temporal: template defaults (`status: active`, `priority: normal`, `type`) are not facts.
  Anti-memory accepts the write-scope grammar; decisions are dated locally; `ATLAS_USER_NAME`
  shows in the primed identity; an unparsable search scope is reported instead of searched
  globally; the Clip inbox ignores an identical double submission and promotes its transcript
  file on ingest; backup refusals say exactly what is missing; `sextant-backup install` is
  hidden where the installer does not ship; Rich tables fold instead of truncating (no
  mojibake on cp1252 consoles).

### Distribution name, 2026-11-10

- The PyPI distribution is `sextant-ai` (was to be `sextant-cp`; `sextant` itself is an
  unrelated Helm tool). Commands and the import package are unchanged.

### Persona pass, 2026-11-10 (six simulated people installed the public build by hand)

- Paths: the workspace root is `ATLAS_WORKSPACE_ROOT` or the home directory, nothing else; the
  maintainer's install folder is no longer autodetected. `ATLAS_*_PORT` values are validated
  with a named message. `OLLAMA_BASE_URL` and `OLLAMA_HOST` are honoured when
  `ATLAS_BRAIN_OLLAMA_URL` is unset; the compose brain profile now sets the variable the Brain
  reads and requires both keys.
- Shell: `sextant remember "<fact>" --scope <scope>`; `sextant search` accepts the write-scope
  grammar, prints the confidence band and an honest miss message; `components`/`status`/the
  overview show the configured ports and say what a probe is; umbrella `--help` reaches the real
  command; scope kinds are case-insensitive.
- Imports: ChatGPT/Claude imports are idempotent and report mode writes nothing (`would_import`);
  collision copies are recognised by origin; BOM-saved notes read clean; the index hint names a
  real command. `atlas-temporal build` indexes your corpus by default (fixtures are demo-only).
- Hooks: git hardening keeps the system config (CRLF repos no longer report dirty); the Stop hook
  honours its payload's transcript root; the identity excerpt is cut at a line break; the
  fsdiff disclosure lists everything recorded.
- Sync: the manifest hash is content identity only (`checkin` agrees on identical corpora);
  subdirectories of `_atlas/` never sync; `checkin` refuses as a peer without a share and sends
  no host name; push conflicts are reported as parked on the hub; the share notes compare
  prefixes correctly; the hub answers `/health`.
- Network: one forwarded-IP rule for every surface (`ATLAS_FORWARDED_IP_HEADER`; SECURITY.md
  "Behind a reverse proxy"); the MCP server never locks out the operator's own loopback clients
  and writes no access log; `/status` counts a 429 as degraded; the capture route is a
  user action (not gated by `ATLAS_AUTONOMOUS`), as are decisions, tickets and anti-memories
  requested through the MCP tools; the Clip route, header and body are documented; the dashboard
  warns once when the Brain is unreachable and about short keys.
- Backup: refuses before any transfer unless the rclone remote exists, never prompts for a config
  password, has no default remote, keeps dry runs apart from real runs; doctor names the real
  db-backup commands (`snapshot`, `restore`, `prune`) and probes the configured MCP port;
  `doctor --strict` counts errors.
- Docs: GETTING-STARTED (shell commands, backup, imports, updates.txt default), HOWTO-sync
  (first-sync identity note, resolution, prefixes are directories, hub-side parking),
  HOWTO-docker (real HTTP MCP wiring), CONFIGURATION (Windows persistence, new variables),
  Clip README, Linux hook pair, hook interpreter note.

### Hardening, 2026-11-10, round C (three independent re-reviews of the wave-2 fixes)

- Sync: a file you edited that the hub then deleted is reported as deleted remotely (it was
  an error on every run); a local delete stays reported and is never pulled back; a `--share`
  run keeps the base entries it could not see; the hub's own allowlist is intersected with
  your share before any byte is read; a 409, 5xx or ingress HTML page on one file is a
  per-file error and the run completes; a push failure never aborts the run; names Windows
  cannot store (`?<>:"|*`, control chars) are refused; parked-copy dedupe never builds a glob
  from the file name and scans only the relevant directories; a sidecar that is not a JSON
  object is ignored and one bad change can never 500 a push batch; a hub that does not say
  how it pairs you is refused without a share; `checkin --share`; a share that matches no
  local file is reported.
- Brain: the worker's heartbeat keeper renews only its own lease and stops when the lease is
  lost (the run's result is then discarded with an attempt row); the worker fence includes the
  attempt number; any fence implies a running row; attempt telemetry is recorded before
  post-processing and on refusals; dedup keys on kind and never folds an explicit task_id;
  `POST /task` writes off the event loop and returns 503 when the store is locked.
- Reparse guard (MCP write path, sync walk and policy) keys on the name-surrogate reparse
  tag (junction, symlink) instead of the attribute, so cloud placeholders (OneDrive, Dropbox
  Files On-Demand), app-exec links and WOF-compressed files are not refused.
- Imports: collision copies are recognised by their `original_path`, over one cached listing
  per directory (bracket names, 10x faster on large vaults, sibling notes never mistaken for
  copies). Clip inbox: a RecursionError from deeply nested JSON is a 400; message content must
  be a string. `sextant-backup status` tolerates odd state files and names the real command.
  Anti-memory project slug is stripped like routing's.

### Hardening, 2026-11-10 (six-lane validation, wave 2)

- Federation egress is decided locally: `sextant-sync sync --share <prefix>` (repeatable, or
  `ATLAS_SYNC_SHARE`) is the spoke's own allowlist; nothing outside it is read, serialized,
  sent or pulled. A hub that pairs you as a peer refuses `sync`/`plan` until you declare one.
  The hub's manifest now names the principal it sees.
- A sync conflict stays a conflict until resolved: the file keeps its previous three-way base,
  so a second sync no longer pulls the hub's copy over the local edit. Identical parked copies
  are not parked twice (conflicts and peer inbox).
- The manifest walk never enters a Windows junction; the MCP write path refuses a scope whose
  directory is a symlink or junction (reads already did).
- Brain task store: `mark_done/mark_blocked/mark_failed` take `owner`/`attempt` and change
  nothing when the lease moved on (the worker passes its lease); zombie cleanup requeues a
  leased task while attempts remain instead of failing it; `create_task(dedup=True)` checks
  and inserts in one write transaction.
- Failed-auth throttling now covers the Brain (HTTP and WebSocket), the sync hub and the
  dashboard WebSocket handshake, with the same per-source accounting as the dashboard and
  MCP. The `Bearer` scheme is case-insensitive; the token is not.
- `sextant-mcp --no-auth` starts (it crashed on an SDK signature) and `python -m
  atlas_plus.web.app --no-auth` / `python -m atlas_plus.brain.server --no-auth` serve the
  configured app instead of a fresh import that 503s.
- Clip inbox returns 400 for non-object JSON and non-object messages; ChatGPT/Claude imports
  skip wrong-shaped entries with a reason; an unchanged re-import of an already re-imported
  Obsidian note no longer grows `_2`, `_3`, ...; project-scoped anti-memory propagation sees
  `projects/<slug>.md`; `sextant-backup status` keeps the last real run and success separate
  from dry runs; the installer fallback names the real command (`now`).
- Docs: Linux uses the `.macos.json` hook pair (POSIX paths); hooks do not inherit the MCP
  registration's `env`, so set the roots where the hook can see them.

### Hardening, 2026-11-09 (launch review rounds A and B)

- Search index moved to its own file, `<state>/search.sqlite` (was shared with the Brain task
  queue in `state.sqlite`). Rebuilt automatically; the old tables are left in place.
- Dashboard: cookie-authenticated mutating requests need the page's `X-Sextant-Request`
  header and an Origin matching the dashboard's own host and port; the chat WebSocket checks
  Origin; `/api/inbox/conversation` is bearer-only; writing the curation report needs POST.
- Every git call Sextant makes goes through one hardened helper (`atlas_plus.gitsafe`): hooks,
  fsmonitor, filters, external diff and signing programs from repo config never execute.
- Sync, intake and `import --scope` check paths as the file system sees them (8.3 aliases,
  trailing dots, junctions).
- `sextant-init` refuses to claim a non-empty directory that is not already Sextant state;
  `reset --state` keeps logs and CLI history; destructive guards decide containment by file
  identity and refuse paths that resolve to a network share.
- Backups: the rclone mirror refuses a source without this install's signature and moves
  remote deletions and overwrites to a dated trash; the state dir gets a dated archive too.

### Fixed (2026-10-16, persona batch 3: the full personality spread)

Findings from eight more persona tests (careful PM, Ubuntu hobbyist,
skeptical claims-auditor, Windows junior, macOS skimmer, non-dev power
user, in-place upgrader, improviser).

- **`ATLAS_LOCAL_ONLY` now holds on the summarizer's own code path.** The
  earlier guard covered the provider registry only; the stop hook,
  suggest-facts, dream mode, contradictions, reflexion and weekly
  synthesis call the summarizer's `complete()` directly, which could still
  fall back to the Anthropic API with a key in the environment and Ollama
  down. The refusal is now inside that fallback too, with regression
  tests, and the claim joined the security test matrix.
- **`memory_health` no longer reports `ok` over a missing memory root.**
  Skipping `sextant-init` (or an `ATLAS_MEMORY_ROOT` set only in a shell
  profile a GUI-launched client never reads) used to produce a false pass
  on the docs' own verify step. The reply is now `degraded` with a hint
  naming both causes.
- **The Unix quickstart works on a stock machine.** `python3.11 -m venv`
  resolved on neither stock macOS nor Ubuntu 24.04; the block now uses
  `python3` with real prerequisite notes (python.org/brew on macOS, the
  Xcode CLT dialog, `python3.12-venv` on Ubuntu), and the README says up
  front that Claude Code itself must be installed first.
- **Session hooks now ship in both platform forms.** The single hook
  JSONs carried the Windows command as the body with the macOS form
  buried inside `_note`; a Mac user pasting the file verbatim registered
  a hook that failed every session start. Added
  `deploy/session_start_hook.macos.json` and `deploy/stop_hook.macos.json`,
  and both `_note`s now walk through a safe merge (back up first, extend
  an existing `hooks` key, drop `_note`).
- **The MCP registration block now protects itself.** The `cd`-dependence
  of `$PWD` and the `claude mcp list` verification moved into the code
  blocks skimmers actually paste; the verify step documents the
  `degraded` reply and the failure branch; the docs now say the clone
  path is load-bearing (move/rename = re-register) and give the
  `sextant-mcp --stdio` form for pipx/uv-tool installs.
- **`atlas-fts-rebuild --force` removed from the import guide.** The flag
  does not exist (a full rebuild is the default); copy-pasting it errored.
- **Updating section answers the data question first.** Corpus safety,
  registration survival, and why the pip reinstall must not be skipped
  now lead the section instead of trailing it.
- Security section honesty: the summarizer fallback names Anthropic (not
  OpenAI) on the hook path; the opt-in research web search and the link
  checker's HEAD requests are disclosed; `ATLAS_SESSION_AUTONOMOUS` is
  documented beside `ATLAS_AUTONOMOUS`; the stop hook's background jobs
  are listed. Plus: a documented "let Claude Code do the install" prompt,
  and `sextant-init`'s next-steps now point at the README one-liner.

### Fixed (2026-10-16, persona fan-out batch)

Findings from four persona tests (non-dev, thorough Windows dev, Linux
contributor, SRE uninstall) plus a CI-caught timestamp bug.

- **96 broken command hints fixed.** Hint strings across ten modules said
  `atlas review-memory ...`; no `atlas` umbrella command exists, so every
  hint was a command-not-found. All now say `atlas-review-memory`.
- **MCP registration now survives changing directories.** The documented
  `claude mcp add` lacked `-s user`, so the default `local` scope tied the
  server to the clone directory -- invisible from the user's real projects,
  failing silently. README and GETTING-STARTED now pass `-s user` and
  explain both traps (scope and absolute path).
- **Stop hook survives paths with spaces.** The hook command was unquoted;
  a Windows profile with a space in its name split it. Now quoted, with
  the macOS/Linux form in the `_note`.
- **Test suite can no longer write to a contributor's real `~/.memory`.**
  `TICKETS_ROOT` is import-time bound, so a bare `pytest` created ticket
  dirs in the real corpus (the cleanup fixture only covered three slugs).
  An autouse fixture now points the store at a per-test directory -- same
  treatment the state DB got on 2026-10-12.
- **Uninstall docs tell the truth.** "Leaves exactly two things" was wrong:
  the stop-hook summarizer also writes a session log and version copies,
  and nothing covered unhooking the MCP registration or Stop hook (deleting
  the clone first leaves Claude Code erroring every session). The section
  is now an ordered walkthrough; `sextant-uninstall`'s report also surfaces
  the session log and any Claude config that still references the install
  (report-only, never deleted).
- **README quickstart honesty.** New "Who this is for" block (browser-only
  claude.ai users cannot connect yet); `py -3` with install guidance
  replaces the hardcoded `py -3.11`; `memory_health` expected reply matches
  reality; alias table gains the missing `sextant-import` and
  `sextant-embed-index`; the PowerShell-invalid `&&` update block is split
  per platform.

### Fixed (2026-10-16)

Follow-up hardening from an adversarial review of the 2026-10-12 fixes.

- **Web UI task submits no longer fail silently on HTTP errors.** Seven
  fetch paths (`submitTask`, `confirmDispatch`, `escalateTask`, `quickRun`
  fallback, `retryTask`, `stopTask`, `submitClaudeTask`) read the response
  body without checking `resp.ok`; a 422 showed "queued: undefined" and
  opened a live stream for task `undefined`. A shared `jsonOrThrow` helper
  now surfaces validation detail readably.
- **`_claude_task` blocks cleanly on a non-string JSON prompt.** A payload
  like `{"prompt": 123}` hit the empty-prompt guard with a non-string and
  raised `AttributeError`; it now returns a blocked result with a clear
  message.
- **Curation report timeout leaves an artifact.** `subprocess.TimeoutExpired`
  escaped `_curation_report` as a raw exception; it is now caught and
  recorded as a failed result with an artifact, like every other path.
- **Verify env scrub widened and made case-insensitive.** `_clean_pytest_env`
  also drops `RESEARCH_API_KEY` and `TELEGRAM_BOT_TOKEN` (same failure class
  as `ATLAS_WEB_API_KEY`), and matches `ATLAS_*` case-insensitively so a
  lowercase variable cannot leak on POSIX.
- **Brain server rejects whitespace-only instructions (422).** `min_length=1`
  caught `""` but not `"   "`.
- **Fixed a vacuous test.** `test_submits_task_valid_request_accepted`
  patched `_DB_PATH` with a `str`; after the 2026-10-12 call-time resolution
  change that produced an `AttributeError` -> 500, and the `in (202, 500)`
  assertion passed without exercising `create_task`. The patch is gone (the
  autouse isolation fixture covers it) and the test now requires 202.

### Fixed (2026-10-12, evening)

- **Brain verify runs no longer fail against the live environment.** The
  always-on worker runs with the deployment environment loaded; the
  `verify`/`pytest` executors inherited it, so every verify run executed
  the suite with a live `ATLAS_WEB_API_KEY` and `ATLAS_STATE_DIR` --
  ~260 tests failed per run (61 failed verify tasks in 14 days) and test
  fixtures resolved live operator state. Both executors now scrub every
  `ATLAS_*` variable from the subprocess environment so a verify run
  looks like a clean CI shell.
- **The test suite can no longer write the live task queue.** Brain state
  modules (`tasks`, `history`, `improvement`, `task_facts`, worker
  defaults) bound their `state.sqlite` path at import time, which made
  test patches silent no-ops: every full-suite run planted real tasks
  ("test instruction", "Verify ticket TES-001") in the live queue, the
  worker executed them, and the verify kind re-ran the suite --
  breeding the next generation. DB paths now resolve at call time and
  an autouse conftest fixture points every state consumer at a
  per-test database (no `ATLAS_STATE_DIR` passthrough, deliberately).
- **`suggest-facts --auto` no longer hangs headless runs.** A candidate
  below the auto-approve threshold fell through to the interactive
  `input()` prompt; inside the Brain's scheduled task that blocked until
  the 1200s timeout killed the run (the recurring nightly
  `suggest_facts_auto` failures). Auto mode now skips sub-threshold
  candidates instead of prompting -- they are still never written.
- **Nightly curation report timeout raised 300s -> 900s** (it timed out
  twice in October as the memory corpus grew).
- **Blank task instructions are rejected at the API.** An empty
  instruction used to flow through `/api/tasks` / `/api/tasks/claude`
  to the worker and die inside `claude --print` with a confusing CLI
  error. The web layer now 422s blank instructions, the Brain server
  requires `min_length=1`, and the claude executor blocks an empty
  prompt with a clear message before spawning the subprocess.

### Added (2026-10-12)

- **Sextant branding in the web dashboard**: the page now ships the
  brand favicon (inline data URIs, SVG with ICO fallback -- no package
  data needed), the tab title reads "Sextant Helm", and the header
  carries the sextant mark. The brand kit's `favicon.svg` shipped with
  its `.t`/`.s` style classes undefined (invisible strokes) and a
  large embedded C2PA metadata blob; the embedded copy fixes the
  styles and strips the blob (8.2KB -> 0.5KB).
- The public README opens with the brand banner (dark/light variants,
  served from usesextant.com -- the landing page must be live before
  the repository goes public).
- **Map tab**: a live system visualization in the web dashboard.
  Services are probed over their health endpoints, data stores are
  read from what exists on disk, and the connections between them
  pulse in real time as components talk -- with a ticker listing each
  event and a reference to where the data involved lives (memory
  path, ticket file, task artifact, truncated query). Backed by a new
  cross-component activity feed (`logs/activity.ndjson`, metadata and
  references only, never contents; self-trimming) that the Brain task
  lifecycle, MCP tool dispatch, ticket store, temporal builds, and
  sync operations all append to. New endpoints `/api/topology` and
  `/api/activity`; new env vars `ATLAS_SYNC_URL` and
  `OLLAMA_BASE_URL` documented in CONFIGURATION.

### Fixed (2026-10-12)

- Tab switching in the web dashboard is now data-driven. The old
  parallel tab array was missing two tabs, which misaligned the bar
  highlight from the third tab on and left the Operator and
  Watchtower panels active when switching away.

### Changed (2026-10-11)

- Session-start hook: the temporal context block is now cached across
  sessions, keyed on the graph's `facts.jsonl` identity (any graph
  write invalidates) plus a one-day freshness bucket. Project session
  starts drop from ~560ms to ~315ms; a cache hit no longer imports or
  loads the temporal stack at all.

### Fixed (2026-10-11)

- The ntfy control HOWTO's setup now uses only what actually ships:
  run the listener via the `atlas-ntfy-listener` console script (or
  `python -m atlas_plus.ntfy.inbound`) with the two env vars in its
  process environment -- the old steps named maintainer-only scripts
  that are not in the public tree. A build-time gate now rejects any
  shipped doc that references a `deploy/` file that does not ship.

### Changed (2026-10-10)

- Ticket listing prunes archived subtrees at descent instead of
  enumerating and discarding them: on a store whose `_archive/` holds
  two hundred times the live ticket count, `list_tickets` dropped from
  54.5 to 7.7ms (7x) with identical results -- paid by the Operator
  panel's refresh, board renders, and session start.

- The Brain's `/health` endpoint now reports model-backend
  reachability: `{"status": "degraded", "backend": "unreachable"}`
  when the local model server cannot be reached (probe cached 30s,
  1.5s timeout), instead of answering ok while every model-dependent
  job is silently broken. The HTTP code stays 200 while the process
  is alive -- watchdogs restart on non-200, and a restart cannot fix
  the backend -- and `sextant-doctor` surfaces the degraded state.

### Fixed (2026-10-09)

- Search now survives a truly trashed index file: file-level
  corruption raises at connect time (before the query-level self-heal
  could see it), and a leaked connection handle was blocking the
  quarantine rename on Windows -- both paths now heal once, retry
  once, and preserve the corrupt file as evidence. The first-search
  freshness sweep is also 2.4x faster (relative paths ride the scan
  stack instead of being recomputed per directory entry: walk median
  94.5 -> 39.6ms on a 2,220-file corpus, cold first search
  688 -> 482ms).
- Deleted memory files now retract their temporal-graph facts at the
  next build: a file the manifest knows but the walk no longer sees
  (removed, or moved under an archive directory) has its facts
  invalidated -- out of current search, kept for as-of history -- and
  graphs built before the archive-exclusion fix heal on their next
  build. Previously nothing ever retracted, so ghost facts persisted
  indefinitely. Also: a fact superseding itself (same id, new value,
  e.g. a re-indexed transcript's token counter) no longer raises a
  false contradiction warning against its own previous version. The
  build output now reports this maintenance -- retracted files,
  invalidated facts, and per-file compaction savings print when they
  happen instead of running silently.

### Security (2026-10-09)

- The operator action log is structurally append-only now: control
  characters in a completion note (or in a hand-written ticket's
  title/project frontmatter) are flattened at the write sink, so a
  note can no longer forge standalone log entries in a file that
  sessions read back as memory. The Operator queue also no longer
  errors out on a hand-written ticket with an empty priority.
  Dependency audit of the full environment: clean (pip-audit 2.10.1,
  2026-10-09).

### Fixed (2026-10-08)

- Temporal graph ingest skips underscore-prefixed directories
  (`tickets/_archive/` especially). The exclusion list named `archive`
  but the ticket store archives to `_archive`, so archived tickets were
  resurrected into the graph on every build -- on a long-lived corpus,
  81% of live facts were archived-ticket residue. Multi-project
  `applies_to:` lists also no longer raise false contradiction warnings
  (`applies_to_project` is multi-valued by nature).

### Added (2026-10-08)

- Operator panel: a dashboard tab that gathers every open human-assigned
  ticket across all projects into one priority-sorted queue with the
  step's instructions inline. Tickets can carry a `verified:` date
  marking instructions as researched and ready (unverified steps are
  flagged NEEDS RESEARCH). Marking a step done or skipped records the
  action -- with an optional note -- in `operator/action-log.md` inside
  the corpus, so completions are searchable memory, and session start
  injects a one-line summary of how many steps await the operator
  (nothing on a fresh corpus).

### Changed (quality wave 2, 2026-09-25 .. 2026-10-09)

- Session-start hook trimmed further (measure-first): one shared
  ticket-store scan serves both the operator-queue line and the
  open-tickets section (was one scan each), and the git summary asks
  git twice instead of three times (branch and dirtiness ride one
  `status --porcelain=v2 --branch` call). End-to-end median
  647 -> 592ms on the reference corpus; the shared scan stops the
  full-store pass from multiplying per consumer as tickets grow.

- Docs now say exactly what the code does on re-verification and task
  verification: the scheduled re-verification pass reports (clock reset
  is its own opt-in switch), OUTDATED/NEEDS_HUMAN are report lists (not
  moves or notifications), and ticket verification is an optional
  post-run test check (`ATLAS_VERIFY_TICKETS`, default off) that reopens
  a ticket on failure -- not a gate in front of results. A shipped-docs
  test now rejects the old overclaiming phrasings. The Operator queue is
  documented in USAGE (human-assigned tickets, `verified:` dates, the
  action log).

- The temporal graph compacts its append-only files after every build
  (latest-wins, atomic, with a one-generation safety copy), so load
  time tracks live data instead of total history -- a long-lived graph
  had grown 94x its live size. Temporal queries also stop paying for
  results they discard: timestamps parse once at index time and only
  the returned top-k is materialized. Session-start context injection
  2.2s -> 0.9s on a project-shaped session at ~15k facts; temporal
  search 132 -> 28ms.
- Sync manifest builds skip excluded trees entirely instead of
  enumerating and discarding them: on a workspace-shaped corpus
  (hundreds of live files beside tens of thousands under `archive/`,
  `versions/` and `.git`) a build drops from 308ms to 12ms; corpora
  without such trees are unchanged.
- The embedding index reports how many files were too large to embed
  in full (`truncated_to_head`), so weakened tail recall is visible
  instead of silent.

- Semantic search caches its unpacked vectors between queries
  (invalidated automatically by any index write), and uses numpy as an
  optional accelerator when it happens to be installed -- never as a
  dependency. Hybrid search 219ms -> 85ms at ~2,200 files on top of
  the freshness-window win below; the pure-Python path returns
  identical results.
- Searches no longer pay the index-freshness sweep on every query:
  within a short window (`ATLAS_FTS_FRESHNESS_WINDOW`, default 10s) a
  burst of searches reuses the index, while the engine's own memory
  writes always void the window so remember-then-search stays exact.
  Keyword search 200.7ms -> 63.4ms and hybrid search 370.5ms ->
  219.3ms at ~2,200 files.

- Search freshness sweep is 4x faster (scandir walk with directory-read
  mtimes; excluded subtrees pruned, never entered) and fails open when
  the index database is briefly busy instead of erroring a search.
- Change detection compares (mtime, size), so a same-mtime rewrite on a
  coarse-timestamp mount (SMB, some Docker volumes) still reindexes.
- Human text that happens to be invalid FTS5 syntax retries as a
  literal phrase instead of failing with a message that blamed a
  "corrupt" index for a bad query.
- `sextant ingest` lands (forwards to `sextant-transcripts ingest`);
  corpus confirm paths compare separator- and case-insensitively.
- The umbrella CLI defers rich imports to first use (module import
  260ms -> 130ms measured).
- `memory_topics` aggregates tags from the search index instead of
  re-reading every corpus file per call (1,319ms -> 85ms at 2,000
  files, identical visibility).
- The dashboard's corpus-tree endpoint renders 4.8x faster (263ms ->
  55ms at 2,000 files) and the walk runs off the event loop, so a
  large corpus no longer stalls concurrent dashboard requests.
- Sync manifest builds are 8.5x faster when little has changed
  (866ms -> 102ms at 2,000 files, on both ends of every sync cycle):
  unchanged files reuse a cached digest keyed by (mtime, size), the
  directory walk reads entry types from the directory itself, and
  the secret fence's patterns compile once instead of matching
  per-file. A missing or corrupt cache just means a full re-hash.
- `sextant -v` works alongside `-V`/`--version`; `sextant-import`
  accepts `--dry-run` as an alias of its default report mode (and
  refuses the contradictory `--dry-run --yes`); the dashboard's
  missing-key refusal shows how to set the key in both shells; bare
  `sextant` with no corpus names the init command to run.
- Setting `SEXTANT_MEMORY_ROOT` (or any `SEXTANT_*` twin of a real
  `ATLAS_*` path variable) now warns on stderr instead of being
  silently ignored -- the natural wrong guess when every command is
  `sextant-*` used to land data at the default path with no error.
- The quickstart installs, smokes, and now also initializes the
  corpus; its full-test-suite line is labeled optional with an honest
  duration; the `pip install sextant` wrong-package warning sits
  directly above the install block instead of far below the fold.

### Fixed (quality wave 2, 2026-09-25 .. 2026-10-08)

- A corrupt search index now heals itself: FTS5 shadow-table damage
  can pass SQLite's integrity check yet fail every query -- search
  detects it, rebuilds the index tables in place (embedding vectors
  in the same file survive), and retries once; a file damaged beyond
  that is quarantined by rename, never deleted. Previously the raw
  database error reached the caller and keyword search stayed down.
- Version-before-edit snapshots: a file outside the corpus no longer
  crashes the write that tried to version it; extensionless files and
  names containing glob characters no longer produce a duplicate
  snapshot on every identical write; and two concurrent writers can
  no longer overwrite each other's snapshot (atomic slot claim).

- A search returning exactly one hit reported confidence "starved"
  (telling the model to ask a clarifying question instead of
  answering): the lone result skipped re-ranking and kept a raw
  negative FTS5 rank. A single match -- often the exact-unique-term
  best case -- now scores on the same 0-1 blend as everything else.
- Session-start no longer injects any built-in "house rules": standing
  rules come from your own corpus (`identity/house-rules.md`, bullet
  lines) and a fresh corpus injects none. Previously the maintainer's
  personal workspace conventions leaked into every session.

- The search freshness window is now voided by EVERY memory write path
  -- decisions, anti-memories, and confirmations included -- so
  write-then-search always sees its own write (previously only plain
  remembers did); a write landing during a sweep can no longer be
  hidden for a window.
- A corpus on an unwritable lock directory (container uid mismatch,
  ACL deny) fails fast with the real permission error instead of
  stalling 40 seconds and blaming a nonexistent concurrent writer.
- The sync digest cache follows git's racy-timestamp rule: a file
  rewritten within the same filesystem timestamp tick can no longer
  pin a stale hash (which would have reported in-sync while silently
  never pushing the change).

- Semantic indexing silently skipped any memory file larger than the
  embedding model's context window when running against newer Ollama
  releases: Ollama's legacy `/api/embeddings` endpoint now errors on
  over-length input instead of truncating, so the biggest (often most
  important) files quietly fell out of hybrid search while keyword
  search kept working. All three embed call sites now use the modern
  `/api/embed` endpoint, which truncates gracefully, and a source gate
  keeps the legacy endpoint from coming back.

- Scheduler catch-up runs recorded heartbeats under a synthetic job id,
  so every service restart replayed the entire weekly notification
  fleet (digest/decay/reverify pushes repeating near-daily). Heartbeats
  now record canonically and pre-fix ledgers self-heal.
- Cross-process write locks carry an owner token and release only
  their own lock: a slow (not crashed) holder whose lock was
  stale-broken could previously delete the successor's lock and admit
  a third concurrent writer (POSIX-only exposure).
- Transcript drop re-ingestion is idempotent in the search index
  (deterministic turn ids): a crash between store-append and archive
  no longer duplicates every turn on the next run.
- Three capture-pipeline concurrency bugs: concurrent same-titled
  browser captures no longer collide on a per-second filename (uuid
  suffix); same-stem re-drops within one second archive cleanly
  (counter suffix); concurrent first-time index initializations no
  longer race on the WAL journal-mode switch.
- Clip shows an "N/A" badge on browser-internal pages instead of doing
  nothing, and its README starts at API-key generation.
- Re-importing an Obsidian vault no longer duplicates every note: an
  unchanged note is recognized as already imported and skipped, while
  a changed note still lands as a new suffixed copy (imports never
  overwrite).
- On Windows, a concurrent memory writer could crash with "Permission
  denied" instead of waiting its turn: creating the lock file while
  the previous holder's delete was still pending raises a different
  error there, which the retry loop did not treat as "busy". It does
  now, with the same staleness and deadline discipline.

### Security (quality wave 2, 2026-09-25 .. 2026-10-08)

- The import CLI refuses decompression bombs: the export zip's
  `conversations.json` must declare under 1 GiB inflated before it is
  read into memory (a genuine larger export can be unzipped and
  imported as JSON directly). A corrupt or truncated zip now reports
  a clean error instead of a traceback.
- The dashboard's memory edit view no longer renders the file path as
  markup (a synced filename could carry HTML on POSIX); every
  `innerHTML` sink in the embedded UI is now inventoried and pinned
  by a test, so a new one fails the build until classified.

- The tier-3 secret fence now matches case-insensitively on every OS:
  `.ENV` or `server.KEY` no longer slips past sync on case-sensitive
  (Linux/macOS) filesystems. A filename with invalid UTF-8 bytes can
  no longer crash the manifest build, and a file that becomes
  unreadable between manifest and pull returns a clean per-file error
  instead of a server 500.
- The Brain chat pane renders model output as text, never as HTML --
  closing the same stored-injection class as the earlier click-handler
  hardening (model text is steerable by corpus content).

- Dependency floors for the network surfaces: `starlette>=1.3.1` and
  `python-multipart>=0.0.31` are now declared directly (fastapi's own
  range permits versions with published vulnerabilities), and the MCP
  SDK floor rises to `mcp>=1.28.1`. Fresh installs can no longer
  resolve into the known-vulnerable range; `constraints.txt` already
  pinned clean versions for those who use it.

- Bandit triage to zero actionable: scheme allowlists on the two
  user-configurable outbound URLs (a poisoned setting can no longer
  become a `file://` read), SHA1 entity ids marked non-security,
  documented suppressions for the parameterized-SQL false positives.
- The release builder verifies the built repository's actual commit
  identity and hard-aborts on mismatch; the dashboard auth cookie is
  test-pinned to never authenticate PUT/PATCH/DELETE or
  method-override tricks; rate-limiter buckets sweep at a ceiling so a
  caller-controlled identity header cannot grow memory unboundedly.
- The sync hub's bind guard is test-held: a non-loopback bind with an
  empty or revoked-only device registry refuses to start, and the
  unauthenticated health endpoint is pinned to disclose nothing.
- `docs/SECURITY-TEST-MATRIX.md` maps every README security claim to
  the exact tests that hold it, with a gate that fails the build if a
  cited test file is ever renamed or removed.
- Stored XSS in the dashboard closed: a corpus filename (or tag,
  ticket text, session name) containing an apostrophe could execute
  as JavaScript when its row was clicked, because HTML-escaping does
  not survive the browser's entity-decode before onclick JS parses.
  Every event-handler argument is now embedded as a JSON literal and
  then HTML-escaped, and a static gate keeps the vulnerable pattern
  from returning.

### Added (product-gap + quality wave, 2026-08-13 .. 2026-09-25)

- **Hybrid semantic search**: FTS5 fused with local embeddings
  (Ollama `nomic-embed-text`, reciprocal-rank fusion, automatic
  keyword-only degradation when embeddings are unavailable;
  `ATLAS_SEMANTIC_SEARCH=off` kill switch), plus `sextant-embed-index`
  and a nightly index-refresh job surfaced in the doctor.
- **Importers**: `sextant-import` for Obsidian vaults, ChatGPT exports,
  and claude.ai exports, with source auto-detection.
- **Docker path**: Dockerfile + compose recipe (`docs/HOWTO-docker.md`).
- **Sextant Clip** (`extensions/sextant-clip/`): one-click browser
  capture of claude.ai / ChatGPT / Gemini conversations into memory via
  the dashboard's new `POST /api/inbox/conversation` (header-only auth,
  size caps); generic transcript drop-dir ingestion
  (`sextant-transcripts ingest`) accepts `.jsonl`/`.json`/`.md`/`.txt`
  from any tool.
- **Spend visibility**: token usage captured at the provider seam for
  every Brain turn (tasks and interactive chat), Brain `GET /spend`,
  dashboard `/api/spend`, doctor "Token Spend (7d)" line; cost estimates
  from an `ATLAS_MODEL_PRICES`-extendable table (local models cost 0).
- **Safety-gated teardown**: `sextant-uninstall` / `sextant-reset` with
  report-only default, exact-path corpus confirmation, the
  `.sextant-protect` marker, and two-phase validation (nothing is
  deleted unless every confirmation passes).
- **Docs**: `docs/CONFIGURATION.md` (every environment variable, with a
  test that fails if a new env read ships undocumented), `docs/USAGE.md`
  rewritten as the public day-to-day MCP guide, public security-model
  section (capabilities and explicit non-goals), port-conflict and
  backup guidance, `constraints.txt` known-good pins with honesty tests.
- **CI**: Python 3.12 lane; gating `public-package` lane (rebuilds the
  public tree, builds sdist+wheel, twine-checks, pins wheel metadata);
  gating `deps-audit` lane (pip-audit; promoted after the tree audited
  clean); stranger-journey and docs-claims tests run on every push.

### Changed (2026-08-13 .. 2026-09-25)

- Search freshness is incremental: only changed files are re-indexed on
  the search path (measured 4.0x faster sweep; the former
  any-change-full-rebuild cliff is gone; `atlas-fts-rebuild --force`
  remains for recovery).
- Dashboard auth: the authed page load sets an HttpOnly SameSite=Strict
  cookie accepted for GET/HEAD only -- download/export links and the
  live-update streams carry no `?key=` in URLs; mutating routes remain
  header-auth-only (no CSRF surface).
- Auth primitives consolidated into `atlas_plus.auth` (timing-safe
  compare, bearer parsing, sliding-window rate limiter, failure log);
  web, Brain, and MCP compose from one module.
- CLI surfaces brand by invoked name (`sextant --version`, doctor
  header, per-command help never say Atlas when invoked as sextant-*).
- Public packaging metadata: SPDX `Apache-2.0` license expression,
  wheel metadata pinned by CI.

### Fixed (2026-08-13 .. 2026-09-25)

- Interactive remember was dead on fresh installs (background-write
  gate + missing routing defaults) -- found by a first-run usability
  audit on a clean machine.
- Background-write gate drift: one canonical fail-closed allowlist
  predicate everywhere, with a static regression gate (a helper
  previously wrote on `ATLAS_AUTONOMOUS=yes`).
- Three non-atomic memory-write paths (fact append, confidence
  downgrade, contradiction marking) now go through the cross-process
  lock + atomic write-and-replace; concurrent writers proven lossless.
- FTS search output no longer swallows matched terms (Rich markup
  escaping) and corpus text can no longer inject terminal styling.
- Windows reserved device names (CON, NUL, ...) rejected in scopes; a
  scope like `reference:CON` previously hung the server thread.
- `--help` is side-effect free on every command (the Telegram job
  poller used to process jobs when asked for help).

### Security (2026-08-13 .. 2026-09-25)

- Adversarial security review of the built release tree: private-project
  executor extracted and excluded from the public build, hardcoded
  personal rosters replaced with env configuration, internal codenames
  and example names swept, and two honest disclosures added to the
  security section (initial page-load URL token; optional ntfy relay
  transits ntfy.sh unless self-hosted).
- Dependency tree audited clean via pip-audit; quickstart and CI
  upgrade venv-bootstrap pip/setuptools so fresh environments carry the
  fixes.

### Added (launch-readiness arc, 2026-08-02 .. 2026-08-12)

- **Sextant Sync** (new subsystem, `atlas_plus.sync`): multi-device corpus
  sync -- hub/spoke over an authenticated HTTP protocol, content-hash
  manifests with three-way diff, per-device pairing tokens (hashed at rest,
  revocable), conflict quarantine (divergent edits never overwrite; both
  sides keep evidence), federation peers with default-deny path allowlists
  and a proposed-changes inbox, and a hard code-level fence so secrets never
  sync. CLI: `sextant-sync` (serve / pair / devices / revoke / status /
  plan / sync / checkin). Docs: `docs/HOWTO-sync.md`.
- **Self-hosting guide** (`docs/HOWTO-self-hosting.md`): whole-stack server
  deployment -- systemd units, a Tailscale-mesh recipe (recommended) and a
  public VPS recipe behind Caddy with automatic HTTPS, device wiring, and
  hardening notes.
- **`sextant-uninstall`**: safety-first clean removal. Report-only by
  default; deletions require explicit flags plus `--yes`; removing the
  corpus additionally requires typing its exact path back; a
  `.sextant-protect` marker in a corpus root refuses deletion
  unconditionally.
- **`sextant-reset`**: wipe an area and immediately re-scaffold it (same
  safety gates), for clean reinstall/debug loops.
- **`sextant-*` command aliases** for the user-facing family (`sextant`,
  `-init`, `-doctor`, `-mcp`, `-web`, `-brain`, `-backup`, `-transcripts`,
  `-dream`, `-sync`, `-uninstall`, `-reset`); the `atlas-*` names remain.
- **Scheduler outage catch-up**: nightly/weekly jobs missed while the
  machine was off are run once, staggered, at the next start
  (`ATLAS_SCHEDULER_CATCHUP=off` to disable); the doctor warns when the
  nightly family is stale.
- **Doctor first-run visibility**: a "Memory corpus" section with an
  explicit `sextant-init` hint on empty installs; a "Sync" section
  (devices, last check-ins, pending conflicts) when sync is in use.
- Contributor License Agreement (`CLA.md`) and a bug-report issue template.
- Advisory CI lanes: pip-audit and bandit run non-blocking on every push.

### Fixed

- Ticket listings treated archived tickets as live work (phantom open
  tickets fed the SLA checker and dashboards); archive directories are now
  excluded everywhere and ticket IDs are never recycled.
- The dashboard's service-control endpoints ran a blocking PowerShell call
  on the event loop, stalling all clients for seconds at a time.
- Unbounded growth: per-IP auth-failure tracking on the MCP server, the
  sync audit trail, and service log files (size-based rotation) are all
  capped now.
- Piped doctor output crashed with a Unicode error on Windows consoles.
- `requires-python` claimed 3.10 support while the code imports `tomllib`
  (3.11+); the floor is now stated truthfully everywhere.
- Silent exception swallows in the nightly contradiction/reflexion ticket
  paths now log warnings instead of hiding failures.

### Launch cleanup (Sextant public repo, 2026-07-27)

- docs/ curation: the public cut now ships an explicit re-include list only
  (ARCHITECTURE, USAGE, DECAY-AS-BEHAVIOR, INSPIRATION-ENGINE, six HOWTOs,
  seven ADRs). Internal sprint plans, competitive intel, threat plans,
  work summaries, QUICKSTART (machine-specific runbook), AGENTS.md,
  HUMANBLOCKERS.md, WhereFromHere.md, uv.lock, output/, and the personal ops
  scripts no longer ship.
- Builder genericizes retained docs at build time (workspace paths and the
  internal project label); private docs stay operator-accurate.
- Public packaging identity: distribution renamed `sextant-cp` in the built tree
  (import stays `atlas_plus`), description/keywords/classifiers/[project.urls]
  injected by the builder.
- Release gate hardened: names category is now case-insensitive (a lowercase
  ntfy-topic leak got through), new `workspace-path` category, prefix-capable
  allowlist; the builder itself no longer ships (it carries the patterns).
- New public-facing files: CONTRIBUTING.md, SECURITY.md, GitHub Actions CI
  (windows-latest, full suite).
- src docstring/comment sweep: remaining literal workspace-path examples
  genericized; `bulk_archive_tickets.py` now resolves the memory root via
  `atlas_plus.paths` instead of a hardcoded default.

### Release prep (Sextant public fork, 2026-07-05)

- Public name DECIDED: **Sextant** (ATL-022; "Sanctuary" was retired for the
  Sanctuary AI collision). License DECIDED: **Apache-2.0** -- LICENSE (verbatim
  2.0 text) + NOTICE (Protechtus LLC) added; `license` metadata in pyproject.

- The `atlas-memory` kernel `file:///` path dependency moved out of the core
  dependency list into an optional `[kernel]` extra (it was a phantom -- zero
  imports anywhere). The package now installs on machines that are not this one.
- Operator identity parameterized: new `atlas_plus.identity` resolves the identity
  file (`ATLAS_IDENTITY_PATH` -> `identity/user.md` -> first `identity/*.md`) and
  display name (`ATLAS_USER_NAME` -> frontmatter `title:` -> generic). Brain system
  prompt, prime hook, and session_start hook use it; personal-name and employer
  references swept out of `src/` docstrings and comments.
- Cross-platform path defaults: new `atlas_plus.paths` resolves workspace, memory,
  state, projects, and updates paths (env var -> legacy-workspace autodetect ->
  home-relative). ~100 hardcoded workstation-path fallbacks across ~50 modules replaced;
  `ATLAS_UPDATES_FILE` and `ATLAS_WORKSPACE_ROOT` are now honored everywhere.
- Deploy snippets templated (`<ATLAS_PLUS_DIR>` etc. in the Claude config snippets
  and stop hook); `run-weekly-status.ps1` is self-locating; personal name removed
  from deploy comments and the Task Scheduler XML. Remaining: the operational
  `deploy/*.ps1` fleet still hardcodes the local workspace (live Task Scheduler
  targets -- convert alongside a service restart window, not blind).
- Clean-machine boot gate: `scripts/boot-test-clean.ps1` clones to a temp dir,
  scrubs ATLAS_* env + HOME, fresh venv, installs without the kernel extra, and
  exercises imports, both session hooks, console scripts, and a unit subset --
  9/9 PASS on 2026-07-05 (the Sprint 3 exit criterion).
- Sanitization inventory (`docs/SANITIZATION-INVENTORY-2026-07-05.md`) +
  `scripts/release_gate.py` personal-identifier gate for the public push
  (baseline 276 hits, zero live secrets); runtime-code scrubs done: transcript
  watcher DEFAULT_ROOT home-relative, temporal fixture domain genericized.
- SCRUB EXECUTED, both gates green: `scripts/public_exclude.txt` (canonical
  not-shipped list, gitignore-style, shared by the gate and the future public
  repo builder) + `scripts/scrub_public_docs.py` (persona swap in test
  fixtures, operator/placeholder rules in docs; 66 files). release_gate.py now
  reports CLEAN over shippable files; `gitleaks git .` clean over all 514
  commits with `.gitleaks.toml` allowlisting the two redaction tests that
  plant synthetic secrets by design.

### Added

- `atlas-plus` namesake umbrella CLI (overview, `--version`, `commands` discovery of the
  installed atlas-* family) and `atlas-transcripts` CLI (`list` / `search` / `recover`
  over the transcript index) -- both console scripts previously pointed at modules that
  were never built and were DOA on install.
- Entry-point validation test: every `[project.scripts]` target must import and resolve.
- atlas-doctor: tunnel + policy-gate checks; operator secret-rotation checklist (ATL-007).

### Fixed

- `atlas-fts-rebuild` console script (pointed at a nonexistent `fts:__main__`; now a
  proper `main()` that forces a rebuild and exits 0). Stale `atlas-bootstrap` entry
  removed (the package was never built).
- sqlite connection leak in Brain `worker_detail()` on the error path.
- Scheduler `_sla_check` crash + stuck-alert state on a malformed `started_at`.
- ticket_sync executor shredded every Windows repo path (`replace(":", ";")` split
  drive letters, so a Windows drive path split into its drive letter and the rest); repo lists are now
  `;`-separated only, with a regression test pinning intact `cwd` paths.

### Security

- Redaction (ATL-017): JSON-shaped and quoted secrets (`{"api_key": "..."}`,
  `token='...'`) now redact -- the value pattern previously excluded quotes, so the
  dominant secret shape in Brain task results passed through unmasked. Pasted
  provider-prefixed keys (`sk-...`, `ghp_`, `github_pat_`) now redact even when they
  are not this machine's own env values. `RCLONE_CONFIG_PASS` added to the masked
  env-value list.
- The `ATLAS_AUTONOMOUS` kill switch is now a fail-closed allowlist (`on`/`1`/`true`);
  previously any garbage value (e.g. a typo) silently failed OPEN and allowed
  autonomous writes.
- ntfy inbound listener survives non-ASCII messages: a single emoji message on the
  (world-publishable) command topic raised TypeError in the constant-time compare and
  tore down the stream -- an outsider-inducible connection flap. Auth now compares
  bytes, and per-message failures are isolated from the stream loop.
- Telegram allowlist gate fails closed on an empty set (was: allow everyone; only
  reachable by bypassing main()'s startup guard, but a fail-open trap).
- Job poller: the Brain-fallback write-back watcher polled a garbage task id parsed
  from a display string (broken on the happy path), leaving every Brain-fallback
  ticket silently stuck in-progress. The id now flows as data; a dead watcher (404)
  writes back "blocked" visibly.

### Performance

- Excluded the reference/research mirror (~54% of the corpus) from memory_server
  FTS/search/list/catalog/topics AND from all curation walks; orphan inbound-ref map
  tokenized (123 s -> 1.1 s); doctor `collect()` parallelized with per-check isolation
  (~98 min -> seconds-scale).

---

## [0.17] -- TUI ecosystem integration, deep test coverage, docstring 100%, temporal graph full-stack

**Theme:** Achieve 100% public-function docstring coverage; complete the temporal graph across
all five access interfaces (CLI, Brain REPL, Web UI, Telegram, MCP); wire the operator's
TUI companion apps into Brain; and run a
sustained coverage sprint that pushed the test suite past 3,270 tests.

### Added

- Temporal graph accessible from all interfaces: CLI (`--json`, `entities` command),
  Brain REPL (`/temporal-search`, `/temporal-history`, `/temporal-entities`),
  Telegram (`/temporal_search`, `/temporal_stats`, `/temporal_history`, `/temporal_rebuild`),
  Web UI (`/api/temporal/history`, `/api/temporal/entities`), and MCP
  (`temporal_entities_tool`, `temporal_history_tool`, `temporal_search_tool`, `temporal_build_tool`).
- TUI ecosystem Brain wiring: `atlas_tui.BrainClient` + `get_brain_client()` factory;
  Brain proxy endpoints `GET /memory/search` + `POST /memory/remember`; companion TUI apps
  send session events, record domain facts, and queue agent tasks.
- suggest-facts pipeline: `skip_similar_threshold` Jaccard deduplication parameter;
  configurable `ATLAS_SUGGEST_CONFIDENCE_THRESHOLD` env var; `--threshold` flag across
  CLI, curation, Brain REPL, and Web API.
- Web UI Memory tab: Next Actions panel, Curation Health card, Untagged by Scope panel,
  Convergence Flags panel; `/api/memory/suggest-facts` and `/api/memory/suggest-tags`
  endpoints; Temporal Stats staleness warning.
- Brain CLI: `/decay-report`, `/temporal-rebuild`, `/suggest-facts`, `/suggest-tags`,
  `/queue-research`, `/next-actions`, `/gap-report`, `/curation-report`, `/session-log`
  commands; `/health` shows temporal staleness warning.
- Telegram: `/decay_report`, `/temporal_rebuild`, `/suggest_facts`, `/suggest_tags`,
  `/next_actions`, `/curation_report`, `/session_log`, `/gap_report` commands; long-output
  `_reply_long()` splits at the 4,096-char Telegram limit (fixes BadRequest crash).
- `atlas-doctor` TUI Activity panel (scans `.memory/sessions/` for per-app event counts);
  `check_research_gaps()` gap tickets panel.
- Policy gate `warn_only` parameter: denied/unavailable logs a warning and proceeds
  (completes the SHOULD-gate of the write-policy contract).
- Brain server `GET /tasks/export` endpoint (CSV + JSON, capped at 500 rows).
- WebSocket/SSE chat streaming: `POST /chat/stream` SSE relay; browser shows live
  tool-call progress; `progress_fn` fires `tool_call` events.
- `docs/TUI-INTEGRATION.md` integration guide; `ARCHITECTURE.md` and `README.md`
  public-polish passes (generic tagline, env var table, architecture diagram, accurate counts).

### Fixed

- Brain `server.py`: removed three undeclared `_check_auth()` calls in `/workers`,
  `/worker/health`, `/session/{id}/export` that caused NameError -> 500.
- Telegram `cmd_curation_report`, `cmd_temporal_rebuild`, `cmd_next_actions`, `cmd_session_log`
  now use `asyncio.to_thread` (async correctness); duplicate imports removed; positional
  arg bug fixed in `cmd_session_log`.

### Changed

- 100% public-function/class docstring coverage achieved across 50+ files.
- Test suite grown from ~2,015 to 3,270+ tests, covering every `check_*` doctor function,
  all Telegram `cmd_*` functions, and zero-to-full coverage for curation submodules
  (`decay`, `orphan`, `ref_graph`, `contradictions`, `link_check`, `tag_suggest`,
  `rederive`, `suggest_facts`, `duplicates`, `stale`, `weekly_report`) and MCP tool internals.

---

## [0.16] -- Research quality pipeline, gap-report automation, curation CLI completeness

**Theme:** Close the research-gap -> ticket -> research loop end-to-end; add research quality
as a first-class observable; reach full test coverage for dispatcher, curation, and Telegram.

### Added

- Dashboard Research Quality panel (`/api/research-quality-panel`, 60 s HTMX refresh).
- Brain CLI `/research-gaps [N]` and Telegram `/research_gaps [N]`: miss queries with
  ticket and report coverage; `--autoticket` flag files ATL tickets for uncovered gaps.
- Brain CLI `/gap-report [--watch] <topic>` and Telegram `/gap_report <topic>`:
  queue `research_gap` task from REPL or mobile.
- Telegram `/research_quality [topic]` topic filter (scans report frontmatter/filename).
- Web UI Memory tab Untagged by Scope panel (`/api/memory/untagged-scopes`, HTMX).
- `check_untagged_by_scope()` in atlas-doctor + scope breakdown in weekly digest.

### Fixed

- Dispatcher: `classify_result_quality()` heuristic now correctly routes `research_gap`
  ticket titles to the `research_gap` executor kind.

### Changed

- Full test coverage for `dispatcher.py`, Telegram `commands.py` (all `cmd_*` functions),
  and the curation stale/duplicates/weekly_report modules.
- `PLAN-v0.16.md` created; `ARCHITECTURE.md` updated with the research_gap kind and new
  Telegram/Brain CLI commands.

---

## [0.15] -- Ntfy task completions, research quality gate, scope tagging, system health from Telegram

**Theme:** Close the research pipeline with a quality gate and retry; surface system health
from mobile; automate the gap-to-ticket flow.

### Added

- Worker ntfy push on task completion (`ATLAS_NTFY_COMPLETIONS=on`): high-priority
  notification when a task is done or failed.
- `research_gap` executor: extracts topic from ticket title, calls `run_research()`,
  handles dedup (marks done on ValueError) and failure.
- Research retry on low quality: `_retry_low_quality()` step in `run_research()`, gated by
  `ATLAS_RESEARCH_RETRY=on`; re-runs synthesis with a stricter prompt when the initial
  `quality_score` falls below `ATLAS_RESEARCH_RETRY_THRESHOLD`.
- Telegram `/sys_health` (alias `/health`): compact health snapshot (services, worker,
  memory confirmed%/tagged%, pending facts, exhausted tasks).
- `stale_running` count in `task_stats()` (running tasks with heartbeat >30 min old).
- `check_untagged_by_scope()` in atlas-doctor; `--autoticket` flag in curation gaps;
  weekly digest untagged-file hint when `untagged_files > 10`.

---

## [0.14] -- Task telemetry, exhausted-task tracking, Brain CLI /plan and /recent

**Theme:** Make the task lifecycle fully observable: attempt history, exhausted-retry
tracking, a plan view, and per-task retry status surfaced everywhere.

### Added

- Task attempt telemetry: `task_attempts` SQLite table; `record_task_attempt()` +
  `list_task_attempts()`; worker records a row after every execution; Brain CLI `/task <id>`
  shows the attempt-history table.
- Exhausted task tracking: `list_exhausted_tasks()` and `check_exhausted_tasks()`;
  Brain CLI `/exhausted`; Telegram `/exhausted`; Web UI exhausted badge; `exhausted_total`
  in `/tasks/stats`.
- Brain CLI `/plan [N]` and Telegram `/dispatch_plan`: dispatch-eligible todo tickets
  ranked by priority. Brain CLI `/recent [N]` and Telegram `/recent_tasks [N]`.
- Worker heartbeat monitoring: `update_heartbeat()` + `_HeartbeatKeeper` daemon thread
  renews the lease every `ATLAS_WORKER_HEARTBEAT_INTERVAL` seconds.
- Research quality gate: `_apply_quality_gate()` checks word count and zero-citation
  conditions; writes `quality_gate_passed:` / `quality_gate_flags:` frontmatter.
- Auto-session-log scheduler job (daily 23:30 UTC); `atlas-sprint-summary write-session-log` CLI.

### Changed

- `ARCHITECTURE.md` updated (task_attempts table, heartbeat keeper, auto-session-log,
  new env vars); `the Testing section of docs/ARCHITECTURE.md` synced.

---

## [0.13] -- Research dedup body-recall, atlas-doctor summary, Brain CLI coverage sprint

**Theme:** Harden the research pipeline (dedup, quality gate, retry), make atlas-doctor
comprehensive, and reach full Brain CLI test coverage.

### Added

- Research dedup body-recall: a secondary signal in `find_similar_research_reports()`
  (fraction of topic tokens in the first ~300 body words * 0.6) catches differently-titled
  reports on the same topic.
- `atlas review-memory summary`: aggregate memory-health dashboard (total files, confirmed%,
  tagged%, avg health, orphan candidates, hub files, stale confirmed).
- `suggest-tags` summary stats (`no_suggestion_count` + `already_tagged_count`).
- Full Brain CLI command test coverage (30+ commands).

### Fixed

- `write-session-log` "today"/"yesterday": `_is_date()` extended to match
  `YYYY-MM-DD HH:MM:SS` for correct git date filtering.
- Brain CLI `/research-index` `ValueError` on a 5-element tuple unpack after the tuple
  grew to 6 fields.

---

## [0.12] -- Sprint summary generator, memory reference graph, escalation fixes

**Theme:** Instrument the build process itself (sprint summary), add memory-graph topology
(hub detection), and harden the escalation + dispatch pipeline.

### Added

- Sprint summary generator (`sprint_summary.py` + `atlas-sprint-summary` CLI): parses git
  log by sprint tag, extracts test counts, emits table/agents-md/session-log/JSON.
- Memory reference graph: `ref_graph.py` (`find_hub_files()`); `atlas review-memory ref-graph`;
  `check_ref_graph()` in atlas-doctor; Brain CLI `/loop`.
- Research abstract injection (`## Summary` -> `abstract:` frontmatter) and cross-links
  column (`cross_ref_count`) in research-index.
- `test_brain_server.py` (37 tests: auth middleware, health, dispatch-stats, scheduler,
  routing, credit, rate-limit).

### Fixed

- Escalation: `verify` and `claude_supervisor` added to `_NON_AGENT_KINDS` so verify
  failures reopen the ticket rather than spawning a new Claude Code escalation task.

### Changed

- `README.md` complete rewrite: automation-loop diagram, all services, Brain CLI commands,
  scheduler jobs, docs table, MCP tools table.

---

## [0.11] -- Ticket reopen tracking, memory orphan detection, verify pipeline

**Theme:** Close the automated verify loop (run pytest after agent completion) and make
orphaned memory files and chronically-reopened tickets first-class observables.

### Added

- Auto-verify pipeline: `_verify` executor runs the full pytest suite; `create_verify_task()`
  queues verify after agent completion (`ATLAS_VERIFY_TICKETS=on`);
  `_reopen_ticket_from_verify_failure()` reopens the ticket on test failure; verify badge in
  the Web UI ticket board.
- Memory orphan detection: `orphan.py` composite `orphan_score`; `atlas review-memory orphans`;
  `check_orphans()`; Brain CLI `/orphans`; Telegram `/orphans`.
- Ticket reopen count: `Ticket.reopen_count` incremented on every todo transition; Web UI
  "Reopened Nx" badge; atlas-doctor `high_reopen` list (>= 3x).
- Research cross-links: `inject_cross_refs()` scans `references:` URLs against
  `.memory/reference/`.

### Changed

- `ATLAS_RESEARCH_DEDUP_DAYS` env var drives `run_research()` `max_age_days` (default 30).

---

## [0.10] -- Automated ticket dispatch, quality gate, dispatch observability

**Theme:** Fully automate the ticket -> task -> result -> reopen loop with quality scoring,
SLA alerting, and a dedicated dispatch-stats panel.

### Added

- Automated ticket dispatcher (`dispatcher.py`): `_ticket_dispatch` scheduler job (every
  10 min); agent + priority maps; marks ticket in-progress after dispatch.
- Result quality gate: `classify_result_quality()` 0-10 score; `reopen_ticket_if_low_quality()`
  reopens when score < `ATLAS_TICKET_QUALITY_THRESHOLD`; wired into `worker._finish_task()`.
- Dispatch observability: `GET /dispatch-stats`; Web UI dispatch-stats badge;
  `check_dispatcher()` in atlas-doctor; ntfy push on dispatch.
- Verifier executor (`_verify`) auto-queued after agent completion.

---

## [0.9] -- Research index CLI, freshness scoring, memory file health, link validation

**Theme:** Make the research library self-maintaining: index it, score freshness, check
link rot, score file health, and surface gaps as auto-filed tickets.

### Added

- `atlas review-memory research-index` (date/score/citations/words; `--since`, `--min-score`,
  `--sort`, `--json`); Brain CLI `/research-index`.
- Research freshness score (`compute_freshness_score()` linear decay 1.0 today -> 0.0 at
  365 days) injected to frontmatter.
- Memory file health score (`compute_file_health()` composite of tags + confirmed + updated
  + confidence); `atlas review-memory health-score`.
- Research link validation: `check_url()` HEAD+GET fallback; concurrent `check_report_links()`;
  `remove_broken_links()` `--fix`.
- Memory tag auto-suggestion (`tag_suggest.py`) + nightly scheduler job (04:15 UTC).
- Weekly Brain digest push (Monday 09:00 UTC) via ntfy.

### Fixed

- Agent dedup: `ValueError` on duplicate research now marks the task done (not failed).
- `_topic_tokens()` hyphen-split fix (`[a-zA-Z]{4,}`).

---

## [0.8] -- Research quality scoring, citation tracking, result digests, memory trends

**Theme:** Give every research report a deterministic quality score and provenance trail;
add a memory-trend time series; surface Brain task result digests.

### Added

- Research quality scoring (`score_research_report()` deterministic 0-1) + nightly backfill
  (04:10 UTC).
- Research citation tracking (`extract_report_citations()` + `references:` frontmatter).
- Research topic deduplication (`find_similar_research_reports()` Jaccard `threshold=0.5`;
  `--force` bypass).
- Fact provenance trail: `session_id`/`task_id` on `append_fact()` + `memory_remember()`;
  `source_session:`/`source_task:` frontmatter; `memory_remember_tool_v2`.
- Memory trends: daily job (04:05 UTC) appends to `.atlas/memory-trends.jsonl`; atlas-doctor
  Memory Quality panel sparkline + delta.
- Brain task result digest (`result_digest` column; Qwen3:1.7b, `ATLAS_DIGEST_RESULTS=on`).
- Memory git autocommit (`ATLAS_MEMORY_AUTOCOMMIT=on`).

---

## [0.7] -- Memory topic index, duplicate detection, Brain session export, Telegram memory access

**Theme:** Give memory a topology (topic cloud/index) and add self-service memory access
from Telegram and Brain CLI export.

### Added

- Memory topic index (`_build_topic_index()`; `/api/memory/topics`; `memory_topics_tool`).
- Duplicate fact detection in `memory_remember_tool` (`_jaccard()` + `_find_duplicate()`,
  FTS search, Jaccard >= 0.45; `possible_duplicate` in response).
- Brain session export (`session_export_markdown()`; `GET /session/{id}/export`).
- Telegram `/memory <query>` (FTS5 search) and `/confirm <path>`.
- Confidence decay for stale confirmed facts (`downgrade_stale_confirmations()`;
  `_unconfirmed_decay_weekly` job, Sunday 03:40 UTC).
- Web UI dark/light theme toggle.

### Fixed

- `json.dumps(default=str)` handles PyYAML date objects in the `last_confirmed` column.

---

## [0.6] -- Automated DB backup, task deduplication, FTS confirmed-fact scoring, anti-memory propagation

**Theme:** Make memory writes self-protecting (dedup, anti-propagation, DB backup) and add a
per-worker health API.

### Added

- `atlas-db-backup` CLI (WAL-safe `VACUUM INTO`; list/restore/prune/status); daily job
  (02:00 UTC); `check_db_backup()`; `ATLAS_DB_BACKUP_KEEP` (default 14).
- Task dedup at `/task` (`find_duplicate_pending()` before `create_task()`).
- FTS re-ranking blends BM25 65% + mtime 20% + `last_confirmed` 15% (safe column migration).
- Anti-memory propagation (`propagate_anti_rejection()` flags keyword-matching files with
  `anti_flagged: true`).
- `worker_detail()` per-worker stats; `GET /worker/health`; `check_worker_detail()`.

### Fixed

- FTS ESCAPE bug: corrected single-quote escaping (now uses a pipe escape char).
- Confidence decay correctly skips no-`last_confirmed`, already-low, archive, and
  recently-confirmed files.

---

## [0.5] -- Brain CLI 45+ commands, SLA alerting, Telegram /watch, Claude Code escalation

**Theme:** Promote the Brain REPL to a full operational console; add SLA-breach alerting and
escalation to Claude Code for complex failures.

### Added

- Claude Code escalation pipeline (`escalation.py`: failure/quality gates, circuit breaker);
  Telegram `/claude` + `/supervisor`; Web UI Ask Claude panel; `claude-supervisor` weekly
  executor.
- SLA alerting: `_sla_check()` scheduler job (every 10 min); `ATLAS_SLA_MINUTES`; ntfy
  high-priority push on breach; atlas-doctor SLA panel.
- Brain CLI promoted to 45+ commands (tasks/submit/approve/reject/search/agents/sessions/
  browse/save/stats/priority/retry/escalate/kill/watch/verify/export-session ...).
- Telegram `/watch <task_id>` (polls every 15 s to terminal state).
- Scope inference for extracted facts (`_infer_scope()`).
- FTS5 semantic re-ranking (BM25 0.75 + recency 0.25 + 1.2x authority boost), scores 0-1.

### Fixed

- FTS5 dedup collapses same-path multi-matches to the highest-scoring row.
- `/search` confidence-band display (was a dead code path).

---

## [0.4] -- Convergence pipeline, stale decisions, re-derivable detection, 1000-test milestone

**Theme:** Build the full memory curation pipeline (convergence scanning, stale-decision
review, re-derivable fact detection) and run a broad coverage sprint to 1,000 tests.

### Added

- Convergence integration (`check_convergence()`; `/convergence`; `convergence_report`
  executor; nightly job Sunday 03:35 UTC).
- Stale Decisions tracking (`atlas review-memory decisions`, flags >90-day unreviewed;
  `check_decisions()`; Web UI panel).
- Re-derivable memory detector (`atlas review-memory rederive`; `check_rederivable()`).
- Mining-source auto-trigger in the Stop hook (`ATLAS_DISABLE_TRANSCRIPT_MINING=1` kill switch).
- New test modules reaching the 1,000-test milestone (session_patterns, memory_agent,
  temporal_graph_scoring, contradictions, hook_entry, renderer, search_log, anti, fts,
  versioning).

### Fixed

- `session_patterns.py`: fixed `build_cooccurrence` return-type ambiguity; removed a dead
  `isinstance` guard in `save_patterns`.

---

## [0.3] -- Session narrative, routing stats, Web UI expansions, research web search

**Theme:** Expand the Brain's self-awareness: cross-session narrative, routing observability,
research web search, and transcript mining.

### Added

- Session narrative (`session_narrative.py`: open loops, direction signals, energy; weekly
  job Sunday 03:55 UTC; Web UI panel; `atlas review-memory narrative`).
- Routing stats (`GET /routing/stats`; Web UI Agents-tab panel; `/diagnostic` routing stats).
- atlas-doctor worker liveness check (`check_worker_status()`).
- Research agent web search (DDG Instant Answer + SearXNG; `ATLAS_RESEARCH_WEB_SEARCH=on`;
  result cache).
- Curation gaps `--autofile` (stub `.memory/gaps/` files); `TranscriptMiningSource`;
  `atlas review-memory convergence`.
- Epistemic provenance: `memory_confirm_tool` + `confirm_fact()` + `mark_contradiction()`
  (`first_observed`, `source`, `confidence`, `last_confirmed`).
- `docs/ARCHITECTURE.md` created.

### Fixed

- `date.today()` UTC/local drift in `routing.py`.
- `web/app.py` double-error bug (error shown over result).
- Memory path traversal in `memory_confirm` (`_safe_resolve()`).
- Malformed-JSON crash: Ollama 200 + bad body now raises `ValueError`.

### Changed

- Ticket loop closed (task done/failed/blocked -> ticket done/todo/blocked); assignee wired
  as agent hint; smart routing default on; `ATLAS_LOCAL_ONLY` mode.
- `list_tasks()` gains `sort_by` + `sort_desc` + rowid tiebreaker.

---

## [0.2] -- Brain v0.2, MCP memory server, session summarizer, opt-in remembering

**Theme:** Build the core Atlas stack: MCP memory server, Brain agent (Qwen3, 8-agent
registry), session summarizer, opt-in fact extraction, and harden the foundation.

### Added

- MCP read-only memory server (`atlas_plus.mcp.memory_server`) with the memory list/read/
  frontmatter/search/remember/anti/decision tools.
- Session summarizer (`atlas-summarize-session`): Stop hook writes `.memory/sessions/` +
  `updates.txt`; git diff captured to `.atlas/fsdiffs/`.
- Brain v0.2: local Qwen3 orchestration agent, async task system, 8-agent registry,
  Web UI v0.5.0 (7 tabs), self-improvement loop, credit fallback to Claude Haiku.
- Decision memory type (`memory_remember_decision_tool`: `revisit_if`, `conditions`,
  `alternatives_rejected`); routing.yaml decision/constraint/observation scopes.
- Task-to-memory pipeline (`PendingFacts` table + Web UI panel; high-confidence
  claude-code facts auto-approved at >= 0.95).
- FTS5 full-text search (confidence bands, miss logging, LIKE-wildcard escaping,
  `_safe_resolve()` path-traversal guard).
- Personas framework; skills/runbooks tools; `project_state_tool`; ticket system tools.
- `ATLAS_AUTONOMOUS` kill switch enforced at all write primitives.

### Fixed

- Ollama tags fetched once per refresh (N -> 1) via a 15 s TTL cache.
- OpenCode exception handling; `run-brain` env source fix.

### Security

- Brain and Web UI bound to loopback with fail-closed Bearer auth (`hmac.compare_digest`);
  Cloudflare named tunnel + Access Layer 1 (email + service-token policy, default-deny).
- Backups use the crypt remote (`gdrive_crypt:`); `_SECRET_PATTERNS` hard-excludes Tier 3
  files regardless of caller.
- `ATLAS_PARANOID=1` gates JWT/RSA enrollment (off by default).
