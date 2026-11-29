"""First-run scaffolding: create the memory corpus skeleton and state dir.

The stranger's first ten minutes (optimization arc X1, 2026-07-30): a fresh
install lands on a machine with no memory corpus, no identity file, and ~30
commands. This command gives that machine a working shape in one step:

    atlas-init            # create ~/.memory skeleton + ~/.atlas, print next steps
    atlas-init --dry-run  # show what would be created, touch nothing

(The public distribution also exposes it as `sextant-init`.)

Idempotent and non-destructive by design: existing files and directories are
NEVER touched or overwritten; re-running reports "exists" and creates only
what is missing. Respects ATLAS_MEMORY_ROOT / ATLAS_STATE_DIR / the workspace
resolution in atlas_plus.paths.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from atlas_plus import paths as atlas_paths

_SCOPE_DIRS = ["identity", "feedback", "projects", "reference", "sessions"]

_GITIGNORE = """\
# Written by sextant-init. Per-machine state that must not travel with a shared corpus:
# history copies (one per machine, names collide), write locks, the search index.
versions/
_atlas/.locks/
_atlas/*.sqlite
_atlas/*.sqlite-*
_atlas/sync-conflicts/
_atlas/sync-inbox/
*.w-tmp
*.imp-tmp
*.v-tmp
"""

_GITATTRIBUTES = """\
# Written by sextant-init. Notes are LF on every OS; without this a Windows checkout
# rewrites them to CRLF and every synced or pulled file reads as changed.
* text=auto eol=lf
"""

_IDENTITY_TEMPLATE = """\
---
id: user
title: Your Name
type: identity
status: active
priority: critical
---

# Your Name

Introduce yourself to your own memory. Sessions are primed from this file,
so write it the way you would brief a sharp new collaborator:

- What you go by, and anything a session should always know about you.
- How you like to work (short answers? plans first? tests always?).
- Current focus: the projects or goals that matter right now.

Replace this file's contents freely; it is yours. The `title:` above becomes
your display name in session context (override with ATLAS_USER_NAME).
"""

_SCOPE_READMES = {
    "feedback": "Durable corrections and preferences. One rule per file.\n",
    "projects": "One file per ongoing project: state, goals, constraints.\n",
    "reference": "External facts worth keeping: systems, people, glossaries.\n",
    "sessions": "Session logs land here (hooks write these for you).\n",
}


def _permission_sentence(p: Path, exc: PermissionError) -> str:
    """One sentence instead of a traceback, with the fix for the platform (AG26, MN20)."""
    import os as _os
    why = exc.strerror or "permission denied"
    if _os.name == "nt":
        fix = ("the folder is read-only or owned by another account: check its permissions "
               "(Properties > Security, or icacls) or choose another ATLAS_WORKSPACE_ROOT")
    else:
        fix = ("the directory belongs to another user; in Docker a bind-mounted /data must be writable "
               "by the container user (uid 1000): on the host, chown -R 1000:1000 <dir>")
    return f"sextant-init: cannot write {p}: {why}. {fix}."


def run_init(dry_run: bool = False) -> dict:
    """Create the skeleton. Returns {created: [...], existed: [...]}.

    Never overwrites anything. dry_run lists actions without touching disk.
    """
    memory_root = atlas_paths.memory_root()
    state_dir = atlas_paths.state_dir()
    created: list[str] = []
    existed: list[str] = []

    def _path_blocker(p: Path) -> str:
        """What stands where the folder should go (MN88, sweep 26): a link whose target is gone, or a file,
        at ``p`` or above it. mkdir answered those with FileExistsError / NotADirectoryError: a traceback."""
        for q in (p, *p.parents):
            try:
                if q.is_dir():
                    return ""
                if q.is_symlink():
                    return f"{q} is a link whose target does not exist. Remove the link or create its target"
                if q.exists():
                    return f"{q} is a file, not a folder. Move it away"
            except OSError:
                return ""
        return ""

    _ELSEWHERE = ("or point ATLAS_MEMORY_ROOT (the notes) or ATLAS_STATE_DIR (the state) at another folder, "
                  "then run `sextant init` again.")

    def _ensure_dir(p: Path, private: bool = False) -> None:
        if p.is_dir():
            existed.append(str(p))
        else:
            blocker = _path_blocker(p)
            if blocker:  # before the dry-run report too: it would list the folder as one it will create
                raise SystemExit(f"Cannot create {p}: {blocker}, {_ELSEWHERE}")
            created.append(str(p))
            if not dry_run:
                try:
                    if private:
                        # 0700 on POSIX: the notes, the index and the sync registry were world-readable
                        # under umask 022 (MN86, sweep 25); the subdirectories sit behind this one
                        from atlas_plus._fsutil import make_private_dir
                        make_private_dir(p)
                    else:
                        p.mkdir(parents=True, exist_ok=True)
                except PermissionError as exc:
                    raise SystemExit(_permission_sentence(p, exc)) from None
                except OSError as exc:  # a broken junction, a name the filesystem refuses, a read-only volume
                    raise SystemExit(f"Cannot create {p}: {exc.strerror or exc}. Check what is at that path, "
                                     f"{_ELSEWHERE}") from None

    def _ensure_file(p: Path, content: str) -> None:
        if p.exists() and not (p.is_file() and p.stat().st_size == 0 and content):
            existed.append(str(p))
        else:
            created.append(str(p))  # a zero-byte scaffold file (a full disk or a kill) is written again (AG74)
            if not dry_run:
                try:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    tmp = p.with_name(f".{p.name}.{__import__('os').getpid()}.init-tmp")
                    tmp.write_text(content, encoding="utf-8", newline="\n")  # LF on every OS: a Windows scaffold synced to a Linux hub conflicted on every file (MN24)
                    __import__('os').replace(tmp, p)  # atomic: a full disk left identity/user.md at 0 bytes for good (AG74)
                except PermissionError as exc:
                    raise SystemExit(_permission_sentence(p, exc)) from None
                except OSError as exc:
                    try:
                        tmp.unlink()
                    except (OSError, UnboundLocalError):
                        pass
                    raise SystemExit(f"Could not write {p}: {exc.strerror or exc}. Free some space (or fix the folder) and run sextant init again; it repairs what is missing.") from None

    _ensure_dir(memory_root, private=True)
    for scope in _SCOPE_DIRS:
        _ensure_dir(memory_root / scope)
    _ensure_file(memory_root / "identity" / "user.md", _IDENTITY_TEMPLATE)
    for scope, blurb in _SCOPE_READMES.items():
        _ensure_file(memory_root / scope / "_README.md", blurb)
    # A corpus pushed to git carried per-machine history copies and lock files; two people then
    # hit add/add conflicts on `versions/` and a committed lock stalled every write (AG19).
    _ensure_file(memory_root / ".gitignore", _GITIGNORE)
    _ensure_file(memory_root / ".gitattributes", _GITATTRIBUTES)
    # The marker claims the directory for the destructive commands, so it may only go into a
    # directory that is empty, new, or already Sextant's (round-B re-audit 2026-11-09, row 2:
    # ATLAS_STATE_DIR=~/Documents must stop here, not after the first `reset --state`).
    from atlas_plus import uninstall_cmd as _un
    if state_dir.exists() and any(state_dir.iterdir()) and not _un.looks_like_sextant_state(state_dir):
        sample = ", ".join(sorted(p.name for p in list(state_dir.iterdir())[:5]))
        from atlas_plus._envnames import spelled  # the name the user typed, never inside the path (AG144)
        _name = spelled("ATLAS_STATE_DIR")
        raise SystemExit(
            f"REFUSED: {_name}={state_dir} already holds other things ({sample}, ...)\n"
            "and shows no sign of being Sextant state. Sextant will not claim it: point\n"
            f"{_name} at a new or empty directory (for example {state_dir / 'sextant-state'})."
        )
    _ensure_dir(state_dir, private=True)
    # Positive ownership marker: the uninstaller refuses to delete a "state dir" without it
    # (data-safety audit 2026-11-09: a mistyped ATLAS_STATE_DIR could aim rmtree anywhere).
    marker = state_dir / ".sextant-state"
    if not dry_run and not marker.exists():
        marker.write_text("created by sextant-init; marks this directory as Sextant state. Do not delete.\n", encoding="utf-8")

    return {
        "memory_root": str(memory_root),
        "state_dir": str(state_dir),
        "created": created,
        "existed": existed,
        "dry_run": dry_run,
    }


def main() -> None:
    """Entry point for atlas-init / sextant-init."""
    from atlas_plus._console import utf8_stdout_when_piped
    utf8_stdout_when_piped()
    from atlas_plus import _next_step  # usage errors name --help (LES-054)
    parser = _next_step.ArgumentParser(
        description="Create the memory corpus skeleton and state directory (first run).",
    )
    parser.add_argument("--dry-run", "-n", action="store_true",
                        help="Show what would be created without touching disk.")
    args = parser.parse_args()

    result = run_init(dry_run=args.dry_run)
    verb = "Would create" if args.dry_run else "Created"

    print(f"Memory corpus: {result['memory_root']}")
    print(f"State dir:     {result['state_dir']}")
    # A corpus left by an earlier install went unnoticed: the dry run listed only the state dir and
    # never said the notes were found and would be reused (laptop install, 2026-11-23, SEX-043).
    if result["memory_root"] in result["existed"]:
        print(f"\nFound an existing corpus at {result['memory_root']}: it is kept and reused. "
              "Nothing in it is overwritten; only missing pieces are added.")
    from atlas_plus._envnames import spell_text  # the relocate hint names the spelling the user typed (AG139)
    print(spell_text("\nBoth folders sit outside this install: they stay when a virtual environment is removed and "
                     "every Sextant\ninstall on this account uses them (relocate with ATLAS_MEMORY_ROOT and "
                     "ATLAS_STATE_DIR; `sextant uninstall`\nreports them)."))
    if result["created"]:
        print(f"\n{verb}:")
        for p in result["created"]:
            print(f"  + {p}")
    if result["existed"] and not result["created"]:
        print("\nEverything already exists -- nothing to do.")

    if not args.dry_run:
        # Each command as THIS install must type it: bare `sextant verify` was "not recognized" in a
        # shell without the venv activated, while setup printed the full path (SEX-043 f, AG107).
        c = _next_step.command
        # The full path, as the shell shows it: "identity/user.md" alone left a first-timer looking for
        # it in the current folder (SEX-052 item 5); a path with a space stays copyable in quotes.
        user_md = str(Path(result["memory_root"]) / "identity" / "user.md")
        user_md_shown = f'"{user_md}"' if " " in user_md else user_md
        print(
            "\nNext steps:\n"
            f"  1. Edit {user_md_shown} -- introduce yourself to your memory.\n"
            f"  2. Wire your MCP client: run {c('setup')} -- it prints the one-line\n"
            "     `claude mcp add ...` for THIS install (paths baked in) and the JSON for\n"
            "     Claude Desktop or Cursor.\n"
            f"  3. Prove it works: {c('verify')} (it writes one small test fact to\n"
            "     projects/demo.md in your corpus and searches it back; delete that file any time).\n"
            f"  4. See what's here: {c('components')}. Check health: {c('doctor')}.\n"
        )
    sys.exit(0)


if __name__ == "__main__":
    main()
