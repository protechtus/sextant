"""Steps per backup or sync service for `sextant backup where --for <service>` (SEX-072, AG151).

ONE source: the command prints these steps with this install's real paths, and docs/HOWTO-backup-guide.md is rendered
from the same text with placeholders (`sextant backup where --markdown`; tests/test_ag151.py fails when the doc
drifts). Sextant tells, it does not do: nothing here runs, installs or configures another program, asks for a
credential or uploads anything. Each service says what was tried for real and what is UNVERIFIED.

Shared steps come from ONE place each (AG151 round 2, MN104 3.3, 3.8, 3.9, 3.2): the snapshot step (`SNAPSHOT`, left
out with a reason when this install has no task database), the robocopy exit-code sentence (added after every
robocopy block), the activity-log rule (`LOG_RULE`, every copy line leaves logs/ out) and the make-it-live step that
ends every restore text.
"""

from __future__ import annotations

import os

NOTES = "<notes folder>"
STATE = "<state folder>"
DEST = "<backup folder>"
SNAPSHOT = "@snapshot"  # a step placeholder: render() puts the one snapshot sentence here, or leaves it out

ROBOCOPY_EXIT = "robocopy ends with exit code 1 when it copied files: that is success."
LOG_RULE = ("Every copy here leaves out logs/, the activity log: Sextant works without it, and it can hold "
            "sensitive text (the rclone route of {backup_now} leaves it out for the same reason).")

_TWO_MACHINES = ("Two machines writing one synced folder fight: each one's index and databases overwrite the "
                 "other's, and notes come back as conflicted copies. For two machines use {sync}: one machine "
                 "is the hub, the other sends and receives notes one write at a time, and a clash is kept as a "
                 "conflict note instead of a lost write (see {sync_doc}).")
_LIVE_DB = ("A program that copies a database while Sextant writes it can keep a broken copy. So copy the "
            "folders with the copy lines above on a schedule, and never move the live state folder into a "
            "synced folder.")

_COPY_WIN = ['robocopy "{notes}" "{dest}\\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp',
             'robocopy "{state}" "{dest}\\state" /E /XD logs /XF search.sqlite* state.sqlite state.sqlite-wal '
             'state.sqlite-shm']
_COPY_NIX = ["rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' "
             "'{notes}/' '{dest}/notes/'",
             "rsync -a --exclude '/logs/' --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude "
             "'state.sqlite-wal' --exclude 'state.sqlite-shm' '{state}/' '{dest}/state/'"]


def _restore(get_back: str = "copy notes and state from the backup into a NEW folder") -> str:
    return (f"Restore: {get_back}, never over the live one. When state.sqlite is missing there, copy the newest "
            "backups/state_<time>.sqlite to state.sqlite. Check it: set {mem} and {st} to the restored folders in "
            "one shell and run {verify}.")


def make_live() -> str:
    """The step that puts a checked restore back in use (MN104 3.2): ends every restore text and the `where` footer."""
    return ("Put it back in use, one of two ways. (a) The folders this install uses ({notes} and {state}) are gone "
            "or empty: copy the checked notes into {notes} and the checked state into {state}, close that check "
            "shell, and run {verify} in a new one. (b) You keep the restored folders where they are: set {mem} and "
            "{st} to them where your assistant and hooks read settings, then run {setup} and use the line it "
            "prints.")


def _cloud(name: str, folder: str, copy: list[str], tried: str) -> dict:
    return {
        "title": name,
        "dest": f"<{folder}>/Sextant-backup",
        "tried": tried,
        "steps": [
            SNAPSHOT,
            f"Copy both folders into a folder of their own inside {folder}, here {{dest}}. The copy leaves out "
            "the write locks, the temporary files, the rebuilt search index and the live task database:",
            *["    " + c for c in copy],
            f"Let {name} upload {{dest}}. Run the snapshot and the copy again on a schedule (Task Scheduler, "
            "cron, launchd): a copy is only as new as its last run.",
        ],
        "trap": _LIVE_DB + " " + _TWO_MACHINES,
        "restore": _restore(),
    }


_WIN_TRIED = ("TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a "
              "database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), "
              "then {verify} on the restored copy: ROUND-TRIP OK.")
_UNTRIED_CLIENT = "UNVERIFIED: the {name} client itself was not run; no cloud account was used. "

_USB = {
    "title": "a USB stick or a network drive (a plain copy)",
    "dest": "<your drive>/Sextant-backup",
    "tried": ("TRIED (Windows): the robocopy lines into a local folder standing in for the drive, restore, check, "
              "put back in use (way a), then a search with the default settings found the fact. The rsync lines "
              "were not run (no rsync on the test machine)."),
    "steps": [
        SNAPSHOT,
        "Plug in the drive and copy both folders into a folder of their own on it, here {dest}:",
        *["    " + c for c in _COPY_WIN + _COPY_NIX],
        "Run the snapshot and the copy again whenever you want a newer backup. Optional on Windows: add {dest} "
        "to File History (--for file-history) to keep older versions of it.",
    ],
    "trap": _LIVE_DB + " A drive that stays plugged in dies with the machine in a fire or a theft: keep one copy "
            "somewhere else.",
    "restore": _restore(),
}

SERVICES: dict[str, dict] = {
    "onedrive": _cloud("OneDrive", "your OneDrive folder", _COPY_WIN + _COPY_NIX,
                       _UNTRIED_CLIENT.format(name="OneDrive") + "The rsync lines (macOS) were not run. " + _WIN_TRIED),
    "google-drive": _cloud("Google Drive", "your Google Drive for desktop folder", _COPY_WIN + _COPY_NIX,
                           _UNTRIED_CLIENT.format(name="Google Drive") + "The rsync lines were not run (no rsync "
                           "on the test machine). " + _WIN_TRIED),
    "dropbox": _cloud("Dropbox", "your Dropbox folder", _COPY_WIN + _COPY_NIX,
                      _UNTRIED_CLIENT.format(name="Dropbox") + "The rsync lines were not run (no rsync on the "
                      "test machine). " + _WIN_TRIED),
    "icloud": _cloud("iCloud Drive", "your iCloud Drive folder", _COPY_NIX,
                     "UNVERIFIED: not run (no macOS on the test machine); the rsync lines were not run either."),
    "usb": _USB,
    "syncthing": {
        "title": "Syncthing",
        "tried": "UNVERIFIED: Syncthing is not installed on the test machine and none was installed.",
        "steps": [
            SNAPSHOT,
            "Copy {notes} and {state} into a folder of their own (the copy lines under --for usb), here {dest}.",
            "In Syncthing, add {dest} as a folder and share it with your backup device. Mark it Send Only on "
            "this machine and Receive Only on the backup device.",
            "Add these lines to the folder's ignore patterns (.stignore): _atlas/.locks, *.w-tmp, *.imp-tmp, "
            "*.v-tmp, search.sqlite*, state.sqlite-wal, state.sqlite-shm, /state/logs.",
        ],
        "trap": ("Syncthing between two machines that both run Sextant on one folder is the two writers "
                 "trap. " + _TWO_MACHINES),
        "restore": _restore(),
    },
    "file-history": {
        "title": "Windows File History (a USB or network drive)",
        "dest": "<a folder you add to File History>/Sextant-backup",
        "tried": "UNVERIFIED: File History was not switched on (it is a system setting). " + _WIN_TRIED,
        "steps": [
            SNAPSHOT,
            "File History saves Libraries, the Desktop and the folders you add. Copy both folders into a folder "
            "you add to File History, here {dest}:",
            *["    " + c for c in _COPY_WIN],
            "Settings, Update and Security, Backup, More options: Add a folder: {dest}. Pick the drive under "
            "Back up using File History. No File History? Use --for usb.",
        ],
        "trap": ("A program that copies a database while Sextant writes it can keep a broken copy: File History "
                 "copies a file at whatever moment it runs, and it skips a file another program holds open. So "
                 "let it back up the copy, never the live state folder."),
        "restore": _restore(),
    },
    "time-machine": {
        "title": "macOS Time Machine (a USB or network drive)",
        "tried": "UNVERIFIED: not run (no macOS on the test machine).",
        "steps": [
            SNAPSHOT,
            "Time Machine backs up your whole home folder, so {notes} and {state} are in it when they live "
            "under your home folder. Run the snapshot before the hourly backup (a launchd job).",
            "Optional: System Settings, General, Time Machine, Options: exclude {state}/search.sqlite (rebuilt) "
            "and {state}/logs.",
        ],
        "trap": "A program that copies a database while Sextant writes it can keep a broken copy. The snapshot "
                "in backups/ is the copy to trust.",
        "restore": _restore(),
    },
    "rclone": {
        "title": "rclone",
        "tried": ("TRIED: rclone v1.73.5, sync to a local folder, rclone check (0 differences), rclone copy back "
                  "into a new folder, {verify}: ROUND-TRIP OK. A cloud remote was not used. {backup_now} itself "
                  "was not run against a remote."),
        "steps": [
            "{backup_now} does this for you once a remote is set: see {backup_verify}. By hand:",
            SNAPSHOT,
            "    rclone sync \"{notes}\" <remote>:sextant/notes --exclude \"_atlas/.locks/**\" --exclude \"*.w-tmp\" "
            "--exclude \"*.imp-tmp\" --exclude \"*.v-tmp\"",
            "    rclone sync \"{state}\" <remote>:sextant/state --exclude \"search.sqlite*\" --exclude \"state.sqlite\" "
            "--exclude \"state.sqlite-wal\" --exclude \"state.sqlite-shm\" --exclude \"logs/**\"",
            "For a cloud remote, wrap it in a crypt remote first (https://rclone.org/crypt/).",
        ],
        "trap": ("rclone sync deletes on the remote what is gone here: point it at a folder used only for this. "
                 + _TWO_MACHINES),
        "restore": _restore("rclone copy <remote>:sextant/notes and <remote>:sextant/state into a NEW folder"),
    },
    "restic": {
        "title": "restic",
        "tried": ("TRIED: restic 0.17.3, init and backup to a local repository, restore latest into a new folder, "
                  "{verify}: ROUND-TRIP OK. No cloud repository was used."),
        "steps": [
            SNAPSHOT,
            "Back up both folders into your restic repository:",
            "    restic -r <repository> backup \"{notes}\" \"{state}\" --exclude \"search.sqlite*\" --exclude \".locks\" "
            "--exclude \"*.w-tmp\" --exclude \"*.imp-tmp\" --exclude \"*.v-tmp\" --exclude \"state.sqlite-wal\" "
            "--exclude \"state.sqlite-shm\" --exclude \"{state_logs}\"",
            "restic asks for the repository password; keep it somewhere other than this machine.",
        ],
        "trap": ("restic reads the live state.sqlite too: the snapshot in backups/ is the copy to trust. "
                 + _TWO_MACHINES),
        "restore": _restore("restic -r <repository> restore latest --target <a NEW folder> (restic puts the whole "
                            "original path under it, for example <new folder>/C/Users/you/.memory)"),
    },
    "git": {
        "title": "a private git repository",
        "tried": ("TRIED (round 2): with an empty home folder and no global or system git settings "
                  "(GIT_CONFIG_GLOBAL an empty file, GIT_CONFIG_NOSYSTEM=1): git init -b main, commit, push to a "
                  "bare repository in the sandbox, clone -b main into a new folder, {verify}: ROUND-TRIP OK. No "
                  "hosted repository."),
        "steps": [
            "git keeps the NOTES folder only. Inside {notes}: git init -b main, then git add -A and git commit -m "
            "backup (the first time, git asks for your name and email: git config --global user.name and "
            "user.email set them).",
            "Make an EMPTY private repository on your git host, then git remote add origin <its address> and "
            "git push -u origin main.",
            "What git leaves out: the .gitignore {init} wrote skips versions/ (the history copies of your notes) "
            "and _atlas/sync-conflicts/, so neither is in this backup; copy them another way if you want them. "
            "The .gitattributes it wrote stores notes with Unix line ends, so a note saved with Windows line "
            "ends comes back with Unix line ends (the words are the same).",
            "The state folder ({state}) holds databases: back it up with one of the other ways, not git.",
        ],
        "trap": ("A public repository publishes your memory: keep it private. Two machines pushing the same "
                 "notes means hand merges of every note both wrote that day ({started_doc}, Backing up). "
                 + _TWO_MACHINES),
        "restore": ("Restore: git clone -b main <address> <a NEW folder>. Check it: set {mem} to it and {st} to a "
                    "new empty state folder in one shell and run {verify} (the search index is rebuilt from the "
                    "notes)."),
    },
}

#: Other names a first-timer types for a route (MN104 3.7); the unknown-name message lists them too.
ALIASES = {"drive": "usb", "usb-drive": "usb", "network-drive": "usb", "gdrive": "google-drive"}


def names() -> list[str]:
    return list(SERVICES)


def resolve(name: str) -> str | None:
    key = name.strip().lower()
    key = ALIASES.get(key, key)
    return key if key in SERVICES else None


def unknown_message(name: str) -> str:
    also = ", ".join(f"{a} = {t}" for a, t in ALIASES.items())
    return f"No steps for '{name}'. Known: {', '.join(names())} (also {also})."


def _values(notes: str, state: str, dest: str, stable: bool = False) -> dict:
    """The words a step names. `stable` (the doc): the public names, the same on every machine."""
    from functools import partial

    from atlas_plus._envnames import spelled_for_new_user as spelled
    from atlas_plus._next_step import command, doc, script
    # Steps are followed later and from other folders (a restore is checked in a NEW one): every command is
    # printed in a form that works from any folder (laptop round 7, F1).
    command, script = partial(command, anywhere=True), partial(script, anywhere=True)
    if stable:
        def command(sub: str) -> str:  # noqa: F811
            return f"`sextant {sub}`"

        def script(sub: str) -> str:  # noqa: F811
            return f"`sextant-{sub}`"

        def doc(name: str) -> str:  # noqa: F811
            return name

        def spelled(name: str) -> str:  # noqa: F811
            return "SEXTANT_" + name[len("ATLAS_"):]  # the doc's spelling; ATLAS_<NAME> is read as well
    return {
        "notes": notes, "state": state, "dest": dest,
        "state_logs": state + (chr(92) if chr(92) in state else "/") + "logs",
        "snapshot": script("db-backup snapshot"), "verify": command("verify"), "init": command("init"),
        "setup": command("setup"),
        "backup_now": script("backup now"), "backup_verify": script("backup verify"),
        "sync": script("sync"), "sync_doc": doc("HOWTO-sync.md"), "started_doc": doc("GETTING-STARTED.md"),
        "mem": spelled("ATLAS_MEMORY_ROOT"), "st": spelled("ATLAS_STATE_DIR"),
    }


def _has_both(s: dict) -> bool:
    tools = {st.split()[0] for st in s["steps"] if st.startswith("    ")}
    return {"robocopy", "rsync"} <= tools


def _sep(dest: str, tool: str) -> str:
    """The backup folder placeholder with the separators the copy program's system uses."""
    if not dest.startswith("<"):
        return dest
    return dest.replace("/", "\\") if tool == "robocopy" else dest.replace("\\", "/")


def _fill(text: str, v: dict) -> str:
    out = text
    for key, value in v.items():
        out = out.replace("{" + key + "}", value)
    return out


def snapshot_step(has_db: bool | None) -> str | None:
    """The ONE snapshot sentence (MN104 3.3). None: this install has no task database, so the step is left out."""
    if has_db is False:
        return None
    if has_db is None:  # the doc: every install
        return "Run {snapshot} so the task database has a closed copy in backups/ (skip this step when the state " \
               "folder has no state.sqlite yet)."
    return "Run {snapshot} so the task database has a closed copy in backups/."


def render(name: str, notes: str = NOTES, state: str = STATE, dest: str = "", heading: str = "",
           has_db: bool | None = None) -> str:
    """The steps of one service as plain text (heading '' for the terminal, '### ' in the doc). `has_db`: whether
    this install's state folder holds state.sqlite (None in the doc)."""
    s = SERVICES[name]
    dest = dest or s.get("dest", DEST)
    v = _values(notes, state, dest, stable=bool(heading))
    out = [f"{heading}{s['title']} (--for {name})", ""]
    if not _has_both(s) and any(st.startswith("    robocopy") for st in s["steps"]):
        v["dest"] = _sep(v["dest"], "robocopy")  # a Windows only service names a Windows folder
    if has_db is False and SNAPSHOT in s["steps"]:
        out += ["No snapshot step: this install has no task database (state.sqlite) yet.", ""]
    n = 0
    block: list[str] = []  # the copy lines of the block being printed

    def _flush() -> None:
        if any(t in ("robocopy", "rsync", "restic") for t in block):
            if "robocopy" in block:
                out.append(ROBOCOPY_EXIT)  # MN104 3.8: every route that prints robocopy says it
            out.append(_fill(LOG_RULE, v))  # MN104 3.9: one rule for the activity log, said after every copy
        block.clear()

    for step in s["steps"]:
        if step == SNAPSHOT:
            step = snapshot_step(has_db)
            if step is None:
                continue
        if step.startswith("    "):
            tool = step.split()[0]
            if not heading and tool in ("robocopy", "rsync") and _has_both(s):
                if (tool == "robocopy") != (os.name == "nt"):
                    continue  # the terminal shows this system's line; the doc shows both
            out.append(("    " if heading else "") + _fill(step, dict(v, dest=_sep(v["dest"], tool))))
            block.append(tool)
        else:
            _flush()
            n += 1
            out.append(f"{n}. {_fill(step, v)}")
    _flush()
    out += ["", "The trap: " + _fill(s["trap"], v), "", _fill(s["restore"], v) + " " + _fill(make_live(), v), "",
            _fill(s["tried"], v)]
    return "\n".join(out) + "\n"


def markdown() -> str:
    """docs/HOWTO-backup-guide.md, rendered from SERVICES with placeholders."""
    head = [
        "# Backing up Sextant",
        "",
        "Rendered from `src/atlas_plus/backup_guide.py` by `sextant backup where --markdown`: edit that file, "
        "not this one.",
        "",
        "Run `sextant backup where` first. It prints, for YOUR install, the notes folder, the state folder split "
        "into what holds data and what is rebuilt by itself, the versions folder, the client configs, their "
        "sizes, and what is safe to copy while Sextant runs. It reads and prints; it creates nothing. "
        "`sextant backup where --for <service>` prints the steps below with your real paths in place of "
        "<notes folder>, <state folder> and <backup folder>.",
        "",
        "Sextant tells, it does not do: it never runs, installs or configures another program, asks for a "
        "password or uploads anything. Each service ends with what was tried for real and what is UNVERIFIED.",
        "",
        "Settings are written `SEXTANT_<NAME>` here. The older spelling `ATLAS_<NAME>` is read as well, and the "
        "command prints whichever one your shell already uses.",
        "",
        "## Services",
        "",
    ]
    body = [render(n, heading="### ") for n in names()]
    return "\n".join(head) + "\n" + "\n".join(body)
