"""Atlas backup CLI — daily sync + archive to Google Drive via rclone.

Commands:
  atlas-backup verify   check rclone is installed and gdrive remote exists
  atlas-backup now      run backup immediately
  atlas-backup status   show last backup result
  atlas-backup install  register Windows Task Scheduler daily job (requires elevation)
"""

from atlas_plus._next_step import doc as _doc  # a doc a pip install can open (AG140)
from atlas_plus._envnames import spell_text as _spell  # settings named in the user's spelling (AG147)
import json
import os
import subprocess

from atlas_plus._proc import other_party_env as _other_party_env
import sys
from datetime import datetime, timezone
from pathlib import Path

import typer
from atlas_plus._typer import Typer as _SextantTyper  # no Windows $VAR expansion
from rich.console import Console
from rich.table import Table

from atlas_plus import paths as atlas_paths

from atlas_plus.branding import product, prog as _prog

# LES-G2 (ATL-069): a stuck rclone (dead network, an unexpected prompt) must not hold the nightly task
# or a terminal forever. Six hours is above any observed full run; the scheduled task's own limit is
# the second fence.
_RCLONE_TIMEOUT_SECS = 6 * 3600

app = _SextantTyper(help=f"{product()} backup: start with `where` (what to back up, and steps for your backup "
                         "service); verify, now and status mirror the corpus with rclone",
                    no_args_is_help=True)  # bare `sextant backup` lists the commands, as `sextant claims` does
console = Console()

# ---------------------------------------------------------------------------
# Config (override via environment if needed)
# ---------------------------------------------------------------------------
#
# Per ADR-016 (data classification) and the 2026-05-18 audit (CRITICAL-2):
# the rclone remote should point at a CRYPT remote that wraps the underlying
# gdrive remote. Configure once:
#
#   rclone config
#     -> n (new remote) -> name=gdrive_crypt -> storage=crypt
#     -> remote=gdrive:Atlas
#     -> set passphrase + salt; store passphrase in
#        <state dir>\.crypt-passphrase (NTFS user-only ACL)
#
# Then set ATLAS_RCLONE_REMOTE=gdrive_crypt in your env.
#
# Default below points at gdrive_crypt. To migrate from a pre-crypt remote,
# wrap it per https://rclone.org/crypt/ (rationale: ADR-016, docs/adr/).

RCLONE_REMOTE = os.environ.get("ATLAS_RCLONE_REMOTE", "")  # no default: the remote is yours to name
GDRIVE_ROOT = os.environ.get("ATLAS_RCLONE_ROOT", "Atlas")

LOG_DIR = atlas_paths.state_dir() / "logs"
BACKUP_LOG = LOG_DIR / "backup.log"
BACKUP_STATE = LOG_DIR / "backup_state.json"

SCRIPT_DIR = Path(__file__).parent.parent.parent / "scripts"
PS_BACKUP = SCRIPT_DIR / "backup.ps1"
PS_INSTALL = SCRIPT_DIR / "install_backup_task.ps1"

# Hard-excluded file patterns that never leave the workstation regardless of
# crypt remote. Defense in depth: if the crypt config is ever wrong, these
# still do not upload. See ADR-016 Tier 3 (Secrets).
_SECRET_PATTERNS = [
    "**/*.key",
    "**/*.secret",
    "**/*.pem",
    "**/*.pfx",
    "**/*.p12",
    "**/enrollment.secret",
    "**/jwt.secret",
    "**/vault.key",
    "**/event_signing_private.pem",
    "**/.crypt-passphrase",
    "**/.env",
    "**/.env.*",
]

# What to back up
SYNC_TARGETS = [
    {
        "name": "memory corpus",
        "source": str(atlas_paths.memory_root()),
        "dest": f"{RCLONE_REMOTE}:{GDRIVE_ROOT}/memory",
        "exclude": list(_SECRET_PATTERNS),
    },
    {
        "name": "atlas state",
        "source": str(atlas_paths.state_dir()),
        "dest": f"{RCLONE_REMOTE}:{GDRIVE_ROOT}/state",
        # logs are noisy and may capture sensitive content; secrets never leave.
        "exclude": ["logs/**", *_SECRET_PATTERNS],
    },
]

ARCHIVE_TARGETS = [
    {
        "name": "memory archive",
        "source": str(atlas_paths.memory_root()),
        "dest_template": f"{RCLONE_REMOTE}:{GDRIVE_ROOT}/archive/{{date}}/memory",
        "exclude": list(_SECRET_PATTERNS),
    },
    {
        # transcripts, task DB and intake ledger are only copies; the mirror alone gives
        # them no history (round-B 2026-11-09, row 23 residual 3).
        "name": "state archive",
        "source": str(atlas_paths.state_dir()),
        "dest_template": f"{RCLONE_REMOTE}:{GDRIVE_ROOT}/archive/{{date}}/state",
        "exclude": ["logs/**", *_SECRET_PATTERNS],
    },
]

# Identity, not a file count: the mirror must come from OUR corpus / state dir, not from
# whatever a misconfigured root points at (round-B 2026-11-09, row 23 residual 1).
_SOURCE_SIGNATURES = {
    "memory corpus": ("identity", "projects"),
    "atlas state": (".sextant-state", "state.sqlite", "transcripts"),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _rclone_last_line(text: str | None) -> str:
    """rclone's last non-empty line, WHOLE (its own next step sits at the end: AG136), through the
    redaction helper (a path is fine, a secret never)."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return ""
    from atlas_plus.redaction import redact
    return redact(lines[-1]) or ""


def _config_next_step(stderr: str | None) -> str:
    """What to do when rclone could not read its config. Never 'create a remote': the remote may well
    exist, and re-creating it can overwrite a working config (AG136, MN98 F2)."""
    low = (stderr or "").lower()
    verify = _prog("atlas-backup") + " verify"
    if "rclone_config_pass" in low or "decrypt configuration" in low:
        return ("the rclone config is encrypted and no password reached rclone: set RCLONE_CONFIG_PASS "
                "in this shell or in the scheduled task (or give rclone a --password-command), then run "
                f"`{verify}`. Do not re-create the remote: it is still in the config")
    return (f"check the config rclone reads (`rclone config file`, then `rclone listremotes`), then run `{verify}`")


def _remote_check() -> tuple[str, str, str]:
    """('', '', '') when RCLONE_REMOTE is a configured rclone remote, else (what is missing, its kind).

    kind: unset | no-rclone | config (rclone ran but could not list its remotes) | no-remote;
    the third item is rclone's stderr (for the next step)."""
    if not RCLONE_REMOTE:
        return _spell("ATLAS_RCLONE_REMOTE is not set"), "unset", ""  # printed by `now` (AG147: the sibling G28 cannot see)
    r = _rclone("listremotes", capture=True)
    if r.returncode == 127:
        return "rclone is not on PATH", "no-rclone", r.stderr or ""
    if r.returncode != 0:
        # classified before the stdout is parsed: a failed listing is not an empty one (AG136)
        return (f"rclone could not read its config (listremotes exit {r.returncode}): "
                f"{_rclone_last_line(r.stderr) or 'no message'}"), "config", r.stderr or ""
    names = {line.strip().rstrip(":") for line in (r.stdout or "").splitlines() if line.strip()}
    if RCLONE_REMOTE not in names:
        return (f"rclone has no remote named '{RCLONE_REMOTE}' (it has: {', '.join(sorted(names)) or 'none'})",
                "no-remote", "")
    return "", "", ""


def _remote_problem() -> str:
    """'' when RCLONE_REMOTE is a configured rclone remote, else what exactly is missing."""
    return _remote_check()[0]


def _remote_configured() -> bool:
    return _remote_problem() == ""


def _rclone(*args: str, capture: bool = False) -> subprocess.CompletedProcess:
    # --ask-password=false: an encrypted rclone config must fail, not stop a backup run
    # (or a scheduled task) at an interactive prompt (persona pass 2026-11-10, "Dana").
    cmd = ["rclone", "--ask-password=false", *args]
    try:
        return subprocess.run(
            cmd,
            capture_output=capture,
            text=True, encoding="utf-8", errors="replace",
            timeout=_RCLONE_TIMEOUT_SECS, stdin=subprocess.DEVNULL,
            env=_other_party_env(keep_prefixes=("RCLONE_",)),  # rclone: allowlisted (AG127)
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            cmd, 124, stdout="", stderr=f"rclone exceeded {_RCLONE_TIMEOUT_SECS} s and was stopped (LES-G2)")
    except FileNotFoundError:
        # rclone is an optional external tool; its absence is a reportable state, not a crash
        # (deep install lane 2026-11-09: `sextant-backup verify` showed a raw traceback).
        return subprocess.CompletedProcess(cmd, 127, stdout="", stderr="rclone executable not found on PATH")


def _write_state(result: dict) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_STATE.write_text(json.dumps(result, indent=2), encoding="utf-8")


def _read_state() -> dict | None:
    if not BACKUP_STATE.exists():
        return None
    try:
        return json.loads(BACKUP_STATE.read_text(encoding="utf-8"))
    except Exception:
        return None


def _log(msg: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{ts}] {msg}\n"
    with BACKUP_LOG.open("a", encoding="utf-8") as f:
        f.write(line)
    console.print(f"[dim]{ts}[/dim] {msg}")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

@app.command()
def verify():
    """Check rclone is installed, the remote is configured, and it is a crypt wrapper.

    Per ADR-016 (data classification) and the 2026-05-18 audit (CRITICAL-2),
    the active remote must be a crypt-type remote. Verify warns if you are
    still pointing at a plain gdrive remote.
    """
    if not RCLONE_REMOTE:
        # The `now` path had this branch; verify printed "Remote '' not found" (FN1, final pass).
        console.print(_spell("[red]ATLAS_RCLONE_REMOTE is not set.[/red] Name the rclone remote to verify ")
                      + f"(see {_doc('CONFIGURATION.md')}, backup).")
        raise typer.Exit(1)
    result = _rclone("version", capture=True)
    if result.returncode != 0:
        import platform as _pf
        hint = {"Windows": "winget install Rclone.Rclone", "Darwin": "brew install rclone"}.get(
            _pf.system(), "your distro package, or https://rclone.org/install/")
        console.print(f"[red]rclone not found on PATH.[/red] Install it first: {hint}")
        raise typer.Exit(1)
    version_line = result.stdout.splitlines()[0] if result.stdout else "unknown"
    console.print(f"[green]rclone OK[/green]  {version_line}")

    result = _rclone("listremotes", "--long", capture=True)
    if result.returncode != 0:
        # a failed listing is not "no remotes" (AG136, MN98 F2: "Configured remotes: (none)" for a remote
        # that exists in a config rclone could not decrypt)
        from rich.markup import escape as _esc
        from atlas_plus._term import safe as _safe
        console.print(f"[red]rclone could not read its config[/red] (listremotes exit {result.returncode}): "
                      f"{_esc(_safe(_rclone_last_line(result.stderr) or 'no message'))}")
        console.print(f"Next step: {_esc(_config_next_step(result.stderr))}.")
        raise typer.Exit(1)
    # rclone listremotes --long emits "name: type" per line.
    remotes: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if ":" in line:
            n, _, t = line.partition(":")
            remotes[n.strip()] = t.strip()

    if RCLONE_REMOTE not in remotes:
        # Public-facing message: name the env var and the upstream docs, not
        # a private runbook path (polish sweep, quality loop run 29).
        console.print(_spell(
            f"[red]Remote '{RCLONE_REMOTE}' not found.[/red] "
            f"Create it with `rclone config` (use a crypt remote for cloud "
            f"targets: https://rclone.org/crypt/), or point "
            f"ATLAS_RCLONE_REMOTE at an existing remote ({_doc('CONFIGURATION.md')})."
        ))
        console.print(f"Configured remotes: {list(remotes) or '(none)'}")
        raise typer.Exit(1)

    remote_type = remotes.get(RCLONE_REMOTE, "unknown")
    console.print(f"[green]Remote '{RCLONE_REMOTE}' OK[/green] (type: {remote_type})")
    if remote_type != "crypt":
        console.print(_spell(
            f"[yellow]WARNING:[/yellow] remote type is '{remote_type}', not 'crypt'. "
            f"Cleartext at rest on the upstream. Wrap it in a crypt remote "
            f"(https://rclone.org/crypt/) and point ATLAS_RCLONE_REMOTE at "
            f"the crypt wrapper; see ADR-016 (docs/adr/) for why."
        ))

    # Quick connectivity test
    result = _rclone("lsd", f"{RCLONE_REMOTE}:", capture=True)
    if result.returncode != 0:
        if "directory not found" in (result.stderr or "").lower():
            # a brand-new crypt remote has no folder until the first backup writes it (MN24)
            console.print("[green]Remote connection OK[/green] (its folder does not exist yet; the first "
                          "`sextant-backup now` creates it)")
            return
        console.print(f"[yellow]Remote exists but connectivity test failed:[/yellow] {result.stderr.strip()}")
        raise typer.Exit(1)

    console.print("[green]Remote connection OK[/green]")


_SYNC_MAX_DELETE = 50
_MIN_SYNC_SOURCE_FILES = 5


def _count_files_capped(src, cap: int) -> int | None:
    """Count files under a LOCAL source directory, stopping at `cap`.

    Returns None when the source is not a directory,
    in which case the guard does not apply.
    """
    try:
        p = Path(str(src))
        if not p.exists():
            return 0
        if not p.is_dir():
            return None
        n = 0
        for _root, _dirs, files in os.walk(p):
            n += len(files)
            if n >= cap:
                return n
        return n
    except OSError:
        return None


@app.command()
def now(
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Show what would be synced, don't transfer"),
    skip_archive: bool = typer.Option(False, "--skip-archive", help="Skip dated archive snapshots"),
):
    """Run backup immediately."""
    started = datetime.now(timezone.utc)
    date_str = started.strftime("%Y-%m-%d")
    errors: list[str] = []

    problem, kind, rclone_err = _remote_check()
    if problem:
        # EVERY early exit records the failed run and logs it BEFORE it exits: `status` and doctor's
        # Backup line said OK with the last good run while the backup had stopped (AG136, MN98 F1).
        _record_failed_run(started, dry_run, f"Backup refused: {problem}")
        from rich.markup import escape as _esc
        from atlas_plus._term import safe as _safe
        if kind == "config":
            console.print(f"[red]Backup refused: {_esc(_safe(problem))}.[/red] "
                          f"Next step: {_esc(_config_next_step(rclone_err))}.")
            raise typer.Exit(1)
        console.print(
            f"[red]Backup refused: {_esc(_safe(problem))}.[/red] "
            f"{_prog('atlas-backup')} copies your corpus to an rclone remote: install rclone, create a remote "
            "(a crypt remote for any cloud target: https://rclone.org/crypt/), then set "
            + _spell("ATLAS_RCLONE_REMOTE=<name> and optionally ATLAS_RCLONE_ROOT=<folder>. ")
            + "To back up without rclone, copy the corpus folder with any tool you trust "
            f"({_doc('GETTING-STARTED.md')}, 'Backing up'). In a container, back up the data volume instead "
            f"({_doc('HOWTO-docker.md')}, the busybox tar recipe)."
        )
        raise typer.Exit(1)

    _log(f"Backup started (dry_run={dry_run})")

    # --- sync targets (current-state mirror) ---
    for t in SYNC_TARGETS:
        src = t["source"]
        dest = t["dest"]
        name = t["name"]
        extra = ["--no-unicode-normalization"]  # NFC and NFD siblings both survive the trip (AG35)
        for exc in t.get("exclude", []):
            extra += ["--exclude", exc]

        # Guard: a misconfigured/empty source would mirror emptiness onto the
        # remote. Refuse to sync a local directory holding almost nothing.
        _min_files = 1 if "state" in name else _MIN_SYNC_SOURCE_FILES  # a fresh .atlas has four files and is real (AG35)
        n_files = _count_files_capped(src, _min_files)
        if n_files is not None and n_files < _min_files:
            var = "ATLAS_STATE_DIR" if "state" in name else "ATLAS_MEMORY_ROOT"
            msg = (f"SYNC REFUSED {name}: source {src} has only {n_files} file(s) "
                   f"(< {_min_files}); check {var}")
            _log(msg)
            errors.append(msg)
            continue
        signature = _SOURCE_SIGNATURES.get(name)
        if signature and not any((Path(str(src)) / s).exists() for s in signature):
            msg = (f"SYNC REFUSED {name}: source {src} shows none of {signature}; "
                   "it does not look like this install's data, check ATLAS_MEMORY_ROOT / ATLAS_STATE_DIR")
            _log(msg)
            errors.append(msg)
            continue

        _log(f"Syncing {name}: {src} -> {dest}")
        # Deletions AND overwrites on the remote go to a dated trash, never straight away.
        trash = f"{RCLONE_REMOTE}:{GDRIVE_ROOT}/trash/{date_str}/{name.replace(' ', '-')}"
        guard = ["--max-delete", str(_SYNC_MAX_DELETE), "--backup-dir", trash]
        cmd = ["sync", src, dest, "--progress"] + guard + extra
        if dry_run:
            cmd = ["sync", src, dest, "--dry-run"] + guard + extra
        r = _rclone(*cmd)
        if r.returncode != 0:
            msg = f"SYNC FAILED {name}: exit {r.returncode}"
            _log(msg)
            errors.append(msg)
        else:
            _log(f"Sync OK: {name}")

    # --- archive targets (dated snapshots) ---
    if not skip_archive:
        for t in ARCHIVE_TARGETS:
            src = t["source"]
            dest = t["dest_template"].format(date=date_str)
            name = t["name"]
            extra = ["--no-unicode-normalization"]
            for exc in t.get("exclude", []):
                extra += ["--exclude", exc]
            _log(f"Archiving {name}: {src} -> {dest}")
            cmd = ["copy", src, dest, "--progress"] + extra
            if dry_run:
                cmd = ["copy", src, dest, "--dry-run"] + extra
            r = _rclone(*cmd)
            if r.returncode != 0:
                msg = f"ARCHIVE FAILED {name}: exit {r.returncode}"
                _log(msg)
                errors.append(msg)
            else:
                _log(f"Archive OK: {name} -> {dest}")

    elapsed = _write_run_state(started, errors, dry_run)
    success = len(errors) == 0

    if success:
        _log(f"Backup complete in {elapsed:.1f}s")
        console.print(f"\n[green]Backup complete[/green] ({elapsed:.1f}s)")
    else:
        _log(f"Backup finished with {len(errors)} error(s)")
        console.print(f"\n[red]{len(errors)} error(s)[/red] -- check {BACKUP_LOG}")
        raise typer.Exit(1)


def _write_run_state(started: datetime, errors: list[str], dry_run: bool) -> float:
    """Write the state of the run that began at `started`; returns its duration in seconds.

    A dry run is reported as what it is and never replaces the record of the last REAL
    run (wave-2 2026-11-09: `status` after a rehearsal claimed a backup had just
    succeeded and the real timestamp was gone). A failed run keeps `last_real_success`."""
    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    success = len(errors) == 0
    prev = _read_state() or {}
    prev_real_run = prev.get("last_real_run") or (None if prev.get("dry_run") else prev.get("last_run"))
    prev_real_success = prev.get("last_real_success") or (
        prev.get("last_run") if prev.get("success") and not prev.get("dry_run") else None
    )
    state = {
        "last_run": started.isoformat(),
        "duration_s": round(elapsed, 1),
        "success": success,
        "errors": errors,
        "dry_run": dry_run,
        "last_real_run": prev_real_run if dry_run else started.isoformat(),
        "last_real_success": prev_real_success if (dry_run or not success) else started.isoformat(),
    }
    _write_state(state)
    return elapsed


def _record_failed_run(started: datetime, dry_run: bool, reason: str) -> None:
    """A run that stops before it starts still leaves its trace: the state file (not ok, the time,
    the reason in one line, `last_real_success` kept) and a log line, which doctor's Backup line reads."""
    reason = " ".join(reason.split())
    try:
        _log(reason + (" (dry run)" if dry_run else ""))
        _write_run_state(started, [reason], dry_run)
    except OSError as exc:  # an unwritable state dir must not hide the refusal itself
        console.print(f"[yellow]Could not record the failed run:[/yellow] {exc.__class__.__name__}")


@app.command()
def status():
    """Show last backup result."""
    state = _read_state()
    if not isinstance(state, dict) or not state:
        console.print("[yellow]No backup has run yet.[/yellow] Run: sextant-backup now")
        return

    t = Table(show_header=False, box=None)
    t.add_column("key", style="dim")
    t.add_column("value")

    ok = state.get("success", False)
    dry = bool(state.get("dry_run", False))
    verdict = "[green]OK[/green]" if ok else "[red]FAILED[/red]"
    t.add_row("Status", verdict + (" [yellow](dry run, nothing transferred)[/yellow]" if dry else ""))
    t.add_row("Last run", str(state.get("last_run") or "unknown") + (" (dry run)" if dry else ""))
    t.add_row("Last real run", str(state.get("last_real_run") or "never"))
    t.add_row("Last real success", str(state.get("last_real_success") or "never"))
    t.add_row("Duration", f"{state.get('duration_s', '?')}s")
    t.add_row("Dry run", str(dry))

    errors = state.get("errors") or []
    if isinstance(errors, list) and errors:
        t.add_row("Errors", "\n".join(str(e) for e in errors))

    console.print(t)
    console.print(f"\nFull log: {BACKUP_LOG}")


@app.command(hidden=not PS_INSTALL.exists())  # the installer is not part of the public build
def install(
    time: str = typer.Option("02:00", help="Daily run time in HH:MM (24h)"),
):
    """Register the daily backup as a scheduled task (installer not shipped in the public build)."""
    if not PS_INSTALL.exists():
        # The installer script lives in the maintainer's private deploy tree;
        # the public distribution ships without it (P10 sysadmin persona,
        # 2026-10-16: the bare "not found" read as a broken install).
        console.print(
            "[yellow]The scheduled-task installer is not part of the public "
            "distribution.[/yellow]\n"
            "Run backups manually (`sextant-backup now`) or register your own "
            "Task Scheduler entry / cron job for that command."
        )
        raise typer.Exit(1)

    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NonInteractive",
                "-ExecutionPolicy", "Bypass",
                "-File", str(PS_INSTALL),
                "-RunTime", time,
            ],
            text=True, encoding="utf-8", errors="replace",
            env=_other_party_env(settings=True),  # PowerShell: allowlisted, settings without secrets (AG127)
            timeout=300, stdin=subprocess.DEVNULL,  # LES-G2: schtasks registration is seconds; a hung elevation prompt is not
        )
    except subprocess.TimeoutExpired:
        console.print("[red]Task Scheduler registration did not finish within 5 minutes.[/red]")
        raise typer.Exit(1)
    if result.returncode != 0:
        console.print("[red]Task Scheduler registration failed.[/red]")
        console.print("Tip: run this command from an elevated PowerShell prompt.")
        raise typer.Exit(1)
    console.print(f"[green]Scheduled task registered.[/green] Daily at {time}.")


@app.command()
def where(
    as_json: bool = typer.Option(False, "--json", help="The same facts as JSON"),
    service: str = typer.Option("", "--for", help="Steps for one backup or sync service (a wrong name lists them)"),
    markdown: bool = typer.Option(False, "--markdown", help="Print the steps of every service as Markdown"),
    max_seconds: float = typer.Option(10.0, "--max-seconds", hidden=True,
                                      help="Time limit of the size count; sizes past it read 'at least'"),
):
    """Show every place this install keeps your things, what a backup needs, and how to check a restore."""
    # It reads and prints: no folder, index or log line is created (SEX-072, AG151).
    from atlas_plus import backup_where as _bw, backup_guide as _bg
    if markdown:
        sys.stdout.write(_bg.markdown())
        return
    if service:
        key = _bg.resolve(service)
        if key is None:
            sys.stdout.write(_bg.unknown_message(service) + "\n")
            raise typer.Exit(2)
        state = atlas_paths.state_dir()
        sys.stdout.write(_bg.render(key, str(atlas_paths.memory_root()), str(state),
                                    has_db=(state / "state.sqlite").is_file()))
        return
    f = _bw.facts(time_cap=max_seconds)
    if as_json:
        f = dict(f, restore_check=_bw.restore_check_lines())
        sys.stdout.write(json.dumps(f, indent=2, ensure_ascii=True) + "\n")
        return
    sys.stdout.write(_bw.render(f))


if __name__ == "__main__":
    app()
