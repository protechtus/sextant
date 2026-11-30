"""`sextant backup where`: every place THIS install keeps something of yours, and what a backup needs (SEX-072, AG151).

It reads and prints; it creates nothing (no folder, no index, no log line). It never prints the CONTENT of a client
config, only whether the file exists and whether it names this install. The facts reuse `paths.py` and the lists
`uninstall_cmd` keeps (derived state, the only-copy state, the client config files), so `where`, `uninstall` and
`reset --state` cannot disagree about what is rebuilt.
"""

from __future__ import annotations

import fnmatch
import os
import time
from pathlib import Path

from atlas_plus import paths as atlas_paths
from atlas_plus._envnames import spelled as _spelled
from atlas_plus._envnames import spelled_for_new_user as _told
from atlas_plus._term import safe as _safe

#: Seconds the size walk may take over all places together; past that the sizes say "at least".
DEFAULT_TIME_CAP = 10.0

#: Patterns the product really creates that no backup needs: write locks and half-written temporary files in
#: the notes folder (init's `.gitignore`), the rebuilt indexes in the state folder (`reset --state` clears them).
CORPUS_EXCLUDES = ("_atlas/.locks/", "*.w-tmp", "*.imp-tmp", "*.v-tmp")


def _rebuilt_hint(base: str) -> str:
    from atlas_plus._next_step import script
    return {
        "search.sqlite": "the search index: the next search rebuilds it",
        "embeddings": f"the embedding index: {script('embed-index', anywhere=True)} rebuilds it",
        "temporal_graph": "the time graph: rebuilt from the notes",
        "temporal": "the time graph: rebuilt from the notes",
    }.get(base, "rebuilt from the notes")


def _marker_hint() -> str:
    from atlas_plus._next_step import command
    return f"marks the folder as Sextant state: {command('init', anywhere=True)} writes it back"


def _measure(path: Path, deadline: float) -> tuple[int, int, bool, bool]:
    """(files, bytes, complete, holds_sqlite) of a file or tree; stops at `deadline` (complete False). Links are
    not followed. A file that cannot be read is skipped."""
    files = size = 0
    sqlite = False  # a SQLite file inside: not safe to copy while a writer has it open
    try:
        if path.is_file():
            return 1, path.stat().st_size, True, path.name.endswith(".sqlite")
    except OSError:
        return 0, 0, True, False
    stack = [path]
    while stack:
        if time.monotonic() > deadline:
            return files, size, False, sqlite
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(Path(e.path))
                        elif e.is_file(follow_symlinks=False):
                            files += 1
                            size += e.stat(follow_symlinks=False).st_size
                            if e.name.endswith(".sqlite"):
                                sqlite = True
                    except OSError:
                        continue
        except OSError:
            continue
    return files, size, True, sqlite


def _setting(name: str) -> dict | None:
    """The setting that moved a path, in the spelling the user typed; None when the default holds."""
    shown = _spelled(name)
    for typed in (shown, name):
        if os.environ.get(typed, "").strip():
            return {"setting": typed, "value": os.environ[typed].strip()}
    return None


def _state_kind(name: str) -> tuple[str, str]:
    """(loses, why) for one top-level entry of the state folder: loses is "time" or "data"."""
    from atlas_plus import uninstall_cmd as u
    base = name
    for side in ("-wal", "-shm", "-journal"):
        if base.endswith(".sqlite" + side):
            base = base[: -len(side)]
    if base in u.DERIVED_STATE_ENTRIES or any(fnmatch.fnmatch(base, g) for g in u.DERIVED_STATE_GLOBS):
        return "time", _rebuilt_hint(base)
    if name == u.STATE_MARKER:
        return "time", _marker_hint()
    for entry, desc in u.NON_DERIVED_STATE:
        if base == entry:
            if entry == "logs":  # ONE rule for the activity log (MN104 3.9): a record, left out of every route
                return "log", ("the activity log: a record of what Sextant did, not your memory; every backup "
                               "route leaves it out because it can hold sensitive text")
            return "data", desc
    return "data", "not known to be rebuilt: keep it"


def _copy_note(name: str, holds_sqlite: bool) -> tuple[bool, str]:
    """(safe to copy while Sextant runs, how to copy it safely)."""
    if name.startswith("state.sqlite"):
        from atlas_plus._next_step import script
        return False, (f"copy the snapshot {script('db-backup snapshot', anywhere=True)} writes into backups/, "
                       "not the live file")
    if name == "backups":
        return True, "closed snapshot files"
    if holds_sqlite or name.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm")):
        return False, "a database with a write-ahead log: stop Sextant (your assistant, sextant-brain, the dashboard) before you copy it"
    return True, ""


def facts(time_cap: float = DEFAULT_TIME_CAP) -> dict:
    """Everything `where` prints, as data (the `--json` form). Creates nothing."""
    deadline = time.monotonic() + time_cap  # a negative cap stops at once (tests)
    corpus = atlas_paths.memory_root()
    state = atlas_paths.state_dir()
    places: list[dict] = []

    def _place(kind: str, path: Path, loses: str, what: str, safe_copy: bool, how: str = "",
               setting: dict | None = None, exclude: tuple = ()) -> dict:
        exists = path.exists()
        files, size, complete, sqlite = _measure(path, deadline) if exists else (0, 0, True, False)
        row = {"kind": kind, "path": str(path), "exists": exists, "files": files, "bytes": size,
               "size_complete": complete, "loses": loses, "what": what, "safe_while_running": safe_copy,
               "how_to_copy": how, "moved_by": setting, "exclude": list(exclude)}
        places.append(row)
        return row

    ws_setting = _setting("ATLAS_WORKSPACE_ROOT")
    has_versions = (corpus / "versions").is_dir()
    _place("notes", corpus, "data", "your notes (plain Markdown files" + ("; the count includes versions/)"
                                                                          if has_versions else ")"), True,
           "notes are written whole: a temporary file, then a rename",
           _setting("ATLAS_MEMORY_ROOT") or ws_setting, CORPUS_EXCLUDES)
    from atlas_plus._next_step import command as _command
    _place("versions", corpus / "versions", "data",
           f"the history copies of your notes ({_command('versions', anywhere=True)})", True,
           "inside the notes folder: a copy of the notes folder holds it")
    state_row = _place("state", state, "data", "the state folder (split below)", False,
                       "some files are live databases: see the rows below", _setting("ATLAS_STATE_DIR") or ws_setting)
    entries: list[dict] = []
    if state.is_dir():
        try:
            names = sorted(p.name for p in state.iterdir())
        except OSError:
            names = []
        for name in names:
            p = state / name
            files, size, complete, sqlite = _measure(p, deadline)
            loses, why = _state_kind(name)
            safe_copy, how = _copy_note(name, sqlite)
            if name == "transcripts" and (p / "index.sqlite").exists():
                how = "the transcript files copy safely; leave out index.sqlite (rebuilt from them)"
                safe_copy = True
            entries.append({"name": name, "path": str(p), "files": files, "bytes": size, "size_complete": complete,
                            "loses": loses, "why": why, "safe_while_running": safe_copy, "how_to_copy": how})
    state_row["entries"] = entries
    state_row["exclude"] = [e["name"] + ("/" if Path(e["path"]).is_dir() else "") for e in entries
                            if e["loses"] in ("time", "log") and e["name"] != _marker_name()]
    upd = atlas_paths.updates_file()
    if not _inside(upd, state):
        _place("session-log", upd, "data", "the session log the Stop hook writes", True, "",
               _setting("ATLAS_UPDATES_FILE"))
    from atlas_plus import uninstall_cmd as u
    try:
        named = set(u._scan_client_configs())
    except Exception:
        named = set()
    clients = []
    seen: set[str] = set()
    for cand in u._client_config_candidates():
        key = str(cand)
        if key in seen:
            continue
        seen.add(key)
        try:
            if cand.is_file():
                clients.append({"path": key, "names_this_install": key in named})
        except OSError:
            continue
    return {
        "places": places,
        "client_configs": clients,
        "state_exists": state.exists(),
        "notes_exist": corpus.exists(),
        "rebuilt_in_state": [e["name"] for e in entries if e["loses"] == "time"],
        "time_cap_seconds": time_cap,
        "complete_backup": complete_sentence(),
    }


def _marker_name() -> str:
    from atlas_plus import uninstall_cmd as u
    return u.STATE_MARKER


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def complete_sentence() -> str:
    from atlas_plus._next_step import command
    return ("A complete backup is the notes folder (with versions/) and the state folder, less the rows marked "
            f"TIME and LOG; client configs come back with {command('setup', anywhere=True)}.")


def restore_check_lines() -> list[str]:
    """How to check a restore: the printed command is `sextant verify` run against the restored copy."""
    from atlas_plus._next_step import command, doc
    return [
        "To check a restore: copy the backup into a NEW folder, never over the live one.",
        _told("ATLAS_MEMORY_ROOT") + " = the restored notes folder; " + _told("ATLAS_STATE_DIR")
        + " = the restored state folder (set both in the shell you check from).",
        f"Then run {command('verify', anywhere=True)}: it writes one test fact into the restored notes and "
        "searches it back.",
        make_live_line(),
        "Steps for a backup or sync service, for example OneDrive: "
        f"{command('backup where --for onedrive', anywhere=True)}. "
        f"Every service is in {doc('HOWTO-backup-guide.md')}.",
    ]


def make_live_line() -> str:
    """The step that puts a checked restore back in use, with THIS install's folders (MN104 3.2)."""
    from atlas_plus import backup_guide as g
    v = g._values(str(atlas_paths.memory_root()), str(atlas_paths.state_dir()), "")
    return g._fill(g.make_live(), v)


def _size(n: int, complete: bool) -> str:
    from atlas_plus.versions_cmd import _size as fmt
    return fmt(n) if complete else f"at least {fmt(n)} (stopped counting at the time limit)"


def render(f: dict) -> str:
    """The text form of `facts()`."""
    out = ["Where this install keeps your things (read only; nothing was created):", ""]
    for row in f["places"]:
        label = {"notes": "Notes folder", "versions": "Versions folder", "state": "State folder",
                 "session-log": "Session log"}[row["kind"]]
        out.append(f"{label}: {_safe(row['path'])}")
        if row["moved_by"]:
            out.append(f"  set by {row['moved_by']['setting']}")
        if not row["exists"]:
            out.append("  does not exist yet: nothing to back up there (this command creates none)")
            out.append("")
            continue
        n_rows = len(row.get("entries", []))
        out.append(f"  {row['files']:,} file(s), {_size(row['bytes'], row['size_complete'])}"
                   + (f", in {n_rows} entr{'y' if n_rows == 1 else 'ies'} below" if row["kind"] == "state" else ""))
        if row["kind"] != "state":
            out.append(f"  losing it loses {row['loses'].upper()}: {row['what']}")
            out.append("  safe to copy while Sextant runs: " + ("yes" if row["safe_while_running"] else "no")
                       + (f" ({row['how_to_copy']})" if row["how_to_copy"] else ""))
        if row["exclude"]:
            out.append("  leave out: " + ", ".join(row["exclude"]))
        for e in row.get("entries", []):
            line = (f"    {e['loses'].upper():<4}  {_safe(e['name'])}  {_size(e['bytes'], e['size_complete'])}: "
                    f"{e['why']}")
            out.append(line)
            if not e["safe_while_running"] and e["loses"] == "data":
                out.append(f"          not safe to copy while Sextant runs: {e['how_to_copy']}")
        if row.get("entries"):
            out.append("  DATA: only copy, a backup needs it. TIME: rebuilt by itself or by a command, leave it out. "
                       "LOG: a record, leave it out.")
        out.append("")
    out.append("Client registrations and hook settings (outside both folders; contents not shown):")
    if f["client_configs"]:
        for c in f["client_configs"]:
            tag = "names this install" if c["names_this_install"] else "does not name this install"
            out.append(f"  {_safe(c['path'])}  ({tag})")
        from atlas_plus._next_step import command as _cmd
        out.append(f"  losing them loses TIME: {_cmd('setup')} prints the registration again. They can hold other")
        out.append("  programs' tokens: keep them in your normal home folder backup, never in a shared folder.")
    else:
        out.append("  none found")
    out.append("")
    out.append(f["complete_backup"])
    out.extend(restore_check_lines())
    return "\n".join(out) + "\n"
