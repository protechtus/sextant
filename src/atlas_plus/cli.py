"""atlas-plus -- the namesake umbrella CLI.

Atlas ships ~30 focused console scripts (atlas-doctor, atlas-brain, atlas-tickets, ...).
This umbrella is deliberately thin: it answers "what is installed here and where do I
start?" -- version, key paths/ports, and discovery of every installed atlas-* command.
It does not duplicate any subsystem CLI. (The entry point existed since early pyproject
drafts but pointed at a module that was never built -- the namesake command was DOA on
install until 2026-07-02.)
"""

from __future__ import annotations

import os

import re
import typer
from atlas_plus._typer import Typer as _SextantTyper  # no Windows $VAR expansion

# The version is resolved only by the commands that print it: an eager `from atlas_plus import
# __version__` ran the metadata lookup (~90 ms) in every `sextant <command>` (AG92, sweep 24).
def _pkg_version() -> str:
    import atlas_plus
    return atlas_plus.__version__


def __getattr__(name: str):
    if name == "__version__":  # `atlas_plus.cli.__version__` still answers
        return _pkg_version()
    raise AttributeError(name)


from atlas_plus._console import utf8_stdout_when_piped as _utf8_when_piped

_utf8_when_piped()  # captured output keeps non-ASCII paths intact (AG1, pipeline sweep 2026-11-11)
from atlas_plus import paths as atlas_paths

class _RedirectAwareGroup(typer.core.TyperGroup):
    """Typo hints offer real commands only: `sextant uprade` was "Did you mean 'upgrade', 'update'?",
    two hidden redirect words that answer with a pointer, not a command (MN101 F4, AG142)."""

    def resolve_command(self, ctx, args):
        if not args or args[0] in self.commands:
            return super().resolve_command(ctx, args)
        hidden = [n for n in _REDIRECTS if getattr(self.commands.get(n), "hidden", False)]
        saved = {n: self.commands.pop(n) for n in hidden}
        try:
            return super().resolve_command(ctx, args)
        finally:
            self.commands.update(saved)


app = _SextantTyper(
    cls=_RedirectAwareGroup,
    help="Umbrella command: version, overview, and discovery of the whole command family.",
    epilog="New here? Run `sextant` with no arguments for the three first steps; `sextant doctor` checks the "
           "install. Docs: https://github.com/protechtus/sextant/blob/main/docs/GETTING-STARTED.md",
    invoke_without_command=True,
    no_args_is_help=False,
    context_settings={"help_option_names": ["-h", "--help"]},  # `sextant -h` was "No such option" (MN66)
)
class _LazyConsole:
    """Defer rich.console import to first print: rich costs ~69ms of the
    ~400ms first-touch (`sextant --version`) and half the commands never
    print through it (measured, quality loop 2026-09-27)."""

    _real = None

    def __getattr__(self, name):
        if _LazyConsole._real is None:
            from rich.console import Console
            _LazyConsole._real = Console()
        return getattr(_LazyConsole._real, name)


console = _LazyConsole()


def _dist_name() -> str:
    """The installed distribution's name (sextant-ai publicly, atlas-plus privately)."""
    # Two direct lookups instead of packages_distributions(), which reads every installed
    # package's RECORD (0.4 s on a 60-package venv, AG11 sweep 10).
    try:
        from importlib.metadata import PackageNotFoundError, distribution
        for name in ("sextant-ai", "atlas-plus"):
            try:
                distribution(name)
                return name
            except PackageNotFoundError:
                continue
    except Exception:  # noqa: BLE001
        pass
    return "atlas-plus"


def _via_python_m(argv: list[str]) -> bool:
    """`python -m atlas_plus`: argv[0] is the package's own __main__.py."""
    from pathlib import Path

    p = Path(argv[0]) if argv and argv[0] else Path()
    return p.stem == "__main__" and p.parent.name == "atlas_plus"


def _brand() -> tuple[str, str]:
    """(display name, command prefix) based on how the CLI was invoked.

    The public install exposes sextant-* aliases; invoked as `sextant`, speak
    Sextant. Invoked as `atlas-plus` (the private/internal name), speak Keel.
    Same engine; the first touchpoint should not leak the other identity.
    """
    import sys
    from pathlib import Path

    invoked = Path(sys.argv[0]).stem.lower() if sys.argv else ""
    if invoked.startswith("sextant"):
        return "Sextant", "sextant"
    if _via_python_m(sys.argv) and _dist_name() == "sextant-ai":
        # `python -m atlas_plus` (the form `sextant setup` prints) said "Keel" and `atlas-plus setup` on the
        # public install (AG102): argv decides when it names a command, the distribution when it does not.
        return "Sextant", "sextant"
    return "Keel", "atlas"


# The command as THIS user has to type it: one helper for every next-step line (LES-054, AG102).
from atlas_plus._next_step import how_to_run as _how_to_run  # noqa: E402


def _overview() -> None:
    """Print the at-a-glance overview (default action)."""
    name, prefix = _brand()
    doctor = "sextant-doctor" if prefix == "sextant" else "atlas-doctor"
    memory_root = str(atlas_paths.memory_root())
    state_dir = str(atlas_paths.state_dir())
    console.print(f"[bold]{name}[/bold] v{_pkg_version()} -- self-hosted memory + orchestration for your AI sessions")
    console.print(f"  memory root : {memory_root}")
    # The installed-and-tested-but-zero-corpus landing state gave no next
    # step (impatient persona, quality loop run 20) -- flag it right where
    # the user already is. Own line: appended to the path line, rich's
    # wrapping could split the hint at any path length (ubuntu CI caught it).
    try:
        corpus_missing = not any(atlas_paths.memory_root().iterdir())
    except (FileNotFoundError, NotADirectoryError, OSError):
        corpus_missing = True
    if corpus_missing:
        init_cmd = "sextant-init" if prefix == "sextant" else "atlas-init"
        console.print(f"  [yellow]no corpus yet -- run: {init_cmd}[/yellow]")
        # pip cannot print anything after an install, so the first thing a new user types
        # is where "it installed, now what" has to be answered (operator's by-hand install,
        # 2026-11-21). soft_wrap: one step per line whatever the terminal width.
        _name = prefix if prefix == "sextant" else "atlas-plus"
        _u = _how_to_run(_name)
        console.print("  [bold]Installed and working. First time here? Three steps, in order:[/bold]")
        if _u != _name:
            console.print(f"  (type them exactly as shown, from this folder: plain `{_name}` is not on your PATH)", soft_wrap=True, markup=False)
        console.print(f"    1. {_u} init     creates the folder your notes live in", soft_wrap=True, markup=False, highlight=False)
        console.print(f"    2. {_u} setup    prints the line that connects your AI client; copy it, paste it, press Enter", soft_wrap=True, markup=False, highlight=False)
        console.print(f"    3. {_u} verify   proves it works (the last line says ROUND-TRIP: OK)", soft_wrap=True, markup=False, highlight=False)
        from atlas_plus import _next_step as _ns
        if _ns.corpus_elsewhere():
            # day 2 in a terminal without the exports: the corpus made yesterday is elsewhere (MN90, SEX-048)
            from atlas_plus._envnames import spell_text  # the spelling the user typed (AG144)
            console.print(spell_text("  Not your first time? A corpus made with ATLAS_WORKSPACE_ROOT set is found only where that "
                                     "variable is set: set it in this terminal (and in your shell profile) instead of running init again."),
                          soft_wrap=True, markup=False, highlight=False)
    console.print(f"  state dir   : {state_dir}")
    ports = service_ports()
    console.print(f"  services    : MCP :{ports['mcp']} | Web UI (Helm) :{ports['web']} | Brain :{ports['brain']} | Sync :{ports['sync']}")
    console.print(f"  health      : run [bold]{doctor}[/bold]")
    console.print(f"  components  : run [bold]{prefix if prefix == 'sextant' else 'atlas-plus'} components[/bold] -- what's here, what's running, what's optional")
    umbrella = prefix if prefix == "sextant" else "atlas-plus"
    console.print(f"  connect     : run [bold]{umbrella} setup[/bold] -- the MCP registration for this install, filled in; then [bold]{umbrella} verify[/bold]")
    # A package install (pipx, uv tool, PyPI) has no docs/ on disk: point at the published copies.
    from pathlib import Path as _P
    # The clone's docs/, found from the package (an editable install), not from the current
    # directory: a package user inside some other project's `docs/` was pointed at that (AG7).
    _clone_docs = _P(__file__).resolve().parents[2] / "docs"
    from atlas_plus._next_step import doc as _doc  # one rule for every doc a message names (AG140, AG142)
    if (_clone_docs / "GETTING-STARTED.md").exists():  # a package install has no docs/ under any prefix (AG30)
        console.print(f"  docs        : {_doc('GETTING-STARTED.md')} | {_doc('USAGE.md')} | {_doc('CONFIGURATION.md')}")
    else:
        console.print(f"  docs        : {_doc('GETTING-STARTED.md')} (USAGE.md, CONFIGURATION.md beside it)")


@app.callback()
def _main(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", "-V", "-v", help="Print version and exit."),
) -> None:
    """Show the overview when invoked without a subcommand."""
    if version:
        _, prefix = _brand()
        suffix = ""
        try:
            from atlas_plus import _build as _b  # written by the public builder; absent in a checkout
            suffix = f" (source {_b.SOURCE})"
        except Exception:  # noqa: BLE001
            pass
        typer.echo(f"{'sextant' if prefix == 'sextant' else _dist_name()} {_pkg_version()}{suffix}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        _overview()


# One line per command for the default `commands` view, keyed by the name without its family prefix
# ("" is the umbrella itself). A first-timer read 110 "atlas" in the old table: module targets and the
# older names now sit behind --all (SEX-043, AG133).
_PURPOSE = {
    "": "this overview; `commands`, `setup`, `verify`, `search`, `remember` and more as subcommands",
    "backup": "see what to back up and how (where), mirror with rclone (verify, now, status, install)",
    "brain": "the Brain service (a task queue for local models)",
    "brain-chat": "terminal chat against the Brain",
    "brain-worker": "the Brain's local worker",
    "claims": "claims board: who holds which files, between concurrent sessions",
    "contradiction-check": "nightly contradiction check and resolution",
    "db-backup": "back up the SQLite state databases",
    "doctor": "health checks for this install",
    "dream": "Dream Mode: an on-demand reflection pass",
    "embed-index": "build the semantic search index (local embeddings)",
    "fts-rebuild": "rebuild the keyword search index",
    "import": "bring your existing notes and exports with you",
    "init": "create the folder your notes live in",
    "intake": "operate the intake drop folder",
    "job-poller": "pick up queued tickets and dispatch them",
    "mcp": "the MCP memory server your AI client talks to",
    "memory-mcp": "the MCP memory server (older name of mcp)",
    "narrative": "cross-session momentum and narrative",
    "ntfy-listener": "inbound command channel from your phone (ntfy)",
    "pre-compact": "hook: save session state before context compaction",
    "prime": "hook: task-aware context for a prompt",
    "rederive": "the curation review program (same as review-memory)",
    "reflexion-loop": "self-critique on recent facts",
    "reset": "wipe and re-scaffold one area",
    "review-memory": "curate the corpus (`review report` is the weekly check)",
    "session-start": "hook: project context at the start of a session",
    "sprint-summary": "sprint summaries from the git log",
    "suggest-facts": "scan a transcript and propose facts",
    "summarize-session": "the transcript summariser (uses the configured model)",
    "sync": "device sync with a hub",
    "telegram": "Telegram, both ways: send as a named sender, ask a question and wait, see who waits",
    "telegram-bot": "the Telegram bot",
    "temporal": "query the temporal knowledge graph",
    "tickets": "local tickets",
    "transcripts": "list, search and recover session transcripts",
    "uninstall": "report or remove this install's data",
    "versions": "the corpus history: report and prune old copies",
    "web": "the web dashboard (Brain chat, memory browser)",
    "web-ui": "the web dashboard (older name of web)",
    "weekly-synthesis": "the weekly cross-session insight report",
}


def _purpose(name: str) -> str:
    for head in ("sextant-", "atlas-"):
        if name.startswith(head):
            key = name[len(head):]
            break
    else:
        key = ""
    if key == "plus":
        key = ""
    return _PURPOSE.get(key, "")


@app.command("commands")
def cmd_commands(
    json_output: bool = typer.Option(False, "--json", help="Emit JSON (every installed name and its module target)."),
    show_all: bool = typer.Option(False, "--all", help="Also the older names, with each command's module target."),
) -> None:
    """List the installed commands, one line each with what it does (--all: the older names and the module targets too)."""
    import json as _json
    from importlib import metadata

    eps = {
        e.name: e.value
        for e in metadata.entry_points(group="console_scripts")
        if e.name.startswith(("atlas", "sextant"))
    }
    if json_output:
        typer.echo(_json.dumps(eps, indent=2, sort_keys=True))
        return
    if not show_all:
        _, prefix = _brand()
        shown = sorted(n for n in eps if n.startswith(prefix)) or sorted(eps)
        width = max((len(n) for n in shown), default=0)
        for name in shown:
            typer.echo(f"{name.ljust(width)}  {_purpose(name)}".rstrip())
        hidden = len(eps) - len(shown)
        if hidden:
            umbrella = "sextant" if prefix == "sextant" else "atlas-plus"
            typer.echo(f"\n{len(shown)} commands. {hidden} older names (they keep working) and each "
                       f"command's module: {_how_to_run(umbrella)} commands --all")
        return
    # Brand-first: show the family matching how the user invoked us on top
    # (the public install's sextant-* aliases were previously HIDDEN by an
    # atlas-only filter -- the one discovery command concealed the very
    # commands the README teaches).
    _, prefix = _brand()
    first = {n: t for n, t in eps.items() if n.startswith(prefix)}
    rest = {n: t for n, t in eps.items() if not n.startswith(prefix)}
    older = ("older atlas-* names, still working" if prefix == "sextant" else "also installed")
    for group, title in ((first, f"{prefix}-* commands ({len(first)})"),
                         (rest, f"{older} ({len(rest)})")):
        if not group:
            continue
        from rich.table import Table

        table = Table(title=title)
        table.add_column("command", style="bold", overflow="fold")
        table.add_column("target", style="dim", overflow="fold")  # fold, never an ellipsis (cp1252 consoles)
        for name in sorted(group):
            table.add_row(name, group[name])
        console.print(table)


# --- Guessable subcommands (2026-08-26, impatient-user review) ---------------
# Users guess `sextant init` / `sextant doctor` / `sextant search X` by
# convention long before they read that the family is hyphenated binaries.
# Every natural guess should LAND, not error: these delegate to the real
# entry points (extra args pass through untouched).


def _delegate(main_func, name: str, args: list[str]) -> None:
    import sys

    _saved = sys.argv
    sys.argv = [name] + list(args)
    try:
        rc = main_func()
    finally:
        sys.argv = _saved  # a delegated command left argv rewritten for the rest of an in-process caller (tests, the REPL)
    if isinstance(rc, int) and rc:
        raise typer.Exit(rc)  # `sextant doctor --strict` printed FAIL and exited 0 (MN53)


# help_option_names=[]: `sextant import --help` must reach the real importer's help instead of
# being eaten by the umbrella (persona pass 2026-11-10, "Marco").
_PASSTHROUGH = {"context_settings": {"allow_extra_args": True, "ignore_unknown_options": True,
                                     "help_option_names": []}}


@app.command("init", **_PASSTHROUGH)
def cmd_init(ctx: typer.Context) -> None:
    """Scaffold a fresh memory corpus (same as sextant-init)."""
    from atlas_plus.init_cmd import main as init_main

    _delegate(init_main, "sextant init", ctx.args)


@app.command("doctor", **_PASSTHROUGH)
def cmd_doctor(ctx: typer.Context) -> None:
    """Health checks (same as sextant-doctor)."""
    from atlas_plus.doctor.cli import main as doctor_main

    _delegate(doctor_main, "sextant doctor", ctx.args)


@app.command("import", **_PASSTHROUGH)
def cmd_import(ctx: typer.Context) -> None:
    """Import existing knowledge (same as sextant-import)."""
    from atlas_plus.import_cmd import main as import_main

    _delegate(import_main, "sextant import", ctx.args)


@app.command("sync", **_PASSTHROUGH)
def cmd_sync(ctx: typer.Context) -> None:
    """Device sync (same as sextant-sync)."""
    from atlas_plus.sync.cli import main as sync_main

    _delegate(sync_main, "sextant sync", ctx.args)


@app.command("ingest", **_PASSTHROUGH)
def cmd_ingest(ctx: typer.Context) -> None:
    """Ingest dropped transcripts (same as sextant-transcripts ingest)."""
    # The natural guess after reading about the drop dir or Sextant Clip is
    # `sextant ingest` -- it previously errored with "did you mean init?"
    # (impatient-persona finding, quality loop run 4).
    import sys as _sys

    from atlas_plus.transcripts.cli import app as _tapp

    _sys.argv = ["sextant-transcripts", "ingest", *ctx.args]
    _tapp()


@app.command("review", **_PASSTHROUGH)
def cmd_review(ctx: typer.Context) -> None:
    """Curate the corpus (its older name atlas-review-memory keeps working): `sextant review report` is the weekly check."""
    from atlas_plus.curation.cli import main as review_main

    _delegate(review_main, "sextant review", ctx.args)


@app.command("versions", **_PASSTHROUGH)
def cmd_versions(ctx: typer.Context) -> None:
    """Report the corpus history (versions/) and prune old copies (same as sextant-versions)."""
    from atlas_plus.versions_cmd import main as versions_main

    _delegate(versions_main, "sextant versions", ctx.args)


@app.command("uninstall", **_PASSTHROUGH)
def cmd_uninstall(ctx: typer.Context) -> None:
    """Report or remove Sextant's data (same as sextant-uninstall)."""
    from atlas_plus.uninstall_cmd import main as uninstall_main

    _delegate(uninstall_main, "sextant uninstall", ctx.args)


@app.command("reset", **_PASSTHROUGH)
def cmd_reset(ctx: typer.Context) -> None:
    """Wipe + re-scaffold an area (same as sextant-reset)."""
    from atlas_plus.reset_cmd import main as reset_main

    _delegate(reset_main, "sextant reset", ctx.args)


@app.command("claims", **_PASSTHROUGH)
def cmd_claims(ctx: typer.Context) -> None:
    """Claims board between concurrent sessions (same as sextant-claims): claim, list, check, note."""
    from atlas_plus.coord.cli import main as claims_main

    _delegate(claims_main, "sextant claims", ctx.args)


@app.command("telegram", **_PASSTHROUGH)
def cmd_telegram(ctx: typer.Context) -> None:
    """Telegram, both ways (same as sextant-telegram): send, ask, waiting, agents, log."""
    from atlas_plus.telegram.cli import main as telegram_main

    _delegate(telegram_main, "sextant telegram", ctx.args)


@app.command("ask", **_PASSTHROUGH)
def cmd_ask(ctx: typer.Context) -> None:
    """Ask your person one question on Telegram and wait for the answer (same as sextant telegram ask)."""
    from atlas_plus.telegram.cli import main as telegram_main

    _delegate(telegram_main, "sextant telegram", ["ask", *ctx.args])


@app.command("verify", **_PASSTHROUGH)
def cmd_verify(ctx: typer.Context) -> None:
    """Prove the install: start the MCP server over stdio, write one fact, search it back."""
    from atlas_plus.roundtrip import main as roundtrip_main

    raise typer.Exit(roundtrip_main(list(ctx.args)))


@app.command("setup", **_PASSTHROUGH)
def cmd_setup(ctx: typer.Context) -> None:
    """Print the MCP registration and hook entries for THIS install (writes nothing unless --out)."""
    from atlas_plus.setup_cmd import main as setup_main

    raise typer.Exit(setup_main(list(ctx.args)))


@app.command("mcp", hidden=True, **_PASSTHROUGH)
def cmd_mcp(ctx: typer.Context) -> None:
    """Alias of `setup` (the natural guess for "how do I connect my client")."""
    from atlas_plus.setup_cmd import main as setup_main

    raise typer.Exit(setup_main(list(ctx.args)))


@app.command("connect", hidden=True, **_PASSTHROUGH)
def cmd_connect(ctx: typer.Context) -> None:
    """Alias of `setup`."""
    from atlas_plus.setup_cmd import main as setup_main

    raise typer.Exit(setup_main(list(ctx.args)))


@app.command("status")
def cmd_status() -> None:
    """Alias of `components`: what's here, what's running, what's optional."""
    cmd_components(json_output=False)


@app.command("help")
def cmd_help() -> None:
    """Where everything is (for `sextant help` guessers)."""
    _overview()
    console.print("\n[dim]Full option help: sextant --help. All commands: sextant commands.[/dim]")


@app.command("dashboard", hidden=True, **_PASSTHROUGH)
def cmd_dashboard(ctx: typer.Context, _typed: str = "sextant dashboard") -> None:
    """Start the web dashboard (same as sextant-web; needs ATLAS_WEB_API_KEY)."""
    # Three strangers in a row typed `sextant web` and got a pointer (sweep 11): it starts now.
    from atlas_plus.web.app import main as web_main
    from atlas_plus.web import app as _webapp
    # The banner prints inside web.main once every refusal (unknown flag, --port, missing or short
    # key, busy port) has passed: it preceded each of them (AG71 fixed two, AG90 the rest).
    _webapp._START_BANNER = ("Starting the dashboard (same as sextant-web; ATLAS_WEB_HOST and ATLAS_WEB_PORT pick the "
                             f"bind: this start {_webapp.WEB_HOST}:{_webapp.WEB_PORT}, default 127.0.0.1:8766; "
                             "the page loads htmx from the internet).")  # it named only the default (SEX-050 item 9)

    # usage names what was typed: `sextant dashboard --help` said "usage: sextant web" (AG133)
    _delegate(web_main, _typed, ctx.args)


@app.command("web", **_PASSTHROUGH)
def cmd_web(ctx: typer.Context) -> None:
    """Alias of `dashboard`."""
    cmd_dashboard(ctx, _typed="sextant web")


@app.command("backup", **_PASSTHROUGH)
def cmd_backup(ctx: typer.Context) -> None:
    """See what to back up and how (where), or mirror with rclone (verify, now, status); same as sextant-backup."""
    # `sextant backup` was "No such command" while the README names the backup program (SEX-053 item 18).
    from atlas_plus.backup import app as _backup_app

    _backup_app(args=list(ctx.args), prog_name="sextant backup")


@app.command("context", **_PASSTHROUGH)
def cmd_context(ctx: typer.Context) -> None:
    """Print the session priming text (same as sextant-session-start); with words, the task-matched
    facts for those words."""
    from atlas_plus import paths as _paths
    if not _paths.memory_root().exists():
        # Before init the block came back empty, rc 0, with no direction (SEX-047, AG107). stderr only:
        # stdout stays the priming block the hooks and scripts read; both forms (words / none) say it.
        import sys
        from atlas_plus import _next_step as _ns
        print(f"No corpus at {_paths.memory_root()} yet, so there is nothing to prime from."
              f"{_ns.corpus_elsewhere()}\nNext: {_ns.command('init')}", file=sys.stderr)
    if ctx.args:
        from atlas_plus.hooks.prime import main as prime_main

        _delegate(prime_main, "sextant context", ctx.args)
        return
    from atlas_plus.hooks.session_start import main as session_main

    _delegate(session_main, "sextant context", [])


@app.command("prime", hidden=True, **_PASSTHROUGH)
def cmd_prime(ctx: typer.Context) -> None:
    """Alias of `context`."""
    cmd_context(ctx)


@app.command("serve", hidden=True)
def cmd_serve() -> None:
    """Which command serves what (hint only)."""
    console.print("The dashboard: [bold]sextant web[/bold] (same as sextant-web; needs ATLAS_WEB_API_KEY). "
                  "MCP server: [bold]sextant-mcp[/bold]. Brain: [bold]sextant-brain[/bold]. All: sextant commands.")


def _fact_is_blank(fact: str) -> bool:
    """Blank once control and zero-width characters are gone (a BEL-only fact was stored; MN20)."""
    from atlas_plus.mcp.memory_server.routing import _scrub_controls

    return not _scrub_controls(fact or "").replace("\u200b", "").replace("\ufeff", "").strip()


def _stdin_looks_mangled(text: str) -> bool:
    if re.search(r"[A-Za-z]\?[A-Za-z]", text) or re.search(r"(?:^|\s)\?[A-Za-z]", text) or (text.strip() and set(text.strip()) <= {"?"}):
        return True
    if re.search(r"(?<=[A-Za-z ])\?{2,}(?=[A-Za-z ])", text):  # `Gr??e`, `lives in ?? now`: two accents or a CJK word lost in an ASCII pipe (MN72)
        return True  # a `?` between letters: `caf? na?ve` is an accent lost in an ASCII pipe (MN60: two accents slipped through)
    if "\ufffd" in text:
        return True
    visible = [c for c in text if not c.isspace()]
    q = sum(1 for c in visible if c == "?")
    return len(visible) >= 3 and q >= 3 and q / len(visible) >= 0.3


@app.command("add", hidden=True)
def cmd_add(
    fact: str = typer.Argument(..., help="One fact, a sentence or two; `-` reads it from standard input "
                                         "(for quotes a shell would eat: PowerShell 5.1)."),
    scope: str = typer.Option("reference:notes", "--scope"),
) -> None:
    """Alias of `remember`."""
    cmd_remember(fact=fact, scope=scope)


@app.command("remember")
def cmd_remember(
    fact: str = typer.Argument(..., help="One fact, a sentence or two; `-` reads it from standard input "
                                         "(for quotes a shell would eat: PowerShell 5.1)."),
    scope: str = typer.Option(
        "reference:notes", "--scope",
        help="Where it goes: identity | preference:<topic> | project:<name> | reference:<topic> "
             "(default reference:notes).",
    ),
) -> None:
    """Store a fact from the shell (same corpus your assistant reads)."""
    # A newcomer could search but not write without a client (persona pass 2026-11-10);
    # this is the human-direct counterpart of the memory_remember MCP tool.
    from atlas_plus.mcp.memory_server.tools.remember import memory_remember

    if fact == "-":
        import sys as _sys
        raw_in = _sys.stdin.buffer.read() if hasattr(_sys.stdin, "buffer") else _sys.stdin.read().encode("utf-8", "replace")
        fact = raw_in.decode("utf-8", errors="replace").lstrip("\ufeff").strip()
        if not fact:
            _err_console().print("[red]Not stored:[/red] nothing on standard input")
            raise typer.Exit(2)
        if _stdin_looks_mangled(fact):
            # PowerShell 5.1 pipes in ASCII (or the console code page) by default: Japanese arrived as
            # `???????` or U+FFFD runs and was stored as such (MN23). Refuse, name the fix.
            _err_console().print("[red]Not stored:[/red] the text on standard input is not valid UTF-8 (it holds "
                          "replacement characters or runs of '?'). In PowerShell 5.1 run "
                          "`$OutputEncoding = [Text.Encoding]::UTF8` first, or pass the fact as an argument.")
            raise typer.Exit(2)
    if _fact_is_blank(fact):
        _err_console().print("[red]Not stored:[/red] the fact is empty (give some words, or `-` to read standard input).")
        raise typer.Exit(2)
    try:
        result = memory_remember(scope, fact, source="human-direct", interactive=True)
    except RuntimeError as exc:  # the write kill switch (ATLAS_INTERACTIVE_WRITES=off)
        _err_console().print(f"[red]Not stored:[/red] {exc}")
        raise typer.Exit(1)
    except UnicodeEncodeError:
        _err_console().print("[red]Not stored:[/red] this locale cannot write a file name with those characters; set PYTHONUTF8=1 or LANG=C.UTF-8 and run again.")  # the codec dump (AG52)
        raise typer.Exit(1)
    if not result.get("ok"):
        _err = str(result.get("error") or "")
        if "codec can't encode" in _err:
            _err = "this locale cannot write a file name with those characters; set PYTHONUTF8=1 or LANG=C.UTF-8 and run again."  # the codec dump (MN46)
        _err_console().print(f"[red]Not stored:[/red] {_err}")
        raise typer.Exit(1)
    if result.get("already_remembered"):
        console.print(f"Already remembered in {result['file']} (the same fact stands there; nothing written)")
        return
    from atlas_plus import _next_step as _ns
    where = _ns.stored_where(scope)  # feedback/ surprised a stranger (SEX-050 item 11); brain /save says the same (AG107)
    console.print(f"Remembered in {result['file']}{where}{_ns.scope_as_stored(scope)}")  # (SEX-048 item 9)
    if result.get("autocommit_note"):
        console.print(f"[yellow]{result['autocommit_note']}[/yellow]")  # AG57
    if result.get("possible_duplicate"):
        console.print(f"[yellow]{result.get('duplicate_hint')}[/yellow]")
    if result.get("anti_warning"):
        console.print(f"[yellow]{result.get('anti_warning')}[/yellow]")


@app.command("search")
def cmd_search(
    query: str = typer.Argument(..., help="What to look for (meaning-aware when the semantic index exists)."),
    scope: str = typer.Option("", "--scope", help="Restrict to a corpus subdirectory (reference) or a write scope (project:<name>, reference:<topic>)."),
    limit: int = typer.Option(10, "--limit", "-n"),
) -> None:
    """Search your memory from the shell (hybrid keyword + semantic)."""
    if not query.strip():
        _err_console().print("[red]Give a query:[/red] `sextant search \"<words>\"` (an empty query finds nothing).")
        raise typer.Exit(2)
    from atlas_plus.mcp.memory_server.tools.search import (
        confidence_band, memory_search_hybrid, normalize_search_scope,
    )

    # The scope grammar the docs show for writes (project:<name>) works here too
    # (persona pass 2026-11-10, "Priya": it silently matched nothing).
    effective = normalize_search_scope(scope)
    if scope.strip() and not effective:
        console.print(f"[yellow]scope {scope!r} not understood (grammar: reference, project:<name>, "
                      "reference:<topic>, preference:<topic>); searching everything[/yellow]")
    _mr = atlas_paths.memory_root()
    if not _mr.is_dir():
        # before init, a search must not create the state dir and an empty index (sweep 13, AG25)
        from atlas_plus import _next_step  # the step as this install types it (LES-054, AG102)
        _err_console().print(f"[yellow]No corpus yet[/yellow] at {_mr} (nothing was created). Next: run {_next_step.command('init')} first.{_next_step.corpus_elsewhere()}",
                      soft_wrap=True, markup=True, highlight=False)
        raise typer.Exit(1)
    if limit > 50:
        console.print(f"[dim]--limit {limit} is capped at 50 results.[/dim]")  # it silently returned 50 (MN66)
    results, mode = memory_search_hybrid(query=query, scope=effective, limit=limit, loose=True)
    if not results:
        from atlas_plus.mcp.memory_server import fts as _fts
        _why = _fts.last_connect_error()
        if _why:
            _err_console().print(f"[red]Search index unavailable:[/red] {_why}. The notes are intact; the state dir "
                          f"({atlas_paths.state_dir()}) is full, read-only or locked. Free space or fix permissions, then search again.")
            raise typer.Exit(1)
        try:
            _root = atlas_paths.memory_root()
            corpus_files = sum(1 for p in _root.rglob("*.md")
                               if not {"versions", "_atlas", "archive", "_sync"} & set(p.relative_to(_root).parts))
        except OSError:
            corpus_files = 0
        if corpus_files == 0:
            console.print(
                f"[yellow]No hits[/yellow] for {query!r} ({mode}). "
                "An empty corpus has nothing to find yet -- store something first "
                "(sextant remember \"...\" --scope reference:<topic>, ask your assistant, or edit the markdown)."
            )
        else:
            console.print(
                f"[yellow]No hits[/yellow] for {query!r} ({mode}) in {corpus_files} file(s)"
                + (f" under scope {scope!r}" if scope else "")
                + ". Keyword search (fts-only) needs a word that appears in the note; the semantic "
                "index finds meaning but needs Ollama running and `sextant-embed-index` once."
            )
        raise typer.Exit(0)
    console.print(f"[dim]{len(results)} hit(s), retrieval: {mode}, confidence: {confidence_band(results)}[/dim]")
    from rich.markup import escape

    for r in results:
        # Escape BOTH fields: the FTS snippet marks matches as [term], which
        # Rich would swallow as unknown tags (matched words silently vanished
        # -- stranger-test batch 9), and corpus content itself may carry
        # [red]-style markup an author never meant to be interpreted.
        raw_snippet = re.sub(r"<!--\s*source:[^>]*-->", "", r.get("snippet") or "")   # curation metadata (FN6)
        snippet = "".join(c for c in raw_snippet.replace("\n", " ")[:120]
                          if c >= " " or c == "\t")   # no ESC/BEL from a stored note reaches the terminal (AG10)
        from atlas_plus._term import safe as _safe  # a newline in a file name cannot fake a hit line (SEX-048)
        console.print(f"  [bold]{escape(_safe(r['path']))}[/bold]  [dim]{escape(snippet)}[/dim]")


def service_ports() -> dict[str, int]:
    """The ports this install is CONFIGURED for (env), not the defaults: `components` said the
    dashboard was running on :8766 while the user's ran on :47598 (persona pass 2026-11-10)."""
    return {
        "mcp": atlas_paths.env_int("ATLAS_MCP_PORT", 8765),
        "web": atlas_paths.env_int("ATLAS_WEB_PORT", 8766),
        "brain": atlas_paths.env_int("ATLAS_BRAIN_PORT", 8767),
        "sync": atlas_paths.env_int("ATLAS_SYNC_PORT", 8768),
    }


def _port_up(port: int, timeout: float = 0.4) -> bool:
    import socket

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def gather_components(probe_ports: bool = True) -> list[dict]:
    """The control-panel answer: every component, its status, its off switch.

    Pure data (rendered by `components`); each entry:
    {name, what, status, disable} where status is one of
    core | running | not running | ready | disabled | not configured.
    """
    # One concurrent sweep instead of four serial connects: measured 921 ms
    # -> 404 ms for the probe phase on Windows loopback (quality loop run 5;
    # now bounded by the slowest single refused connect, not the sum).
    up: dict[int, bool] = {}
    ports = service_ports()
    if probe_ports:
        from concurrent.futures import ThreadPoolExecutor

        probe = tuple(ports.values())
        with ThreadPoolExecutor(max_workers=len(probe)) as ex:
            up = dict(zip(probe, ex.map(_port_up, probe)))

    out: list[dict] = []
    mem = atlas_paths.memory_root()
    corpus_files = (sum(1 for p in mem.rglob("*.md")
                        if not {"versions", "_atlas", "archive", "_sync"} & set(p.relative_to(mem).parts))
                    if mem.exists() else 0)  # the same count as doctor and the dashboard (MN29: 219 vs 24)
    out.append({
        "name": "Memory corpus",
        "what": f"your knowledge as plain markdown ({corpus_files} file(s) at {mem})",
        "status": "core" if corpus_files else "not configured",
        "disable": "cannot be disabled -- it IS the product (init: sextant-init)",
    })
    out.append({
        "name": "MCP memory server",
        "what": f"exposes the corpus to Claude Code / any MCP client (:{ports['mcp']})",
        "status": ("running" if up.get(ports["mcp"]) else "not running"),
        "disable": "optional -- just don't run it; CLI + files keep working",
    })
    out.append({
        "name": "Keyword search (FTS)",
        "what": "built-in full-text index, rebuilt automatically",
        "status": "core",
        "disable": "always on; rebuild any time: " + __import__("atlas_plus._next_step", fromlist=["script"]).script("fts-rebuild"),
    })
    sem_status = "disabled"
    sem_detail = "set ATLAS_SEMANTIC_SEARCH=off"
    if os.environ.get("ATLAS_SEMANTIC_SEARCH", "").strip().lower() not in ("off", "0", "false", "no"):  # AG77
        try:
            from atlas_plus.mcp.memory_server.embeddings import index_status

            st = index_status()
            sem_status = "ready" if st.get("indexed") else "not configured"
            sem_detail = (
                f"{st.get('indexed', 0)} file(s) embedded"
                if st.get("indexed")
                else "needs Ollama + `sextant-embed-index` once; falls back to keyword search"
            )
        except Exception:
            sem_status = "not configured"
    out.append({
        "name": "Semantic search",
        "what": f"meaning-aware search via local embeddings ({sem_detail})",
        "status": sem_status,
        "disable": "safe to disable: ATLAS_SEMANTIC_SEARCH=off (keyword search remains)",
    })
    out.append({
        "name": "Web dashboard (Helm)",
        "what": f"browser view of tasks/health (:{ports['web']})",
        "status": ("running" if up.get(ports["web"]) else "not running"),
        "disable": "optional -- don't run it and nothing else changes",
    })
    out.append({
        "name": "Brain + nightly jobs",
        "what": f"local task queue + memory hygiene through Ollama (:{ports['brain']})",
        "status": ("running" if up.get(ports["brain"]) else "not running"),
        "disable": "optional -- without it, no background jobs run; everything else works",
    })
    sync_paired = 0
    try:
        from atlas_plus.sync import devices as sync_devices

        sync_paired = sum(1 for d in sync_devices.load_devices() if not d.revoked)
    except Exception:
        pass
    out.append({
        "name": "Device sync",
        "what": f"hub/spoke corpus sync (:{ports['sync']}; {sync_paired} paired device(s))",
        "status": ("running" if up.get(ports["sync"]) else ("ready" if sync_paired else "not configured")),
        "disable": "optional -- single-machine use needs none of it",
    })
    out.append({
        "name": "Telegram bot",
        "what": "mobile control surface",
        "status": ("ready" if os.environ.get("ATLAS_TELEGRAM_BOT_TOKEN")  # the bot reads only this name (AG77: "ready" while the bot exited 1)
                   else "not configured"),
        "disable": "optional -- unset ATLAS_TELEGRAM_BOT_TOKEN / don't run the bot",
    })
    from atlas_plus.autonomous import autonomous_enabled
    auto = autonomous_enabled()
    out.append({
        "name": "Autonomous writes",
        "what": "master switch for background jobs WRITING to your corpus",
        "status": "ready" if auto else "disabled",
        "disable": "off by default on purpose; enable deliberately: ATLAS_AUTONOMOUS=on",
    })
    from atlas_plus._envnames import spell_text  # each setting in the user's spelling (AG139)
    return [{k: (spell_text(v) if isinstance(v, str) else v) for k, v in c.items()} for c in out]


_STATUS_STYLE = {
    "core": "bold green", "running": "green", "ready": "cyan",
    "not running": "yellow", "not configured": "dim", "disabled": "dim",
}

@app.command("find", hidden=True)
def cmd_find(
    query: str = typer.Argument(..., help="What to look for (meaning-aware when the semantic index exists)."),
    scope: str = typer.Option("", "--scope", help="Restrict to a corpus subdirectory (reference) or a write scope (project:<name>, reference:<topic>)."),
    limit: int = typer.Option(10, "--limit", "-n"),
) -> None:
    """Alias of `search` (the first guess a newcomer types)."""
    cmd_search(query=query, scope=scope, limit=limit)



@app.command("components")
def cmd_components(
    json_output: bool = typer.Option(False, "--json", help="Emit JSON instead of a table."),
) -> None:
    """What's on this machine, what's running, and what's safe to turn off."""
    comps = gather_components()
    if json_output:
        import json as _json

        typer.echo(_json.dumps(comps, indent=2))
        return
    name, _ = _brand()
    from rich.table import Table

    if console.width < 120:
        # At 80 columns the table folded `ATLAS_SEMANTIC_SEARCH=off` inside a cell, so no setting could be
        # copied (laptop round 2 E, AG139): one block per component, each line unwrapped.
        from rich.markup import escape
        console.print(f"[bold]{name} components[/bold]")
        for c in comps:
            style = _STATUS_STYLE.get(c["status"], "") or "default"
            console.print(f"[bold]{escape(c['name'])}[/bold]: [{style}]{c['status']}[/{style}]", soft_wrap=True)
            console.print(f"  what: {escape(c['what'])}", soft_wrap=True, highlight=False)
            console.print(f"  off:  {escape(c['disable'])}", soft_wrap=True, highlight=False)
        _footer_components()
        return
    table = Table(title=f"{name} components")
    table.add_column("component", style="bold")
    table.add_column("status")
    table.add_column("what it is", overflow="fold")
    table.add_column("off switch / notes", overflow="fold", style="dim")
    for c in comps:
        style = _STATUS_STYLE.get(c["status"], "")
        table.add_row(c["name"], f"[{style}]{c['status']}[/{style}]", c["what"], c["disable"])
    console.print(table)
    _footer_components()


def _footer_components() -> None:
    from atlas_plus._envnames import spell_text
    console.print(spell_text(
        "[dim]'running' = something answers on that loopback port; another install on this "
        "machine shows here too. Ports come from ATLAS_*_PORT.[/dim]"
    ))
    console.print(
        "[dim]Only the memory corpus is essential. Every service is opt-in: "
        "it is 'on' exactly while you run it, and stopping it never corrupts "
        "anything -- indexes rebuild, and your corpus is plain files.[/dim]"
    )


def main() -> None:
    """Console entry: a closed pipe (`sextant search ... | head`) ends quietly instead of a Rich
    traceback and exit 120 (MN15, sweep 11)."""
    import sys as _sys
    # A C/POSIX locale hands argv over as surrogate escapes: `--scope reference:東京` was refused as
    # control characters and a search crashed inside sqlite (MN25). Re-decode them as UTF-8.
    for _i, _a in enumerate(_sys.argv):
        try:
            _a.encode("utf-8")
        except UnicodeEncodeError:
            try:
                _sys.argv[_i] = _a.encode("utf-8", "surrogateescape").decode("utf-8")
            except UnicodeDecodeError:
                pass
    if _sys.getfilesystemencoding().lower().replace("-", "") != "utf8" and not _sys.flags.utf8_mode:
        _sys.stderr.write("Note: this locale is not UTF-8, so notes with non-ASCII names may be invisible; "
                          + ("set PYTHONIOENCODING=utf-8 (Windows: the console code page decides the pipe encoding).\n" if _sys.platform == "win32" else "set PYTHONUTF8=1 (or LANG=C.UTF-8).\n"))
    # `sextant remember "---bad"` reached Click's option parser ("No such option: ---bad",
    # exit 2) instead of the documented refusal (FN2, final pass): say what to do.
    if len(_sys.argv) > 2 and _sys.argv[1] in ("remember", "search") and any(
            a.startswith("---") for a in _sys.argv[2:]):
        _sys.stderr.write("A fact or query cannot start with `---` (it would close a note's frontmatter): drop the "
                          "leading dashes; dashes later in the text are fine.\n")  # `--` and `-` do not help (AG93 F4)
        raise SystemExit(2)
    try:
        app()
    except OSError as exc:
        # Only a stream error with no path behind it is a closed pipe; a failed init on a bad
        # path raised EINVAL too and exited 0 in silence (AG22, sweep 12).
        if exc.filename is None and (exc.errno in (22, 32) or exc.__class__.__name__ == "BrokenPipeError"):
            try:
                _sys.stdout.close()
            except Exception:  # noqa: BLE001
                pass
            raise SystemExit(0)
        raise


# ---------------------------------------------------------------- guessed command names redirect in one bounce (MN54: `install` suggested `uninstall`; AG61: with arguments too)
_REDIRECTS = {
    "install": "To set up: `sextant init`, then `sextant setup --client <name>`. To remove: `sextant uninstall`.",
    "save": "Did you mean `sextant remember \"<fact>\"`?",
    "store": "Did you mean `sextant remember \"<fact>\"`?",
    "recall": "Did you mean `sextant search <words>` or `sextant context`?",
    "list": "Did you mean `sextant search <words>` (facts) or `sextant components` (what is installed)?",
    "forget": "Facts are plain Markdown: edit or delete the line in the note `sextant search` names. `sextant uninstall` removes the whole corpus.",
    # the upgrade line is filled in when the redirect runs: it depends on how this copy was installed (AG103)
    "update": "Facts are plain Markdown: edit the line in the note `sextant search` names. To upgrade the package: {upgrade}.",
    # `upgrade` got typer's bare "No such command" with no upgrade line (SEX-044 finding 2b, AG111)
    "upgrade": "To upgrade the package: {upgrade}. Then run `sextant verify`.",
}


def _err_console():
    from rich.console import Console
    return Console(stderr=True, highlight=False)


def _make_redirect(name: str, sentence: str):
    def _redirect(ctx: typer.Context) -> None:
        _extra = " ".join(ctx.args)
        _text = sentence
        if "{upgrade}" in _text:
            from atlas_plus._next_step import upgrade_line
            _text = _text.replace("{upgrade}", upgrade_line())
        if name == "upgrade" and not _extra:
            # GETTING-STARTED: "`sextant upgrade` prints the line that fits how your copy was installed".
            # It is that answer, not a refusal: stdout, exit 0 (MN101 F4, AG142).
            print(_text)
            raise typer.Exit(0)
        # stderr, like every other refusal: exit 2 with the reason on stdout was missed by scripts (AG102)
        _head = (f"`sextant {name}` takes no arguments." if name == "upgrade"
                 else f"No such command '{name}'.")
        _err_console().print(f"[yellow]{_head}[/yellow] {_text}" + (f" (you typed: {name} {_extra[:80]})" if _extra else ""))
        raise typer.Exit(2)
    _redirect.__name__ = f"_redirect_{name}"
    _redirect.__doc__ = sentence.replace("{upgrade}", "`pip install -U sextant-ai`")
    return _redirect


for _name, _sentence in _REDIRECTS.items():
    if _name not in {c.name for c in app.registered_commands}:
        app.command(_name, hidden=True, context_settings={"allow_extra_args": True, "ignore_unknown_options": True, "help_option_names": []})(_make_redirect(_name, _sentence))


if __name__ == "__main__":
    main()
