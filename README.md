<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://usesextant.com/brand/social/readme-banner-dark-2560x640.png">
  <img alt="Sextant" src="https://usesextant.com/brand/social/readme-banner-light-2560x640.png">
</picture>

# Sextant

[![CI](https://github.com/protechtus/sextant/actions/workflows/ci.yml/badge.svg)](https://github.com/protechtus/sextant/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/protechtus/sextant/blob/main/LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![PyPI](https://img.shields.io/pypi/v/sextant-ai.svg)](https://pypi.org/project/sextant-ai/)

> Every LLM session should start with the context of every previous session -- without manual priming.

Sextant gives your AI assistant a memory that lasts from one session to the next, kept on your own machine.
It keeps what your sessions learn as plain Markdown notes on your disk, lets every later session search
them, and hands a new session your key context when it starts. It can also run background jobs on a local
model, such as a nightly pass that tidies the notes; that part is optional.
Your assistant reaches it through MCP (the Model Context Protocol, the plug-in standard that clients like
Claude Code, Claude Desktop and Cursor use to reach outside tools). No cloud service is required.
It is for people who already work in a terminal or desktop MCP client and are comfortable running a few commands.

```text
mkdir sextant-install           # any name: a folder for the install (the next lines put .venv inside it)
cd sextant-install
py -3 -m venv .venv             # needs Python 3.11+; macOS/Linux: python3 -m venv .venv
.venv\Scripts\Activate.ps1      # macOS/Linux: . .venv/bin/activate
pip --version                   # STOP unless this names .venv
pip install sextant-ai          # NOT `pip install sextant` (an unrelated project)
sextant init                    # makes .memory (your notes, plain Markdown) and .atlas (state) in your HOME folder
sextant setup                   # one numbered section per client: run the line in yours, then restart the client
sextant verify                  # proves the round-trip
```

Newest build between releases: `pip install git+https://github.com/protechtus/sextant` in place of the install line.
One command per line (no `&&`: PowerShell 5.1 has none; when a line fails, stop there), about ten minutes, Python 3.11 or
newer. The package on PyPI is `sextant-ai` (first release: `0.1.0`; the PyPI badge above shows the latest).
Have your client installed first (Claude Code:
`claude --version` prints a version); nothing here installs it. When a line fails, or you are on Git Bash or WSL, the
notes for each line are under [Quickstart](#quickstart) below, with the full walk-through.

**Was it measured?** Yes. The question a memory layer has to answer is whether an assistant that searches
it finds the right fact from a long history. That was tested on a public long-memory benchmark, and the first
run went badly: the method, the results and what was fixed are in [Measured](#measured) below and in the
write-up at [usesextant.com/longmemeval](https://usesextant.com/longmemeval/).

**New to GitHub, or stuck on an error?** [New to GitHub? Start here](https://github.com/protechtus/sextant/blob/main/docs/NEW-TO-GITHUB.md)
explains what Git, Python, pip and PATH are, checks each one with you, and lists the common error messages with their fix.

**Who this is for:** people who use a terminal- or desktop-based MCP client --
Claude Code, Claude Desktop, Cursor, Codex CLI, opencode, or any other MCP
client -- and are comfortable typing a few commands into it (the install
above needs no clone and no Git). If you only use claude.ai in the browser, Sextant
cannot connect to it yet; the closest partial path is
[Sextant Clip](https://github.com/protechtus/sextant/blob/main/extensions/sextant-clip/README.md), and it still needs the
install below first. Being honest about that now saves you ten minutes.

**Already using Claude Code's built-in memory?** Keep it if it is working:
it is free, it is editable local markdown with an index, and for one person
in one client on one machine it is often enough. Sextant is for when that
stops being true -- one corpus shared across every MCP client, across
machines (sync), and across repos; full-text plus local semantic search
over all of it; confirmations and anti-memories; a scheduled
re-verification pass that flags what needs rechecking; and importers for
the notes you already have (Obsidian, ChatGPT/Claude exports). Claude
Code's memory is per-project and, per its docs, not shared across
machines; if that has never bothered you, the built-in is the right call.

**Quick facts:**

*This page describes the `main` branch. The 0.1.1 release that `pip install sextant-ai` installs today is a little behind it: the
claims board and its five tools and the Telegram question tool come with the next release, and so do 20 of the `sextant-*` command names in
the table further down (0.1.1 has every one of those commands except the claims board under its `atlas-*` name).*

- 36 MCP tools -- memory read/write, hybrid search (keyword full-text search out of the box; fused with local semantic embeddings once a local embedding model is running and the index is built), temporal knowledge graph, tickets, project state, a claims board for sessions working side by side
- Local Brain -- a background task agent running on Ollama (a free local-model runtime; any OpenAI-compatible server works too) with a durable task queue, worker leases, and retries
- Telegram bot for full mobile control; scheduled nightly memory-hygiene jobs
- Session hooks for Claude Code, two of them:
  - **Session start** primes the session by itself: your identity notes, house rules, the clock and the current
    project's note are injected before your first message. It is read-only and safe to enable immediately. Facts
    saved with `sextant remember` come back through search, not through the hook.
  - **Session end** summarizes the session. It does nothing until `ATLAS_SESSION_AUTONOMOUS=on` (or
    `ATLAS_AUTONOMOUS=on`) reaches the hook process. That process does not inherit your shell's variables, so put
    `--env ATLAS_SESSION_AUTONOMOUS=on` on the hook command, as
    [GETTING-STARTED explains](https://github.com/protechtus/sextant/blob/main/docs/GETTING-STARTED.md#switching-the-stop-hook-on-and-testing-it-by-hand).
    The summary itself needs a model it can reach: Ollama, or a provider key with `ATLAS_LOCAL_ONLY=off`.
  - Where the two entries come from: section 3 of `sextant setup` prints them for a pip install. In the
    repository they are [`deploy/session_start_hook.json`](https://github.com/protechtus/sextant/blob/main/deploy/session_start_hook.json)
    and [`deploy/stop_hook.json`](https://github.com/protechtus/sextant/blob/main/deploy/stop_hook.json).
  - Other clients have no session hooks: `sextant-session-start` prints the same priming text to paste into
    their instructions file, and the MCP server tells every client's agent to search memory first.
- Settings are environment variables named `ATLAS_<NAME>`, and every released version reads that spelling. On
  `main`, and from the next release on, each one can also be spelled `SEXTANT_<NAME>`; setup, doctor and the
  other commands then name settings the way you spelled them
  ([the rule](https://github.com/protechtus/sextant/blob/main/docs/CONFIGURATION.md)).
- Thousands of automated tests, run in CI on Linux, macOS, and Windows on every push

## What it does

| Problem | Sextant's answer |
|---------|------------------|
| Each LLM session starts from scratch | MCP memory server exposes curated facts to any MCP-aware client |
| Transcripts accumulate but are never mined | A stop hook summarizes each session (once `ATLAS_AUTONOMOUS=on`); suggest-facts proposes durable memory updates |
| Facts silently go stale | Temporal knowledge graph + decay tracking; a scheduled re-verification pass re-checks overdue facts and reports what no longer holds |
| Manual tasks pile up across agents | Brain task queue dispatches work to local model workers, with an optional post-run test check that reopens a ticket on failure |
| System health is invisible | `sextant-doctor` self-health CLI, HTMX web dashboard, notification digests |
| Good web-chat threads are trapped in the browser | **Sextant Clip** ([extensions/sextant-clip](https://github.com/protechtus/sextant/blob/main/extensions/sextant-clip/README.md)): one click sends the claude.ai / ChatGPT / Gemini chat you are reading into your memory -- no more begging the model for a markdown export |

## Quickstart

> **First time installing from GitHub, or something is not working?** Read
> [New to GitHub? Start here](https://github.com/protechtus/sextant/blob/main/docs/NEW-TO-GITHUB.md) first.
> It explains what each piece is, checks your computer with you, and lists the common errors with their fix.

> **Installing with an AI agent?** Tell it: *"Read https://usesextant.com/agent-install.md and
> follow it."* The same runbook ships here as [docs/AGENT-INSTALL.md](https://github.com/protechtus/sextant/blob/main/docs/AGENT-INSTALL.md): numbered
> steps, a verify command after each, and explicit points where the agent must ask you first.

Supported platforms: Windows, Linux, macOS; Python 3.11+. Git is needed only for the clone path below;
`pip install sextant-ai` needs none.
You also need an MCP client to connect to -- the walkthrough below uses the
Claude Code CLI. If `claude --version` prints nothing, install Claude Code
first ([anthropic.com/claude-code](https://claude.com/product/claude-code) has
the installer for each OS); nothing in this quickstart installs it for you.
Using Codex CLI or opencode instead? `sextant setup --client codex` and
`sextant setup --client opencode` print their registration forms, and
[GETTING-STARTED section 4](https://github.com/protechtus/sextant/blob/main/docs/GETTING-STARTED.md#4-wire-your-mcp-client) explains what they do and do not get.

Prefer containers? Generate a `.env` with your keys first (at minimum
`ATLAS_MCP_TOKEN`; `ATLAS_WEB_API_KEY` for the dashboard; `docker-compose.yml`
reads every setting by its `ATLAS_` name, so in `.env` keep the `ATLAS_` spelling for all of them), then
`docker compose up -d mcp web` -- both steps in [docs/HOWTO-docker.md](https://github.com/protechtus/sextant/blob/main/docs/HOWTO-docker.md).

**Installed with `pip install sextant-ai` (the block at the top)? You are done installing: skip the clone
blocks below.** What is left: `sextant init`, then `sextant setup` and run the line it prints for your client,
restart the client, then `sextant verify`. Use the line `sextant setup` prints, not the hand-typed
`claude mcp add` lines further down: those are written for a clone, and setup's line carries the real paths
of your install. Files this README names under `deploy/`, and `constraints.txt`, live in the repository, not
in the package: the hook entries come from section 3 of `sextant setup`, and the `docs/` links open on GitHub.
To update later: `pip install -U sextant-ai`.

**What the lines at the top do, and what to do when one fails:**

- `mkdir sextant-install`, then `cd sextant-install`: a folder that holds the install and nothing else. The next
  line creates `.venv` in whatever folder the window is in, so without these two lines it lands wherever you
  happened to be. Your notes do not go into this folder (see `sextant init` below), and you can delete it and
  install again without losing them.
- `py -3 -m venv .venv`: on Windows `py -3` takes the newest Python 3 installed; it must be 3.11 or newer
  (`py --list` shows what you have; name one with `py -3.13` or `py -3.11`). macOS/Linux:
  `python3 -m venv .venv` (3.11+). If this line fails, stop: the lines after it would run against your
  system Python instead of the new environment.
- `.venv\Scripts\Activate.ps1` is the PowerShell form; Git Bash: `. .venv/Scripts/activate`; macOS/Linux:
  `. .venv/bin/activate`. Every NEW window needs this line again before `sextant` is found.
- `pip --version`: STOP unless this names `.venv`: the venv or its activation failed (delete `.venv`, fix the line
  above). PowerShell said "running scripts is disabled"? Run `Set-ExecutionPolicy -Scope Process RemoteSigned`
  (this window only), then the Activate line again.
- `pip install sextant-ai` is the released package; NOT `pip install sextant` (an unrelated project that takes over
  the `sextant` command; from 0.1.1 on, `sextant-doctor` names the way back). It needs no Git.
- `sextant init` makes two folders in your home folder (`~`), not in the install
  folder: `.memory` is the corpus, your notes as plain Markdown files, and `.atlas` is the state (the search
  index and what Sextant keeps for itself). It prints both paths and creates only what is missing, so running
  it again is safe. To put them somewhere else, set `ATLAS_MEMORY_ROOT` and `ATLAS_STATE_DIR` before this line
  ([docs/CONFIGURATION.md](https://github.com/protechtus/sextant/blob/main/docs/CONFIGURATION.md)).
- `sextant setup` writes nothing: it prints one numbered section per client (Claude Code is section 1; Claude
  Desktop and Cursor share section 2; Codex is 2b; opencode is 2c) and two optional sections after them. You
  need ONE section, the one for your client: run its line or merge its block, then restart the client. To
  print only your part: `sextant setup --client claude-code` (or `claude-desktop`, `cursor`, `codex`,
  `opencode`). `sextant verify` proves the round-trip; your client is connected once the setup line has run.
- For the newest build between releases, replace the install line with
  `pip install git+https://github.com/protechtus/sextant`; over an installed release add `--force-reinstall --no-deps`
  (main carries the release's version number, so pip otherwise answers "Requirement already satisfied" and installs
  nothing). The `pip install git+...` form needs Git (`git --version`; "Cannot find command 'git'" means it is
  missing or the window is older than the install). The newest build without Git:
  `pip install https://github.com/protechtus/sextant/archive/refs/heads/main.zip`
- In WSL, make the folder and its `.venv` in the Linux home (for example `~/sextant`), not under `/mnt/c`: on a
  Windows drive the install takes about ten times as long and every command starts slowly.

The rest of this section installs from a clone (the clone also gives you the docs and the test
suite; `sextant verify` and `sextant setup` work in every kind of install). Two other
ways once you know what you want:
`pip install git+https://github.com/protechtus/sextant.git` installs the current
main without a clone (with the optional layers:
`pip install "sextant-ai[telegram,summarizer] @ git+https://github.com/protechtus/sextant.git"`;
`sextant setup` and `sextant verify` then replace every clone-only step), and
`pip install sextant-ai` installs the released
package from PyPI (`0.1.0` is the first release). Do NOT `pip install
sextant` -- that is an unrelated third-party package (a helm-charts CLI), not
this project.

**Git Bash / MSYS on Windows?** Follow the PowerShell block's LAYOUT, not the
Linux one: a Windows venv has `.venv/Scripts/python.exe` and no `.venv/bin/`
(the Linux paths fail, or worse, register an MCP command that only breaks
later inside Claude Code). `py -3 -m venv .venv` works in Git Bash, forward
slashes are fine, and in `claude mcp add` use
`"$(pwd -W)/.venv/Scripts/python.exe"` (the real `C:/...` path).

Windows (PowerShell):

Before the block: `py --list` must show a 3.11 or newer, and the venv line
should name it by number (`py -3.12 -m venv .venv`). A plain `python -m venv`
on an older interpreter fails before Sextant is involved (an `ensurepip ...
exit status 101` or similar, plus a half-made `.venv` to delete before
retrying), and `pip install` on an older Python stops with
`requires a different Python: 3.10.x not in '>=3.11'` and installs nothing.
Installing with `--no-build-isolation` needs setuptools 77 or newer in that
environment first (`pip install -U setuptools`). A NON-editable install from a
clone (`pip install .`, `uv pip install ./sextant`) builds inside the clone and
leaves `build/` and `src/sextant_ai.egg-info/` there (both gitignored); delete
`build/` before reinstalling after a `git pull`, because setuptools reuses it and
a module removed upstream would still be installed. The editable install below
(`-e`) leaves only the egg-info.

```powershell
git clone https://github.com/protechtus/sextant.git; cd sextant
py -3 -m venv .venv   # needs Python 3.11+ (check: py --list; install: winget install Python.Python.3.12 or python.org)
.\.venv\Scripts\python.exe -m pip install -U pip setuptools
.\.venv\Scripts\python.exe -m pip install -e ".[dev,telegram,summarizer]"

# Smoke it (venv-qualified so nothing depends on PATH or activation):
.\.venv\Scripts\sextant.exe --version
.\.venv\Scripts\sextant.exe commands

# Scaffold your memory corpus (safe to re-run; lands in ~\.memory and ~\.atlas):
.\.venv\Scripts\sextant-init.exe

# Prove it: starts the server the way a client would, writes one fact, searches it back (ROUND-TRIP: OK):
.\.venv\Scripts\sextant.exe verify
```

The block above is safe to copy and paste whole. PowerShell runs each line as it
arrives and waits at the last one: press Enter once more to run it.

Optional, and NOT part of the paste: to keep your memory somewhere other than your
user folder, run these BEFORE `sextant-init`. A `$env:` line lasts only until the
window closes, so save the same four values with `setx` too (for example
`setx ATLAS_WORKSPACE_ROOT C:\sextant-data`), or the next window, the hooks and your
client will look in the default place and find nothing.

```powershell
$env:ATLAS_WORKSPACE_ROOT = "C:\sextant-data"        # re-roots the three below
$env:ATLAS_MEMORY_ROOT    = "$env:ATLAS_WORKSPACE_ROOT\.memory"
$env:ATLAS_STATE_DIR      = "$env:ATLAS_WORKSPACE_ROOT\.atlas"
$env:ATLAS_PROJECTS_ROOT  = "$env:ATLAS_WORKSPACE_ROOT\projects"
```

Optional, for contributors: the full test suite (thousands of tests, about 7 to 10
minutes; long rows of dots are progress, not a hang; the telegram and summarizer tests
skip unless those extras are installed). You do not need it to use Sextant.

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Linux / macOS:

Before the block: you need a Python 3.11+ as `python3`, plus git. Fedora and
other RPM distributions: `sudo dnf install git python3` is the whole
prerequisite (the venv module and pip come with it). Stock macOS does not
have one -- the first `git` or `python3` run pops the Xcode Command Line Tools
dialog (let it finish; its Python is too old anyway), then install from
[python.org](https://www.python.org/downloads/) or `brew install python@3.12`.
Ubuntu 24.04 ships Python 3.12, but creating a venv needs
`sudo apt install python3.12-venv` first -- if you skip it, the venv error
message names the exact package; delete the half-made `.venv` it leaves behind
before retrying with the package installed (the no-sudo fallback in
GETTING-STARTED, `venv --without-pip`, works on top of it as is).

```bash
git clone https://github.com/protechtus/sextant.git && cd sextant
python3 -m venv .venv        # needs 3.11+ (check: python3 --version)
.venv/bin/python -m pip install -U pip setuptools
.venv/bin/python -m pip install -e ".[dev,telegram,summarizer]"

# Smoke it:
.venv/bin/sextant --version
.venv/bin/sextant commands   # discover the whole CLI family

# Scaffold your memory corpus (safe to re-run; lands in ~/.memory and ~/.atlas):
.venv/bin/sextant-init

# Prove it: starts the server the way a client would, writes one fact, searches it back (ROUND-TRIP: OK):
.venv/bin/sextant verify
```

The block above is safe to copy and paste whole.

Optional, and NOT part of the paste: to keep your memory somewhere other than your
home folder, run these BEFORE `sextant-init`, and put the same exports in your shell
profile so the next terminal, the hooks and your client agree.

```bash
export ATLAS_WORKSPACE_ROOT="$HOME/sextant-data"     # re-roots the three below
export ATLAS_MEMORY_ROOT="$ATLAS_WORKSPACE_ROOT/.memory"
export ATLAS_STATE_DIR="$ATLAS_WORKSPACE_ROOT/.atlas"
export ATLAS_PROJECTS_ROOT="$ATLAS_WORKSPACE_ROOT/projects"
```

Optional, for contributors: the full test suite (thousands of tests, about 7 to 10
minutes; long rows of dots are progress, not a hang; the telegram and summarizer tests
skip unless those extras are installed). You do not need it to use Sextant.

```bash
.venv/bin/python -m pytest tests -q
```

(`[dev,telegram,summarizer]` pulls everything the full test suite exercises;
plain `.[dev]` works if you skip those features. Prefer activating the venv?
`.venv\Scripts\Activate.ps1` / `source .venv/bin/activate` makes the bare
`sextant` commands work everywhere below.)

Everything resolves home-relative by default (`~/.memory` for the knowledge corpus,
`~/.atlas` for derived state, `~/.atlas/updates.txt` for the chronological log). Override with
env vars: `ATLAS_MEMORY_ROOT`, `ATLAS_STATE_DIR`, `ATLAS_WORKSPACE_ROOT`,
`ATLAS_IDENTITY_PATH`, `ATLAS_USER_NAME`.

One trap if you override: an env var set only in your shell profile
(`.zshrc`, `.bashrc`, PowerShell `$PROFILE`) reaches the MCP server only
when the client was launched from that shell. A GUI-launched Claude Code
(Dock, Start menu, IDE panel) never reads your profile, and the server
silently falls back to `~/.memory`. Bake overrides into the registration
instead: `claude mcp add -s user sextant -e ATLAS_MEMORY_ROOT=/your/path -- ...`.

Connect it to Claude Code with one command. The install prints its own,
with the interpreter path quoted and any `ATLAS_*` path override you set
baked in (required if you relocated the corpus above):

```
.\.venv\Scripts\sextant.exe setup --client claude-code    # Windows
.venv/bin/sextant setup --client claude-code              # Linux / macOS
```

Or type it (CLONE INSTALLS ONLY: a pip install has no clone and no `.venv` here, so use the line
`sextant setup` prints) -- run it from your sextant clone, then restart Claude Code.
`-s user` registers it for your whole account (without it, the default
`local` scope ties the server to this one directory, and it silently will
not exist when you open Claude Code in your actual projects); `$PWD` bakes
in the absolute path, and the quotes matter when the path has a space:

Windows (PowerShell):

```powershell
# Clone installs only. Run this IN your sextant clone -- $PWD bakes the path in. New terminal tab? cd back first.
claude mcp add -s user sextant -- "$PWD\.venv\Scripts\python.exe" -m atlas_plus.mcp.memory_server.server --stdio
claude mcp list   # expect a sextant row; "failed" means the baked path is wrong
```

Linux / macOS:

```bash
# Clone installs only. Run this IN your sextant clone -- $PWD bakes the path in. New terminal tab? cd back first.
claude mcp add -s user sextant -- "$PWD/.venv/bin/python" -m atlas_plus.mcp.memory_server.server --stdio
claude mcp list   # expect a sextant row; "failed" means the baked path is wrong
```

Verify without leaving the terminal: `sextant verify` (the last line of the install blocks above) starts the server the
way a client would, writes one fact and searches it back (`ROUND-TRIP: OK`).
After connecting, restart Claude Code and ask Claude to call `memory_health`. The
healthy reply is `{"status": "ok", "memory_root_exists": true, "memory_root": ...}`
(check the root is the corpus you chose). If it
answers `"status": "degraded"` instead, the reply's `hint` says why --
usually `sextant-init` was skipped, or an `ATLAS_MEMORY_ROOT` override
never reached the server (see the note below the quickstart). If the tool
is missing entirely: restart Claude Code first, then `claude mcp list`;
a failed row means registering again
(`claude mcp remove -s user sextant`, then the line `sextant setup` printed for your client).
(Undo later with `claude mcp remove -s user sextant` -- the full removal
walkthrough is in the Uninstalling section of
[docs/GETTING-STARTED.md](https://github.com/protechtus/sextant/blob/main/docs/GETTING-STARTED.md).)

Clone installs only: the clone path is load-bearing from here on: the MCP registration, the
session-hook commands and the editable install all hard-code it. If you
move or rename the clone later, re-run `python -m pip install -e .` with
the venv's own interpreter from the new location (the venv's `pip` and
`sextant` launchers die silently until then), then `claude mcp remove -s user sextant` and re-add, and fix any
hook paths. (Installing with pipx or `uv tool` instead of a venv? There is
no `.venv` and no `deploy/` folder then; `sextant setup` prints the
registration for that install, and `sextant verify` proves it. The short
form `claude mcp add -s user sextant -- sextant-mcp --stdio` also works when
`sextant-mcp` is on PATH.)

The full walkthrough -- config-file locations for Claude Desktop and
Cursor, the session hooks, troubleshooting -- is
[docs/GETTING-STARTED.md](https://github.com/protechtus/sextant/blob/main/docs/GETTING-STARTED.md). Prefer hand-merged
JSON? The snippets live in [`deploy/`](https://github.com/protechtus/sextant/blob/main/deploy) in the repository (a pip install does not have them; `sextant setup` prints the same entries) (`claude_code_config.snippet.json`
for the server; start-of-session priming and end-of-session summarization
each ship in two platform forms -- `session_start_hook.json` /
`stop_hook.json` for Windows, the same names with `.macos.json` for
macOS/Linux; each carries a `_note` saying where and how to merge it,
including what to do when your settings file already has a hooks key).

### Let Claude Code do the install

If terminals are not your thing, your assistant can run this quickstart
for you. Open Claude Code in any folder and paste:

> Install Sextant for me: clone https://github.com/protechtus/sextant.git
> into a folder of my choosing, then read docs/AGENT-INSTALL.md in the clone
> and follow it step by step, asking me at every point it marks ASK. Find a
> Python 3.11+ interpreter first and tell me if there is none; on macOS,
> pause and tell me if the Xcode Command Line Tools dialog needs my click.
> Register the MCP server with the command `sextant setup` prints, verify
> with `sextant verify` and `claude mcp list`, then stop and tell me to
> restart Claude Code. Do NOT set ATLAS_AUTONOMOUS, do NOT edit my hooks or
> settings.json unless I say yes, and do NOT `pip install sextant` (wrong
> package).

That runbook and this quickstart agree: the agent ends with the same
`memory_health` check, and the do-not list is the same one the runbook
carries. Hooks and background writes stay yours to opt into after reading
the security section below.

Running it on a server instead? [docs/HOWTO-self-hosting.md](https://github.com/protechtus/sextant/blob/main/docs/HOWTO-self-hosting.md)
walks through a VPS deployment (systemd + Caddy + HTTPS, or a private Tailscale mesh)
with every device syncing against it via [docs/HOWTO-sync.md](https://github.com/protechtus/sextant/blob/main/docs/HOWTO-sync.md).

## Architecture

```
+----------------------------------------------------------+
|                     Client layer                          |
|   Claude Code    any MCP client    Mobile (Telegram)      |
+--------+----------------+------------------+--------------+
         |  MCP :8765     |  HTTP :8767      |  Telegram API
         v                v                  v
+-----------------+ +----------------+ +------------------+
|  Memory server  | |  Brain         | |  Telegram bot    |
|  36 tools       | |  task queue +  | |  mobile control  |
|  FTS5 search    | |  local models  | |                  |
+--------+--------+ +-------+--------+ +--------+---------+
         |                  |                   |
         v                  v                   v
+----------------------------------------------------------+
|   ~/.memory  (curated markdown corpus, human-editable)    |
|   ~/.atlas   (derived state: indexes, temporal graph)     |
+----------------------------------------------------------+
```

Design principles:

- **Markdown is the source of truth.** The memory corpus is plain files you can read,
  edit, and version yourself. Everything else (FTS index, temporal graph) is derived
  and regenerable (the state dir also holds transcripts and the task
  queue, which are not).
- **Fail closed.** Every network surface requires a token, and services
  only listen on your own machine unless you deliberately expose them.
  Two separate write switches: asking your assistant to remember
  something works out of the box (your request is the consent), while
  BACKGROUND jobs that edit memory unattended stay off until you enable
  `ATLAS_AUTONOMOUS`. (`ATLAS_INTERACTIVE_WRITES=off` locks down the
  interactive path too.)
- **Version before edit.** Every memory write snapshots the previous state first.

For a fuller walkthrough of the control plane, memory model, and scheduler, see
[ARCHITECTURE-PUBLIC.md](https://github.com/protechtus/sextant/blob/main/docs/ARCHITECTURE-PUBLIC.md). The day-to-day
guide to actually using the memory tools is
[docs/USAGE.md](https://github.com/protechtus/sextant/blob/main/docs/USAGE.md), and every environment variable is
cataloged in [docs/CONFIGURATION.md](https://github.com/protechtus/sextant/blob/main/docs/CONFIGURATION.md). Deeper docs
live in the repository's [`docs/`](https://github.com/protechtus/sextant/blob/main/docs) ([`ARCHITECTURE.md`](https://github.com/protechtus/sextant/blob/main/docs/ARCHITECTURE.md), the ADRs under
[`docs/adr/`](https://github.com/protechtus/sextant/blob/main/docs/adr), and per-feature HOWTOs).

If a freshly released dependency ever breaks the install, fall back to
the known-good exact pins: in a clone, append `-c constraints.txt` to the pip
command above; a pip install passes the file's URL instead:
`pip install sextant-ai -c https://raw.githubusercontent.com/protechtus/sextant/main/constraints.txt`.

## Measured

Sextant was run on [LongMemEval](https://github.com/xiaowu0162/LongMemEval), a public benchmark of 500
questions over long chat histories, against the plainest alternative: paste the whole history into the model.
On 251 questions held out before tuning, an agent using Sextant's search answered 93.6% correctly on both
reader models (Claude Haiku 5.5 and Claude Sonnet 5.5); the whole history scored 93.2% and 95.6%, at 2.5 to 6
times the tokens. On the 476-session version of the test, which does not fit in a model's window, Sextant
scored 81 to 86%. The first run of the shipped build scored 16%: the two defects that caused it are fixed and
described in the write-up.

The judge was Claude Opus 5.5 with the benchmark's own grading prompts, not the model its authors used, so
these figures are not comparable with scores published elsewhere. Harness, cost ledger and every result file:
[benchmarks/longmemeval](https://github.com/protechtus/sextant/tree/main/benchmarks/longmemeval). The search
half reproduces on a laptop with no API key. Write-up: [usesextant.com/longmemeval](https://usesextant.com/longmemeval/).

## How it compares

**Claude Code built-in memory**: the honest first comparison, covered in "Who
this is for" above -- free, editable markdown, per-project and per-machine.
Sextant's case is everything cross-: client, machine, repo -- plus search,
confirmations, staleness re-checks, and importers.

Mem0, Zep, and Letta are excellent memory layers for agents you are building (each has an
open-source core and a hosted service). Sextant sits somewhere different: it is the memory and orchestration layer
for YOUR OWN daily LLM sessions -- transcript capture, a human-editable markdown
corpus you fully own, staleness detection with a scheduled re-verification pass
that flags what needs rechecking (facts that go confidently wrong over time are
a named open problem in this space), and a local
task queue -- with no cloud dependency and no per-seat pricing. If you want a
managed API for product agents, use one of the hosted platforms; if you want your
own second brain under your own roof, that is what this is.

## Status

Actively developed. The engine has run as its author's daily driver since early 2026;
this public repository is a curated cut of that system. CI runs the full test suite
on Linux, macOS, and Windows on every push. The maintainer's own service supervision
(a scheduled-task installer and PowerShell backup fleet) lives in the private deploy
tree and is NOT shipped here: on Windows you run the servers in a terminal or write
your own Task Scheduler entries for the commands in the alias table; on Linux,
[docs/HOWTO-self-hosting.md](https://github.com/protechtus/sextant/blob/main/docs/HOWTO-self-hosting.md) has systemd units.
Everything else is env-configurable and portable.

**A note on names:** Keel is the engine's internal codename; Sextant is its public
name. The PyPI distribution is `sextant-ai` -- note that `pip install sextant`
installs an unrelated third-party package (a helm-charts CLI), not this project.
The import package stays `atlas_plus`,
and you may still meet the internal project label "atlas-memory+" in docstrings and
defaults. Same engine throughout. The practical rule: anything that says
atlas-SOMETHING is this same program wearing its engine name -- never a second
thing to install or debug.

Every command has a `sextant-*` name (on `main`; the 0.1.1 release has 18 of them, see the note under
Quick facts). The `atlas-*` names are the older names of the
same commands and keep working, so nothing you typed, scheduled or pasted into a
client's settings with an earlier version changes:

| `sextant-*` command | alias of | what it does |
|---|---|---|
| `sextant` | `atlas-plus` | primary CLI (`sextant commands` lists everything) |
| `sextant-init` | `atlas-init` | scaffold a fresh memory corpus |
| `sextant-doctor` | `atlas-doctor` | self-health checks |
| `sextant-mcp` | `atlas-memory-mcp` | the MCP memory server |
| `sextant-web` | `atlas-web-ui` | web dashboard (`sextant web` starts it too; it needs a key first and prints how to make one and where to open the page) |
| `sextant-brain` | `atlas-brain` | local Brain task-queue server |
| `sextant-backup` | `atlas-backup` | see what to back up and how (`sextant backup where`, `where --for <service>`); mirror with rclone |
| `sextant-transcripts` | `atlas-transcripts` | transcript capture/search |
| `sextant-dream` | `atlas-dream` | nightly synthesis ("dream") job |
| `sextant-sync` | `atlas-sync` | multi-device corpus sync (one hub, your other devices check in) |
| `sextant-import` | `atlas-import` | import existing notes (Obsidian vaults, ChatGPT/Claude exports; report-first) |
| `sextant-embed-index` | `atlas-embed-index` | (re)build the local semantic-search embedding index |
| `sextant-uninstall` | `atlas-uninstall` | report or cleanly remove Sextant's data (safety-gated) |
| `sextant-reset` | `atlas-reset` | wipe an area and re-scaffold it fresh (same safety gates) |
| `sextant-intake` | `atlas-intake` | import files dropped into a watched folder (frontmatter routing) |
| `sextant-review-memory` | `atlas-review-memory` | the curation commands (the same program as `sextant review`) |
| `sextant-rederive` | `atlas-rederive` | the curation program under its second name |
| `sextant-prime` | `atlas-prime` | task context for a prompt (the same program as `sextant context`) |
| `sextant-pre-compact` | `atlas-pre-compact` | the PreCompact hook's entry point |
| `sextant-temporal` | `atlas-temporal` | the temporal knowledge graph (build, query) |
| `sextant-db-backup` | `atlas-db-backup` | snapshots of the state databases |
| `sextant-tickets` | `atlas-tickets` | the file-based ticket commands |
| `sextant-claims` | `atlas-claims` | the claims board: who holds which files, between sessions working side by side |
| `sextant-suggest-facts` | `atlas-suggest-facts` | propose facts from session logs for your review |
| `sextant-contradiction-check` | `atlas-contradiction-check` | the nightly contradiction check |
| `sextant-reflexion-loop` | `atlas-reflexion-loop` | the reflexion job (review proposals from past sessions) |
| `sextant-weekly-synthesis` | `atlas-weekly-synthesis` | the weekly synthesis job |
| `sextant-narrative` | `atlas-narrative` | the session narrative report |
| `sextant-sprint-summary` | `atlas-sprint-summary` | the sprint summary report |
| `sextant-brain-chat` | `atlas-brain-chat` | chat with the local Brain from a terminal |
| `sextant-brain-worker` | `atlas-brain-worker` | the Brain's task worker |
| `sextant-telegram-bot` | `atlas-telegram-bot` | the optional Telegram bot |
| `sextant-job-poller` | `atlas-job-poller` | the Telegram job-result poller |
| `sextant-ntfy-listener` | `atlas-ntfy-listener` | the optional ntfy listener |
| `sextant-summarize-session` | `atlas-summarize-session` | summarize session transcripts into the session log |

One more `sextant-*` script has no `atlas-*` twin: `sextant-versions` (report or prune the whole-file
history copies every write makes). `sextant-session-start` (alias `atlas-session-start`) is the SessionStart hook's
entry point, and `sextant-fts-rebuild` (alias `atlas-fts-rebuild`) rebuilds the keyword index.

(`sextant commands` lists every `sextant-*` command installed; `sextant commands --all` adds the
older `atlas-*` names and the module each one runs.)

## Security model, honestly

What Sextant does:

- **Loopback by default.** Every service (MCP :8765, web :8766, Brain :8767,
  sync hub :8768) binds 127.0.0.1. Nothing listens on your network unless
  you deliberately expose it (see the self-hosting guide for doing that
  behind a reverse proxy or a Tailscale mesh).
- **Bearer tokens on every network surface**, rate-limited against remote
  brute force. No token, no access -- endpoints fail closed. (Each server has a
  `--no-auth` flag for local development; it only ever binds loopback, pins the
  Host header, and is never needed for the documented setup.)
- **Two write switches, deliberately separate.** Asking your assistant to
  remember something is an interactive write: your request is the consent,
  on by default (`ATLAS_INTERACTIVE_WRITES=off` makes the memory tools
  effectively read-only). Background writes -- nightly jobs editing memory
  unattended -- are gated by `ATLAS_AUTONOMOUS`, off by default and
  fail-closed on any value except an explicit on/1/true.
- **Crash-safe corpus writes**: cross-process locking plus atomic
  write-and-replace, so a crash mid-write never leaves a half-written
  memory file.
- **The dashboard's Services panel can start/stop a fixed allowlist of
  Windows Scheduled Tasks** (the maintainer's reference-deployment names,
  behind the same bearer auth). On an install without those tasks the
  panel shows `?` and the buttons are no-ops -- but know that the web
  process shells out to `Start-/Stop-ScheduledTask` for that allowlist.

Every claim above is held by automated tests -- the mapping is in
[docs/SECURITY-TEST-MATRIX.md](https://github.com/protechtus/sextant/blob/main/docs/SECURITY-TEST-MATRIX.md), so you can
check our homework.

What it does not do (know these before you rely on it):

- **Local by default, and local by force unless you say otherwise.** The
  session-summarizer's `auto` mode is local-only: an `ANTHROPIC_API_KEY` in
  your environment never sends transcript text anywhere by itself. Only
  `ATLAS_LOCAL_ONLY=off` enables the cloud fallback (Anthropic for the
  summarizer, OpenAI for other roles routed through the provider layer;
  see CONFIGURATION.md). `ATLAS_LOCAL_ONLY=on`
  refuses every cloud provider, everywhere -- including the summarizer's
  own fallback path, enforced in code on both. Separately, the web
  dashboard loads one UI library (htmx) from a public CDN (Tailwind ships inside the package):
  your browser contacts them, the data path stays local; offline, the page
  says so and its panels stay at "loading..." while the JSON endpoints keep working.
- **Two opt-in features make their own outbound calls.** The Brain's
  research executor queries a web search API (DuckDuckGo by default, or
  your own SearXNG instance) with the research topic, only when
  `ATLAS_RESEARCH_WEB_SEARCH=on`. The curation link checker sends HEAD
  requests to URLs found in your own reports when you run it. What goes
  out is the topic string and the URLs themselves, nothing more.
- **Autonomous mode snapshots your working trees.** With `ATLAS_AUTONOMOUS`
  on (off by default), the session-end hook records `git status`, the
  branch and commit, the subjects of up to five commits from the last 24 hours, and
  the first 4,000 characters of `git diff HEAD` per repo under your projects directory into
  the state dir -- that is uncommitted work, which can include not-yet-removed
  secrets. Know that before you enable it. The same hook also launches
  the suggest-facts pass and a temporal index build in the background --
  all local work, listed so nothing surprises you in a process list.
  (`ATLAS_SESSION_AUTONOMOUS=on` enables the same hook for a single
  supervised session -- the same disclosures apply.)
- **No encryption at rest.** The corpus is plain markdown on your disk by
  design -- your data, greppable. Full-disk encryption and encrypted
  backups (e.g. an rclone crypt remote) are your job.
- **No multi-user auth.** One operator, one token per surface. It is not a
  team product; do not point five people at one instance and expect
  isolation: everyone with the token is the same operator, the `source` and
  `session_id` a client writes are claims, not identities, and nothing records
  who acted. Two or three people can share a corpus through git with hand merges.
- **Prompt-level risks stay yours.** Anything an LLM reads from memory can
  influence it; Sextant stores and serves your notes, it does not referee
  what your model does with them.
- **The first page load may carry the key in the URL.** Opening
  `http://127.0.0.1:8766/?key=...` once exchanges the key for a random,
  HttpOnly, SameSite=Strict session cookie; from then on every link,
  download, live-update stream and the chat WebSocket authenticates with
  that cookie, the page itself never contains the key, and `?key=` is
  refused on every other route. That one bootstrap URL still lands in
  browser history, so prefer a bookmark without the key afterwards.
  Scripted clients (curl and friends) use the `Authorization: Bearer`
  header. The web UI does not log request URLs. Restarting the web UI
  logs every browser out; open the bootstrap URL again.
- **Push notifications transit a third party unless you self-host.** The
  optional ntfy layer defaults to the public ntfy.sh service; task text
  you push goes through their servers. Point `ATLAS_NTFY_BASE` at your
  own ntfy instance if that matters to you.

## Contributing and security reports

See [CONTRIBUTING.md](https://github.com/protechtus/sextant/blob/main/CONTRIBUTING.md) and the honest [ROADMAP.md](https://github.com/protechtus/sextant/blob/main/ROADMAP.md).
Security reports: [SECURITY.md](https://github.com/protechtus/sextant/blob/main/SECURITY.md)
-- please do not open public issues for vulnerabilities.

## License

Apache-2.0. See `LICENSE` and `NOTICE` (Copyright 2026 Protechtus LLC).
