# Configuration reference

Every knob in Sextant is an environment variable. There is no config file
to hunt for: set variables in your shell profile, your service manager,
or the `env` block of your MCP client snippet. Everything has a working
default -- a fresh install needs NOTHING here except tokens for the
optional layers you turn on.

Conventions: opt-in switches (default off) are fail-closed allowlists -- only
`on`, `1`, or `true` enables; any other value (including typos) is off. Default-on switches
(`ATLAS_INTERACTIVE_WRITES`, `ATLAS_SEMANTIC_SEARCH`, `ATLAS_WEB_REPORT_SUBPROCESS`) turn off for `off`, `0`, `false` or `no`;
the `ATLAS_DISABLE_*` stop-hook opt-outs take effect for `on`, `1`, `true` or `yes`. A port, lockout or rate-limit number
(`ATLAS_*_PORT`, `ATLAS_MCP_LOCKOUT_*`, `ATLAS_BRAIN_RATE_LIMIT_RPM`, the job-poller numbers) that is not a whole number is
refused with a sentence naming it; the tuning numbers (timeouts, budgets, thresholds such as `ATLAS_EMBED_TIMEOUT`,
`ATLAS_FTS_FRESHNESS_WINDOW`, `ATLAS_DUPLICATES_BUDGET_SECONDS`) fall back to their default instead.
Paths accept absolute paths on any OS.

**Two spellings, one setting.** Every variable on this page can be set as
`SEXTANT_<NAME>`, the spelling to use from now on, or as the older
`ATLAS_<NAME>` listed below, which is still read and always will be: for
example `SEXTANT_MEMORY_ROOT` or `ATLAS_MEMORY_ROOT`. The rule:

- only one spelling set: that value is used;
- both set to different values: the `ATLAS_` value is used (it is the
  spelling every registration made so far carries, so an upgrade never
  re-points an existing registration) and every command prints one warning
  line on stderr naming both variables;
- `sextant setup` writes the spelling your environment uses: with no
  `SEXTANT_` setting it writes the `ATLAS_` spelling into client settings
  and hook lines, exactly as before, and a client configuration made that
  way keeps working with every version. When you set a `SEXTANT_` name,
  setup writes that name, and its hints, `sextant doctor` and
  `sextant components` name settings the same way. A registration written
  with `SEXTANT_` names needs a version that reads them: 0.1.1 and older
  read only `ATLAS_` names;
- `SEXTANT_PROOF_*` belongs to the benchmark harness and is not a twin.

The state folder keeps its name (`~/.atlas`), and so does the corpus folder
`_atlas`: a new default would hide the state from an older version that shares
the same home. `SEXTANT_STATE_DIR` puts it wherever you like.

**Setting a variable so it sticks** (a `$env:X=...` line dies with the
terminal window):

```powershell
# Windows -- takes effect in NEW terminals from then on:
setx ATLAS_WEB_PORT 8899
```

```bash
# Linux / macOS (and Git Bash on Windows) -- append to your shell profile, then reopen the shell:
echo 'export ATLAS_WEB_PORT=8899' >> ~/.bashrc   # or ~/.zshrc
```

Git Bash also sees variables set with `setx`, so one `setx` covers PowerShell, Git Bash and
GUI-launched clients alike; venv tools are `.venv/Scripts/<tool>.exe` there.

Services started by a service manager (systemd, Task Scheduler) read
their environment from the service definition instead -- set it there.

On Windows, put the path overrides (`ATLAS_WORKSPACE_ROOT` or the three
`ATLAS_*_ROOT`/`_DIR` variables) and `ATLAS_WEB_API_KEY` in the USER
environment with `setx`: a GUI-launched Claude Code, the hooks it runs and
your terminals then all see the same values. The `env` block of the MCP
registration reaches only the MCP server process, not the hooks.

## Core paths and identity

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_MEMORY_ROOT` | `~/.memory` | The corpus: your markdown memory. Back this up; everything else is rebuildable. |
| `ATLAS_STATE_DIR` | `~/.atlas` | Per-machine state: indexes and logs (rebuilt from the corpus), but also a hub's device pairings and sync generation, the task DB and the review queue, which are NOT rebuilt. Back it up with the corpus; restore both together. |
| `ATLAS_WORKSPACE_ROOT` | home dir | Base directory the two paths above (and `ATLAS_PROJECTS_ROOT`) default under; a specific variable set alongside it wins. |
| `ATLAS_HOME_TZ` | machine local zone | IANA zone (`Europe/Berlin`) that leads the session-start clock line. |
| `ATLAS_VERIFY_TIMEOUT` | `240` | Seconds `sextant verify` waits for each reply from the stdio server it starts (a non-number falls back to the default). |
| `ATLAS_IDENTITY_PATH` | `<corpus>/identity/user.md` | Who you are, loaded at session priming. |
| `ATLAS_USER_NAME` | -- | Display name used in identity and tagging. |
| `ATLAS_PROJECTS_ROOT` | `<workspace>/projects` | Optional root of your code projects (ticket/project tooling). |
| `ATLAS_PROJECT_REGISTRY` | `<state dir>/keeper/projects.json` | Optional JSON list of your projects (`{"projects": [{"slug", "path", ...}]}`), for projects that live outside the projects root. When the file exists, the daily digest lists its repositories and a dispatched ticket starts with its project's `constraints`. No file: the projects root is used, as before. |
| `ATLAS_UPDATES_FILE` | `<state>/updates.txt` | Legacy session-log file the Stop hook and nightly job prepend to. Defaults inside the state dir so a file you made yourself (such as `~/updates.txt`) is never touched; point this at your own file to opt in. Version copies land in a `versions/` folder beside it. |

## Ports, hosts, and service URLs

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_MCP_HOST` / `ATLAS_MCP_PORT` | `127.0.0.1` / `8765` | MCP memory server (HTTP mode). In a container set `ATLAS_MCP_HOST=0.0.0.0` and publish the port on the host's loopback only (`-p 127.0.0.1:8765:8765`); the default bind is unreachable through a port publish. |
| `ATLAS_MCP_ALLOWED_HOSTS` | unset | Comma-separated Host names the HTTP MCP server accepts besides loopback (`sextant.example.com`, `192.168.1.5`, `[2001:db8::5]`). Each entry matches the bare name (what a client on 80/443 sends) and `name:<any port>`; an entry with its own port (`host:8765`) matches that port only; names are case-insensitive. Needed behind a reverse proxy, a tunnel or on a LAN: the server otherwise answers 421 Invalid Host header (DNS-rebinding guard; the body and the log name this setting). With `ATLAS_MCP_HOST` set beyond loopback and no list, the Host check is off and the bearer token is the guard. Cannot be combined with `--no-auth`. |
| `ATLAS_VERSION_MIN_INTERVAL_SECONDS` | `0` | Coalescing window for history copies: when set, a write within this many seconds of the note's newest copy makes no new copy (the previous one already holds the pre-burst state). `0` keeps a copy on every write. 1,000 appends to one 1.2 MB note made 1.1 GB of copies; `sextant versions --prune` reclaims them. |
| `ATLAS_SUMMARIZER_MIN_NEW_TURNS` | `6` | A Stop that finds fewer new turns than this since the session's last summary writes nothing and calls no model; with more, the summary and the facts stage run again and the session's entry is replaced in `sessions/<date>.md` AND in `updates.txt` (a session that crosses local midnight moves to the new day's log, one entry). A "turn" is one user or assistant record in the transcript, tool calls and results included, so six turns is about three plain exchanges. A refresh re-summarises only the chunks whose text changed (the summaries of the others are cached per session under `<state>/summarizer/`), so a long session costs one to three summarizer calls per refresh (the changed chunk or two, plus the reduce) and one facts call, not one per chunk; only a reply shaped like a chunk summary (and not an echo of the prompt) is cached. A partial entry (one part of the session came back unusable) is retried at the next two Stops even without new turns, then waits for new turns like any other entry. |
| `ATLAS_WEB_REPORT_SUBPROCESS` | `on` | The dashboard's curation panel computes its report in a spawned worker process, so a long report never stalls the other panels; `off` runs it in the serving process. |
| `SSL_CERT_FILE` | (Python's) | Read only, by the HTTP client while a sync client is built (`REQUESTS_CA_BUNDLE` is not read): the CA bundle that signs the hub's certificate (`tls internal` or a private CA). A missing or unreadable file is named in one sentence by `sextant-sync` (it was a traceback). |
| `ATLAS_SUMMARIZER_DRY_RUN` | (unset) | `on` makes the Stop hook call the model and write nothing: the summarizer child runs with `--dry-run` and prints the entry it would have written, stamped with the time and session, into `<state>/logs/summarizer-dry-run.log` (started over past 1 MB); the facts stage is skipped; the activity log records `summarizer_dry_run` with the log path. For a hand test of the hook without touching the corpus. |
| `ATLAS_TRANSCRIPT_FILE` | (set by the hook) | The Stop hook passes the payload's `transcript_path` to the summarizer and facts children so they read that one transcript instead of every transcript under the root (a 200 MB sibling file had cost 70 s per Stop). Honoured only when the file lies under `ATLAS_CLAUDE_CODE_ROOT`; when the payload's transcript sits under another `.../projects` folder, the hook points the children at that folder instead and says so on stderr. Not meant to be set by hand. |
| `ATLAS_FACT_NEAR_DUP` | `0.8` | The facts stage skips a proposed fact when an existing line of the same note shares at least this fraction of its tokens (Jaccard) AND the tokens that differ are all articles, pronouns or connectives (the, a, of, to, it, that ...) AND the content words keep their order: a rewording. Tense, modality, quantity and direction words (is/was, must/may, all, over/under) count as content. A fact that changes any content word (`room B` to `room C`, `Alice` to `Bob`, a number, a negation) is written. `0` turns the near-duplicate check off; the exact check always runs. |
| `PYTHONUTF8` / `LC_ALL` | (Python's) | Read only. On a POSIX system whose locale is not UTF-8 (`LC_ALL=C` with `PYTHONUTF8=0`), notes with non-ASCII names cannot be written or read; every command prints the locale note and says to set `PYTHONUTF8=1` or `LANG=C.UTF-8`. Python 3.7 and later (PEP 540) already run in UTF-8 mode under the C locale, so this bites only with `PYTHONUTF8=0`. On Windows a PIPED or redirected output (`sextant search ... > out.txt`) is written in the console's code page, so on a cp437 or cp1252 console a Japanese or Chinese name arrives as `?`; set `PYTHONIOENCODING=utf-8` for that command to get UTF-8 (output to the console window itself is not affected). |
| `MSYSTEM` | (set by Git Bash) | Read only: when Git Bash or MSYS2 sets it, PIPED output is UTF-8 whatever the console code page says (a Git Bash terminal decodes UTF-8; every Japanese character was `?` before). On a console, text goes through Python's console stream, which handles the code page itself. |
| `ATLAS_WEB_TRUSTED_PEERS` | (`ATLAS_MCP_TRUSTED_PEERS`) | Reverse proxies the dashboard trusts to name the real client in `Cf-Connecting-Ip`/`X-Forwarded-For` when they are not on loopback. Falls back to the MCP list. A forwarded value that is not an IP address counts as its own bounded source; a flood through one listed proxy locks the proxy after ten times the per-client limit. Docker's published port adds no header, so the compose gateway is not a proxy in this sense. |
| `ATLAS_SYNC_TRUSTED_PEERS` | (`ATLAS_MCP_TRUSTED_PEERS`) | The same for the sync hub (one bad device behind a shared proxy otherwise locked every device). |
| `ATLAS_SYNC_LOG_LEVEL` | `warning` | The sync hub's log level; its per-request access log is off. |
| `ATLAS_WEB_PANEL_CACHE` | `on` | The dashboard caches its slow panels (topics, next actions, the curation report, convergence, the services list) per corpus signature (note count, newest mtime, file names) for up to five minutes. `on`, `1` and `true` keep the cache; any other value (`off`, `0`, empty, a typo) recomputes on every load, like every other switch. |
| `ATLAS_MCP_LOG_LEVEL` | `WARNING` | Log level of the MCP server (`DEBUG`, `INFO`, ...). `INFO` shows one line per request on stderr, which some clients display as noise. |
| `ATLAS_CLAUDE_PROJECT_DIR` | the slug of the workspace root (`D:\Work\notes` -> `D--Work-notes`), matched case-insensitively under the Claude Code projects root | The Claude Code project folder whose transcripts the Stop hook's mining stage indexes. Set it when your corpus lives elsewhere than the project you run Claude Code in. |
| `ATLAS_WEB_HOST` / `ATLAS_WEB_PORT` | `127.0.0.1` / `8766` | Web dashboard. The optional Tools tab shows your own local tool UIs as panes: put a JSON list of `{"key": "notes", "label": "Notes", "url": "http://127.0.0.1:9000/"}` rows (at most 12, `http://127.0.0.1:<port>/...` only) in `<state dir>/web/tool-panes.json` and restart the dashboard. No file means no tab; a file with any bad row is refused whole. |
| `ATLAS_BRAIN_HOST` / `ATLAS_BRAIN_PORT` | `127.0.0.1` / `8767` | Brain task-queue API. |
| `ATLAS_SYNC_HOST` / `ATLAS_SYNC_PORT` | `127.0.0.1` / `8768` | Device-sync hub. |
| `ATLAS_SYNC_ALLOWED_HOSTS` | unset | Comma-separated Host names the sync hub's unauthenticated `/health` and `/sync/v1/health` answer besides loopback (same form as `ATLAS_MCP_ALLOWED_HOSTS`). Set it to the public name when a proxy or tunnel forwards that name and you probe liveness through it; otherwise those two routes answer 421 Invalid Host header (DNS-rebinding guard). The device routes are guarded by the device token and do not check the Host. With `ATLAS_SYNC_HOST` beyond loopback and no list, the check is off. |
| `ATLAS_BRAIN_URL` | `http://127.0.0.1:8767` | Where clients (web UI, Telegram, doctor) find the Brain. Change together with `ATLAS_BRAIN_PORT`. |
| `ATLAS_MCP_URL` | derived | Where doctor and the web UI's Map tab probe the MCP server. |
| `ATLAS_WEB_URL` | `http://127.0.0.1:8766` | Where doctor probes the dashboard's health. Change together with `ATLAS_WEB_PORT`. |
| `ATLAS_SYNC_URL` | `http://127.0.0.1:8768` | Where the Map tab probes the sync hub's health. Change together with `ATLAS_SYNC_PORT`. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Where the Map tab finds the local model backend; the Brain reads it only when `ATLAS_BRAIN_OLLAMA_URL` is unset (prefer that one for the Brain). |

Everything binds loopback by default; see "Security model, honestly" in
the README before exposing anything.

## Auth and abuse protection

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_HTTP_HEADER_TIMEOUT` | `30` | Seconds a connection has to finish its request head (the request line and the headers) on the MCP server in HTTP mode, the Brain, the dashboard and the two capture proxies. The clock starts when the connection opens, or at the first byte of a later request on a kept-alive connection. When the time runs out the server closes the connection and logs one warning line. Nothing is read before the head is complete, not even the token. This is a total limit, not an idle one. The sync hub has its own setting, `ATLAS_SYNC_HEADER_TIMEOUT`. |
| `ATLAS_HTTP_BODY_TIMEOUT` | `60` | Seconds those servers wait for the next piece of a request body before they answer `408` and log one warning line. Progress resets the clock, so a slow link that keeps sending is not cut off. The sync hub has its own setting, `ATLAS_SYNC_BODY_TIMEOUT`. |
| `ATLAS_HTTP_MAX_CONNECTIONS` | `64` | How many connections each of those servers holds open at once. A connection past the cap gets `503 Service Unavailable` once it has sent its request head, and the server closes it. A browser holds about six per dashboard, so the default is far above what one person needs. The sync hub has its own setting, `ATLAS_SYNC_MAX_CONNECTIONS`. |
| `ATLAS_MCP_TOKEN` | -- | Bearer token for the MCP HTTP surface. To rotate it: restart the server with the new value; a client that still holds a session gets 401 with the old token and `Session not found` with the new one until it initializes again (every HTTP client re-initializes after a rotation). |
| `ATLAS_WEB_API_KEY` | -- | Bearer token for the dashboard. `sextant-web` refuses to start without it (generate: `python -c "import secrets; print(secrets.token_urlsafe(32))"`, `python3` on Linux and macOS outside a venv: an empty result leaves the variable set but empty, and the refusal says so; `--no-auth` allows loopback-only dev). Scripts send it as `Authorization: Bearer <key>` (an `X-Atlas-Key: <key>` header is also accepted). |
| `ATLAS_BRAIN_API_KEY` | -- | Bearer token for the Brain API. |
| `ATLAS_SYNC_DEVICE_TOKEN` | -- | This device's token when talking to a sync hub. |
| `ATLAS_BRAIN_RATE_LIMIT_RPM` | code default | Brain request rate limit. |
| `ATLAS_FORWARDED_IP_HEADER` | `Cf-Connecting-Ip` | Header a loopback proxy uses to report the real client address for failed-auth throttling (then the last non-loopback hop of `X-Forwarded-For`); `none` ignores every forwarded header. See SECURITY.md, "Behind a reverse proxy". |
| `ATLAS_MCP_LOCKOUT_THRESHOLD` / `ATLAS_MCP_LOCKOUT_SECONDS` / `ATLAS_MCP_ALERT_THRESHOLD` | `10` / `300` / code default | Failed-auth lockout and alerting on the MCP surface: after the threshold of failures in the window a source gets 429 for the lockout period, correct token included. A correct token clears the source's failure count. |
| `ATLAS_INBOX_FETCH_PRIVATE` | unset | `on` lets the inbox summarizer fetch captured links that resolve (or redirect) to private, loopback or link-local addresses, for an intranet wiki. Unset, every hop must be http(s) to a public address (sweep 25: a captured link could redirect the fetch to `127.0.0.1` and send that page to the model). |
| `ATLAS_MCP_TRUSTED_PEERS` | unset | Comma-separated IPs or CIDRs treated like loopback by the lockout (never locked out, failures not counted; a listed source is exempt whether it connects directly or through a proxy). A reverse proxy listed here is also trusted to name the real client in `Cf-Connecting-Ip` (or `X-Forwarded-For`), so the lockout then counts that client instead of the proxy. Every client behind one NAT shares one counter, and a container published on the host's loopback sees all host clients as the Docker bridge gateway (`172.17.0.1`): list that gateway when the port is published on `127.0.0.1` only. Never list a public range. |
| `CODEX_HOME`, `XDG_CONFIG_HOME` | unset | Not Sextant's own: `sextant uninstall` reads them to find a Codex CLI (`config.toml`) or opencode (`opencode.json`) registration that still names this install, beside `~/.codex`, `~/.config/opencode` and the current directory. |
| `CLAUDE_CONFIG_DIR` | unset | Read only by the uninstall report, which lists the Claude Code config files that still reference the install; Claude Code itself honours it. |
| `NO_COLOR` | unset | Any value makes `sextant doctor` print plain text; piped output is plain regardless. |
| `APPDATA` | Windows default | Read only by the uninstall report to find Claude Desktop's `claude_desktop_config.json`. |
| `LOCALAPPDATA` | Windows default | Read only by the uninstall report to find the Microsoft Store build of Claude Desktop (`Packages\Claude_*\LocalCache\Roaming\Claude\claude_desktop_config.json`). |

### What a program Sextant starts can see

A program Sextant starts that it does not ship (git, rclone, docker, PowerShell, your editor, the `claude`,
`codex` and `opencode` CLIs, the workspace's own scripts) gets an allowlisted environment: the path and system
names, home, temp, locale, proxy and certificate settings, cache locations, and the program's own variables
(`GIT_*`, `RCLONE_*`, `DOCKER_*`, `ANTHROPIC_*`, `CLAUDE_*`, `OPENAI_*` and so on). The tokens, keys and
passwords in the table above never reach it, under either spelling. A model CLI also gets the other settings
on this page, because it starts Sextant's MCP server and hooks again; a cloud's sign-in names (`AWS_*`,
`GOOGLE_*`) reach it only when `CLAUDE_CODE_USE_BEDROCK` or `CLAUDE_CODE_USE_VERTEX` is set to something other
than `0`, `false`, `no` or `off`.

If a task you hand to a model CLI needs another variable (a `GH_TOKEN` for `gh`, a cloud key), give it to the
CLI itself, not to Sextant: for Claude Code that is the `env` block of its settings file
(`~/.claude/settings.json`, or the folder `CLAUDE_CONFIG_DIR` names), which the CLI applies to every session
it runs; other CLIs have their own. A workspace script the Brain starts (the research runners) gets the same
list plus `ANTHROPIC_*`, `OLLAMA_*` and `HF_*`; have such a script read anything else from a file of its own.
There is no Sextant setting that widens the list, on purpose.

## Write consent (the two switches)

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_INTERACTIVE_WRITES` | `on` | Interactive writes: you asking your assistant to remember something. `off` makes memory tools effectively read-only. |
| `ATLAS_AUTONOMOUS` | `off` | Background writes: nightly jobs editing memory unattended. Fail-closed allowlist; leave off until you trust the loop. |
| `ATLAS_SESSION_AUTONOMOUS` | `off` | Session-scoped autonomous override: `on` lets the Stop hook's summarizer AND its suggest-facts stage write, without `ATLAS_AUTONOMOUS`. Put it on the hook command as `--env ATLAS_SESSION_AUTONOMOUS=on` (hooks run outside your shell). |
| `ATLAS_HOOK_SCOPE` | -- | Directories this install's hooks serve, separated by `;` on Windows and `:` elsewhere. When two installs share one Claude Code settings file, each hook primes and summarises only sessions whose working directory is inside its scope (without it every install's hooks run for every session). Both hooks take the working directory from the `cwd` Claude Code sends in the hook payload, and fall back to the hook process's own directory only when there is none. Write the value without quotes: `--env ATLAS_HOOK_SCOPE=C:\work` (quotes kept inside the value match nothing, and the hook says so on stderr). `sextant setup` bakes it in. |
| `ATLAS_MEMORY_AUTOCOMMIT` | `off` | Git-commit the corpus after each interactive write (corpus must be a git repo). |

## Search and embeddings

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_SEMANTIC_SEARCH` | `on` | Hybrid semantic search kill switch; `off` = keyword FTS only. |
| `ATLAS_FTS_FRESHNESS_WINDOW` | `10` | Seconds between index-freshness sweeps on search. Within the window, searches reuse the index (a burst pays the sweep once); this process's own memory writes always void the window, so remember-then-search stays exact. `0` = sweep on every search. |
| `ATLAS_EMBED_MODEL` | `nomic-embed-text` | Embedding model (Ollama). |
| `ATLAS_EMBED_URL` | Ollama default | Embedding endpoint override. Proxy variables apply to a remote host only; loopback goes direct. |
| `ATLAS_EMBED_TIMEOUT` | `15` | Seconds to wait for one embedding call (a hung endpoint costs this per search). |
| `OPENBLAS_NUM_THREADS` | `1` while numpy loads | Not a setting of this product: the thread count of the OpenBLAS inside numpy, which semantic search uses when numpy is installed. OpenBLAS reserves a 32 MB buffer per thread when it loads (one per processor core by default: 768 MB in every server process on 24 cores), so numpy is loaded with one thread, which is also the fastest for a search. Set this (or `OMP_NUM_THREADS`) yourself and your number is used; nothing is passed on to child processes. |

## Models and providers

Model roles resolve independently, so the Brain can run a local model
while the summarizer uses a cloud one:

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_MODEL_<ROLE>_PROVIDER` | role default | Provider per role -- roles are `BRAIN`, `INSPIRE`, `FAST`, `SUMMARIZER`, `EMBED`; providers are `ollama`, `anthropic`, `openai`, or `auto` (local first, cloud fallback). |
| `ATLAS_BRAIN_MODEL` | `qwen3:8b` | Brain + inspiration model. |
| `ATLAS_FAST_MODEL` | `qwen3:1.7b` | Small fast-path model. |
| `ATLAS_BRAIN_OLLAMA_URL` | `http://localhost:11434` | Ollama endpoint for the Brain. |
| `OLLAMA_HOST` | -- | Read only when `ATLAS_BRAIN_OLLAMA_URL` and `OLLAMA_BASE_URL` are both unset: the standard Ollama variable (`host:port` or a URL), as the Ollama CLI reads it. |
| `ATLAS_SUMMARIZER_PROVIDER` | `auto` | Alias of `ATLAS_MODEL_SUMMARIZER_PROVIDER` (that name wins). The session summarizer and the facts stage take `ollama`, `claude` (or `anthropic`) or `auto` (Ollama, plus Claude only when `ATLAS_LOCAL_ONLY=off`); any other value is refused with a sentence and runs Ollama only. |
| `ATLAS_SUMMARIZER_MODEL` | `ATLAS_BRAIN_MODEL`, else `qwen3:8b` | Session-summarizer and suggest-facts model; the Stop hook's probe says so when it is not pulled. |
| `ATLAS_SUMMARIZER_CLAUDE_MODEL` | code default | Model used when the summarizer runs on Anthropic. |
| `ATLAS_SUMMARIZER_TIMEOUT` | code default | Summarizer call timeout (seconds). |
| `ATLAS_OLLAMA_URL` | Ollama default | Summarizer-side Ollama endpoint. |
| `ANTHROPIC_API_KEY` | -- | Enables the Anthropic provider. |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | -- | OpenAI-compatible provider; point `OPENAI_BASE_URL` at LM Studio, vLLM, llama.cpp, or LiteLLM. |
| `ATLAS_OPENAI_MODEL` / `ATLAS_OPENAI_EMBED_MODEL` | code defaults | Model names for the OpenAI-compatible provider. |

## Sessions working side by side (the claims board)

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_CLAIMS_DB` | `<state dir>/coord/claims.sqlite` | The claims board's file (an absolute path). One board per machine; every session and command that should see the same claims must resolve the same file. |
| `ATLAS_CLAIMS_LEASE_S` | `3600` | Seconds a claim lives without a heartbeat (`claims renew`). Clamped to between 1 second and 24 hours; a claim past its lease is dropped on the next read. |
| `ATLAS_SESSION_NAME` | -- | The name this terminal's claims are made under when `--session` is not given. Unset, the command line uses the id Claude Code gives the shells it starts (`CLAUDE_CODE_SESSION_ID`); with neither, `--session` is required. |

## Device sync

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_SYNC_HUB` | -- | Hub URL this device syncs against. |
| `ATLAS_DUPLICATES_BUDGET_SECONDS` | `60` | Seconds the duplicate scan (`review duplicates`, the weekly report, the dashboard's curation panel) may run before it stops with the strongest pairs found so far and says so; `0` = no limit. The clock starts once the notes are read: reading them (and the snippets of the pairs shown) is not counted, so on a slow or cold disk the whole scan can take longer than this. |
| `ATLAS_DUPLICATES_EXACT` | off | `on` makes the file-level duplicate scan exact on every corpus. By default a corpus whose notes share one vocabulary (the exact walk would touch more than `ATLAS_DUPLICATES_EXACT_WORK` posting entries, default 8,000,000; `0` = always) takes its candidate pairs from MinHash bands: similarities are exact, a pair at the threshold is found with probability 99% or more. |
| `ATLAS_SYNC_TIMEOUT` | `120` | Seconds the sync client waits for the hub on one read or write (not for the whole run: a slow link that keeps moving is not cut off). A hub hashing a large corpus for the first time can take more than 30 s to answer its manifest. |
| `ATLAS_SYNC_BODY_TIMEOUT` | `300` | Hub side: seconds the hub waits for the next piece of a request body (a push or a check-in) before it answers 408 and logs one warning line; nothing of that request is written. A client that stalls mid-upload (laptop asleep, network gone) no longer holds a request open for good. A slow link that keeps sending is not cut off. The same limit holds the other way: a download (a file or the manifest) leaves in pieces of 64 KB, and when the reader takes no piece for this many seconds the hub closes the connection, drops the unsent bytes and logs one warning line. A reader that keeps taking pieces is not cut off. |
| `ATLAS_SYNC_HEADER_TIMEOUT` | `30` | Hub side: seconds a connection has to finish its request head (the request line and the headers), counted from the moment it opens, or from the first byte of a later request on a kept-alive connection. When the time runs out the hub closes the connection and logs one warning line. Nothing is read before the head is complete, not even the token. This is a total limit, not an idle one: a head is a few hundred bytes, so a peer that sends one byte now and then is cut off too. |
| `ATLAS_SYNC_MAX_CONNECTIONS` | `64` | Hub side: how many connections the hub holds open at once. A connection past the cap gets `503 Service Unavailable` once it has sent its request head, and the hub closes it; a device that meets the cap can sync again a little later. A household of devices holds a few at a time, so the default is far above what one needs. |
| `ATLAS_SYNC_SHARE` | -- | Comma-separated corpus prefixes this system agrees to exchange with the hub (`reference/sip/,projects/x/`); same as repeatable `--share`. Required when the hub pairs you as a federation peer; nothing outside it is read, sent or pulled. |
| `ATLAS_SYNC_MANIFEST_TTL` | code default | Seconds the hub caches its corpus manifest. |

## Intake (watched drop folder)

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_INTAKE_DIR` | -- | The drop folder `sextant-intake run` scans (for example a cloud-synced `Intake` folder). Required unless `--source` is passed. |
| `ATLAS_INTAKE_LANDING` | `<workspace>/intake` | Where files without a frontmatter `project` or `destination` land, grouped by type and date. |
| `ATLAS_INTAKE_RULES` | `<state>/intake/rules.json` | Optional JSON file of routing rules; prepended to the built-in rules (or replaces them with `"replace_defaults": true`). |

Intake never deletes: imported originals move to `<ATLAS_INTAKE_DIR>/_imported/<date>/` with a `.meta.json` sidecar, and `_imported/MANIFEST.md` is regenerated from the ledger at `<state>/intake/ledger.jsonl`. `sextant-intake --help` lists the commands.

## Telegram and push notifications (optional layers)

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_TELEGRAM_BOT_TOKEN` | -- | Bot token from @BotFather (the bare `TELEGRAM_BOT_TOKEN` is not read). |
| `ATLAS_TELEGRAM_ALLOWED_USERS` | -- | Comma-separated user IDs allowed to command the bot (empty = nobody). |
| `ATLAS_TELEGRAM_CHAT_ID` | -- | The chat agents and jobs send to (`sextant telegram send`, `sextant ask`). No fallback to the allowlist: a guessed destination could be the wrong chat. For a private chat it is your user ID. |
| `ATLAS_TELEGRAM_RATE_MAX` / `ATLAS_TELEGRAM_RATE_WINDOW_S` | `20` / `600` | The flood limit: messages per sender per window, in seconds. Questions and alerts have their own allowance of the same size. `0` turns the limit off. |
| `ATLAS_TELEGRAM_DEDUPE_S` | `300` | The same text from the same sender within this many seconds is sent once. `0` turns the check off. |
| `ATLAS_TELEGRAM_ROUTING_DB` | `<state dir>/telegram/routing.sqlite` | The two-way store (an absolute path): which message came from which sender, open questions, the log of routed messages, mutes. The bot and every sender must resolve the same file. |
| `ATLAS_TELEGRAM_API_BASE` | `https://api.telegram.org` | Another Bot API server for outbound messages (a self-hosted one, or a test double). |
| `ATLAS_SESSION_BOARD` | -- | A Markdown file with one `## <session name>` block per session, shown by the bot's `/agents` (optional; `sextant telegram set board <path>` does the same). |
| `ATLAS_JOB_POLL_INTERVAL` / `ATLAS_JOB_TIMEOUT` | code defaults | Telegram job-poller cadence and per-job timeout. |
| `ATLAS_NTFY_URL` / `ATLAS_NTFY_BASE` / `ATLAS_NTFY_TOPIC` / `ATLAS_NTFY_TOKEN` | -- | ntfy push notifications (server, topic, auth). |
| `ATLAS_NTFY_CMD_TOPIC` / `ATLAS_NTFY_CMD_SECRET` | -- | Inbound phone-to-Brain command channel. |
| `ATLAS_NTFY_COMPLETIONS` | `off` | Push a note when background tasks complete. |

## Transcripts, hooks, and proxies

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_TRANSCRIPT_ROOT` / `ATLAS_TRANSCRIPT_INDEX` | state dir | Where captured transcripts and their index live. |
| `ATLAS_TRANSCRIPT_DROP` | `<state>/transcripts/drop` | Drop directory for `sextant-transcripts ingest` (bring transcripts from any tool). |
| `ATLAS_CLAUDE_CODE_ROOT` | `~/.claude/projects` | Claude Code projects dir to mine transcripts from (the Stop hook derives it from its payload when unset). |
| `ATLAS_DISABLE_AUTOSUMMARIZE` / `ATLAS_DISABLE_SUGGEST_FACTS` / `ATLAS_DISABLE_TRANSCRIPT_MINING` | unset | Opt out of individual stop-hook stages. |
| `OLLAMA_UPSTREAM` / `ATLAS_OLLAMA_PROXY_PORT` | -- | Transcript-capturing Ollama proxy. |
| `OPENAI_PROXY_TARGET` / `ATLAS_OPENAI_PROXY_PORT` | -- | Transcript-capturing OpenAI-compatible proxy. |
| `ATLAS_LOG_LEVEL` | `INFO` | Log level for capture sources. |

## Backup

| Variable | Default | What it does |
| --- | --- | --- |
| `ATLAS_RCLONE_REMOTE` / `ATLAS_RCLONE_ROOT` | -- | rclone remote and path for `sextant-backup` (use a crypt remote for cloud targets). |

## Brain internals (tune only when you know why)

Defaults live in code and are deliberate; unset means a sensible value.

| Variable | What it tunes |
| --- | --- |
| `ATLAS_BRAIN_INLINE_TASKS` | Run tasks inline in the API process (dev mode). |
| `ATLAS_WORKER_HEARTBEAT_INTERVAL` | Worker heartbeat cadence. |
| `ATLAS_SLA_MINUTES` | Task SLA before it counts as late (the sla-check lane registers only when this is > 0 and `ATLAS_NTFY_URL` is set). |
| `ATLAS_TICKET_ARCHIVE_DAYS` | Days a `done` ticket stays in place before the nightly ticket-sync lane moves it to `_archive/<YYYY-MM>-auto/<project>/` with status archived (default 14; negative disables). |
| `ATLAS_SUPERVISOR_MODEL` | Model for the weekly Claude supervisor (headless `claude --print`); default `claude-sonnet-5-5`. |
| `ATLAS_SUPERVISOR_TIMEOUT_S` | Seconds the weekly supervisor run may take (default 900). |
| `ATLAS_LESSONS_LEDGER` | Path of the lessons ledger an approved `lesson` proposal appends to (default: the checkout's `docs/lessons/LESSONS.md`, else `<state>/brain/LESSONS.md`). |
| `ATLAS_SCHEDULER_CATCHUP` | Run missed nightly jobs on next start. |
| `ATLAS_AUTO_SESSION_LOG` | Nightly auto session-log job. |
| `ATLAS_CONFIRM_DECAY_DAYS` | Staleness threshold for confidence decay. |
| `ATLAS_DB_BACKUP_KEEP` | Rotating task-DB backup count. |
| `ATLAS_DIGEST_RESULTS` / `ATLAS_VERIFY_TICKETS` | Worker digest and ticket-verify passes. |
| `ATLAS_BRAIN_ARTIFACT_DIR` | Where task artifacts land. |
| `ATLAS_LOCAL_ONLY` | Three levels, one predicate for the whole program. `on`: refuse cloud providers everywhere (Brain agent routing AND every LLM role). Unset: local by default; a cloud model runs only where a task's routing or a role's provider names one explicitly, never as a silent fallback. `off`: also allow the `auto` chain to fall back to a cloud provider when Ollama is down. When unset, the `auto` provider chain (summarizer, dream mode, weekly synthesis) is local-only: an API key in the environment never sends your transcripts to Anthropic/OpenAI when Ollama is down. Set `ATLAS_LOCAL_ONLY=off` to opt in to that cloud fallback; set it to `on` to also refuse explicitly-configured cloud providers. |
| `ATLAS_SMART_ROUTING` | Cheapest-capable model routing for agents. |
| `ATLAS_CLAUDE_CLI` / `ATLAS_CODEX_CLI` / `ATLAS_OPENCODE_CLI` / `ATLAS_OPENCODE_MODEL` | External agent CLIs the Brain may dispatch to. |
| `ATLAS_CLAUDE_ESCALATION` / `ATLAS_CLAUDE_QUALITY_ESCALATION` / `ATLAS_CLAUDE_QUALITY_THRESHOLD` / `ATLAS_CLAUDE_AUTO_PROMOTE` / `ATLAS_CLAUDE_TASK_ESTIMATE` | Escalation ladder from local model to CLI agents. |
| `ATLAS_BUDGET_PREFLIGHT` | Token-budget preflight before big dispatches. |
| `ATLAS_TRANSCRIPTS_GLOB` | Which transcripts the budget meter counts. |
| `ATLAS_INSPIRE_SAMPLES` / `ATLAS_INSPIRE_TEMPERATURE` | Inspiration-engine sampling. |
| `ATLAS_REVERIFY_LIMIT` / `ATLAS_REVERIFY_RESET` | Stale-fact reverification batch size. |
| `ATLAS_RESEARCH_API_URL` / `RESEARCH_API_KEY` / `ATLAS_RESEARCH_SEARXNG_URL` / `ATLAS_RESEARCH_WEB_SEARCH` / `ATLAS_RESEARCH_CACHE_TTL` / `ATLAS_RESEARCH_DEDUP_DAYS` / `ATLAS_RESEARCH_MIN_WORDS` / `ATLAS_RESEARCH_RETRY` / `ATLAS_RESEARCH_RETRY_THRESHOLD` / `ATLAS_RESEARCH_ROOT` | Research pipeline (search backends, caching, quality floors). |
| `ATLAS_TICKET_DISPATCH` / `ATLAS_TICKET_QUALITY_THRESHOLD` / `ATLAS_TICKET_ORPHAN_DAYS` / `ATLAS_TICKET_STALE_BL_DAYS` / `ATLAS_TICKET_STALE_IP_DAYS` / `ATLAS_TICKET_SYNC_DAYS` / `ATLAS_TICKET_SYNC_REPOS` / `ATLAS_ALLOW_REMOTE_DISPATCH` | Ticket store hygiene and dispatch. |
| `ATLAS_SUGGEST_AUTO_CAP` / `ATLAS_SUGGEST_AUTO_THRESHOLD` / `ATLAS_SUGGEST_CONFIDENCE_THRESHOLD` | Suggested-facts curation thresholds. |
| `ATLAS_TEMPORAL_ROOT` | Temporal-graph storage override. |
| `ATLAS_TUI_APPS` | Comma-separated companion-app names whose session-log events `sextant-doctor` reports (default: none). |
| `ATLAS_KNOWN_PROJECTS` | Extra project names for task-fact scope inference, `name:synonym\|name2` format (default: none). |
| `ATLAS_MODEL_PRICES` | JSON `{"model-prefix": [in_per_1M, out_per_1M]}` extending the built-in price table for spend estimates (unknown models cost 0). |
| `ATLAS_TASK_HINT` / `CLAUDE_HOOK_SESSION_SOURCE` | Session-start hook plumbing. |
| `EDITOR` | Editor opened when a command offers to edit a note or report. |
| `PYTHONIOENCODING` | Standard Python: when set, Sextant leaves the output encoding alone (otherwise a pipe on Windows gets the console's code page). |
| `ATLAS_WEB_SECURE_COOKIE` | `on` sets the Secure flag on the dashboard's auth cookie; use when the web UI sits behind TLS (default off: plain-HTTP loopback). |
| `ATLAS_TUNNEL_CHECK` | `on` makes `sextant-doctor` probe for a Cloudflare tunnel even when `cloudflared` is not on PATH (default: probe only when it is). |

Optional-integration variables you may see in source (`ATLAS_BRAIN_GATEKEEPER`,
`ATLAS_LOOP_STATE_FILE`):
hooks for extensions that are not part of the public distribution; unset means
disabled.
