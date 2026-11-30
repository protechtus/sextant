"""Steps per backup or sync service for `sextant backup where --for <service>` (SEX-072, AG151).

ONE source: the command prints these steps with this install's real paths, and docs/HOWTO-backup-guide.md is rendered
from the same text with placeholders (`sextant backup where --markdown`; tests/test_ag151.py fails when the doc
drifts). Sextant tells, it does not do: nothing here runs, installs or configures another program, asks for a
credential or uploads anything. Each service says what was tried for real and what is UNVERIFIED.
"""

from __future__ import annotations

import os

NOTES = "<notes folder>"
STATE = "<state folder>"
DEST = "<backup folder>"

_TWO_MACHINES = ("Two machines writing one synced folder fight: each one's index and databases overwrite the "
                 "other's, and notes come back as conflicted copies. For two machines use {sync}: one machine "
                 "is the hub, the other sends and receives notes one write at a time, and a clash is kept as a "
                 "conflict note instead of a lost write (see {sync_doc}).")
_LIVE_DB = ("A sync client that copies a database while Sextant writes it can keep a broken copy. So copy "
            "the folders into the synced folder on a schedule (the copy in step 2), and never move the live "
            "state folder into it.")

_COPY_WIN = ['robocopy "{notes}" "{dest}\\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp',
             'robocopy "{state}" "{dest}\\state" /E /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm']
_COPY_NIX = ["rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' "
             "'{notes}/' '{dest}/notes/'",
             "rsync -a --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' "
             "--exclude 'state.sqlite-shm' '{state}/' '{dest}/state/'"]

_RESTORE = ("Restore: copy notes and state from the backup into a NEW folder, never over the live one. When "
            "state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then "
            "set {mem} and {st} to the restored folders and run {verify}.")


def _cloud(name: str, folder: str, copy: list[str], tried: str) -> dict:
    return {
        "title": name,
        "dest": f"<{folder}>/Sextant-backup",
        "tried": tried,
        "steps": [
            "Run {snapshot} so the task database has a closed copy in backups/ (skip it when the state "
            "folder has no state.sqlite).",
            f"Copy both folders into a folder of their own inside {folder}, here {{dest}}. The copy leaves out "
            "the write locks, the temporary files, the rebuilt search index and the live task database:",
            *["    " + c for c in copy],
            ("robocopy ends with exit code 1 when it copied files: that is success. " if copy[0].startswith("robocopy")
             else "") + f"Let {name} upload {{dest}}. Run the snapshot and the copy again on a schedule (Task Scheduler, "
            "cron, launchd): a copy is only as new as its last run.",
        ],
        "trap": _LIVE_DB + " " + _TWO_MACHINES,
        "restore": _RESTORE,
    }


_WIN_TRIED = ("TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a "
              "database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), "
              "then {verify} on the restored copy: ROUND-TRIP OK.")
_UNTRIED_CLIENT = "UNVERIFIED: the {name} client itself was not run; no cloud account was used. "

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
    "syncthing": {
        "title": "Syncthing",
        "tried": "UNVERIFIED: Syncthing is not installed on the test machine and none was installed.",
        "steps": [
            "Run {snapshot}, then copy {notes} and {state} into a folder of their own (the copy lines under "
            "onedrive or icloud), here {dest}.",
            "In Syncthing, add {dest} as a folder and share it with your backup device. Mark it Send Only on "
            "this machine and Receive Only on the backup device.",
            "Add these lines to the folder's ignore patterns (.stignore): _atlas/.locks, *.w-tmp, *.imp-tmp, "
            "*.v-tmp, search.sqlite*, state.sqlite-wal, state.sqlite-shm.",
        ],
        "trap": ("Syncthing between two machines that both run Sextant on one folder is the two writers "
                 "trap. " + _TWO_MACHINES),
        "restore": _RESTORE,
    },
    "file-history": {
        "title": "Windows File History (a USB or network drive)",
        "tried": "UNVERIFIED: File History was not switched on (it is a system setting). " + _WIN_TRIED,
        "steps": [
            "File History saves Libraries, the Desktop and the folders you add. Run {snapshot}, then copy both "
            "folders into a folder you add to File History, here {dest}:",
            *["    " + c for c in _COPY_WIN],
            "Settings, Update and Security, Backup, More options: Add a folder: {dest}. Pick the drive under "
            "Back up using File History.",
        ],
        "trap": _LIVE_DB + " File History copies a file at whatever moment it runs, and it skips a file "
                "another program holds open.",
        "restore": _RESTORE,
    },
    "time-machine": {
        "title": "macOS Time Machine (a USB or network drive)",
        "tried": "UNVERIFIED: not run (no macOS on the test machine).",
        "steps": [
            "Time Machine backs up your whole home folder, so {notes} and {state} are in it when they live "
            "under your home folder.",
            "Run {snapshot} before the hourly backup (a launchd job), so the task database has a closed copy.",
            "Optional: System Settings, General, Time Machine, Options: exclude {state}/search.sqlite (rebuilt).",
        ],
        "trap": _LIVE_DB.split(" So ")[0] + " The snapshot in backups/ is the copy to trust.",
        "restore": _RESTORE,
    },
    "rclone": {
        "title": "rclone",
        "tried": ("TRIED: rclone v1.73.5, sync to a local folder, rclone check (0 differences), rclone copy back "
                  "into a new folder, {verify}: ROUND-TRIP OK. A cloud remote was not used. {backup_now} itself "
                  "was not run against a remote."),
        "steps": [
            "{backup_now} does this for you once a remote is set: see {backup_verify}. By hand:",
            "Run {snapshot}.",
            "    rclone sync \"{notes}\" <remote>:sextant/notes --exclude \"_atlas/.locks/**\" --exclude \"*.w-tmp\" "
            "--exclude \"*.imp-tmp\" --exclude \"*.v-tmp\"",
            "    rclone sync \"{state}\" <remote>:sextant/state --exclude \"search.sqlite*\" --exclude \"state.sqlite\" "
            "--exclude \"state.sqlite-wal\" --exclude \"state.sqlite-shm\" --exclude \"logs/**\"",
            "For a cloud remote, wrap it in a crypt remote first (https://rclone.org/crypt/).",
        ],
        "trap": ("rclone sync deletes on the remote what is gone here: point it at a folder used only for this. "
                 + _TWO_MACHINES),
        "restore": _RESTORE.replace("copy notes and state from the backup", "rclone copy <remote>:sextant/notes "
                                    "and <remote>:sextant/state"),
    },
    "restic": {
        "title": "restic",
        "tried": ("TRIED: restic 0.17.3, init and backup to a local repository, restore latest into a new folder, "
                  "{verify}: ROUND-TRIP OK. No cloud repository was used."),
        "steps": [
            "Run {snapshot}.",
            "    restic -r <repository> backup \"{notes}\" \"{state}\" --exclude \"search.sqlite*\" --exclude \".locks\" "
            "--exclude \"*.w-tmp\" --exclude \"*.imp-tmp\" --exclude \"*.v-tmp\" --exclude \"state.sqlite-wal\" "
            "--exclude \"state.sqlite-shm\"",
            "restic asks for the repository password; keep it somewhere other than this machine.",
        ],
        "trap": ("restic reads the live state.sqlite too: the snapshot in backups/ is the copy to trust, so run "
                 "{snapshot} first. " + _TWO_MACHINES),
        "restore": ("Restore: restic -r <repository> restore latest --target <new folder>. restic puts the whole "
                    "original path under the target (for example <new folder>/C/Users/you/.memory). " + _RESTORE),
    },
    "git": {
        "title": "a private git repository",
        "tried": ("TRIED: git init in a copy of the notes folder, commit, push to a bare repository in the "
                  "sandbox, clone -b main into a new folder, {verify}: ROUND-TRIP OK. No hosted repository."),
        "steps": [
            "git keeps the NOTES folder only. Inside {notes}: git init, then git add -A and git commit. "
            "{init} wrote a .gitignore there that leaves out versions/, the locks, the index and the temporary "
            "files.",
            "Make an EMPTY private repository on your git host, then git remote add origin <its address> and "
            "git push -u origin main.",
            "The state folder ({state}) holds databases: back it up with one of the other ways, not git.",
        ],
        "trap": ("A public repository publishes your memory: keep it private. Two machines pushing the same "
                 "notes means hand merges of every note both wrote that day (" + "{started_doc}" + ", Backing "
                 "up). " + _TWO_MACHINES),
        "restore": ("Restore: git clone -b main <address> <new folder>, set {mem} to it and {st} to a new state "
                    "folder, then run {verify}: the search index is rebuilt from the notes."),
    },
}


def names() -> list[str]:
    return list(SERVICES)


def _values(notes: str, state: str, dest: str, stable: bool = False) -> dict:
    """The words a step names. `stable` (the doc): the public names, the same on every machine."""
    from atlas_plus._envnames import spelled
    from atlas_plus._next_step import command, doc, script
    if stable:
        def command(sub: str) -> str:  # noqa: F811
            return f"`sextant {sub}`"

        def script(sub: str) -> str:  # noqa: F811
            return f"`sextant-{sub}`"

        def doc(name: str) -> str:  # noqa: F811
            return name

        def spelled(name: str) -> str:  # noqa: F811
            return name
    return {
        "notes": notes, "state": state, "dest": dest,
        "snapshot": script("db-backup snapshot"), "verify": command("verify"), "init": command("init"),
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


def render(name: str, notes: str = NOTES, state: str = STATE, dest: str = "", heading: str = "") -> str:
    """The steps of one service as plain text (heading '' for the terminal, '### ' in the doc)."""
    s = SERVICES[name]
    dest = dest or s.get("dest", DEST)
    v = _values(notes, state, dest, stable=bool(heading))
    out = [f"{heading}{s['title']} (--for {name})", ""]
    if not _has_both(s) and any(st.startswith("    robocopy") for st in s["steps"]):
        v["dest"] = _sep(v["dest"], "robocopy")  # a Windows only service names a Windows folder
    n = 0
    for step in s["steps"]:
        if step.startswith("    "):
            tool = step.split()[0]
            if not heading and tool in ("robocopy", "rsync") and _has_both(s):
                if (tool == "robocopy") != (os.name == "nt"):
                    continue  # the terminal shows this system's line; the doc shows both
            line = _fill(step, dict(v, dest=_sep(v["dest"], tool)))
            out.append(("    " if heading else "") + line)
        else:
            n += 1
            out.append(f"{n}. {_fill(step, v)}")
    out += ["", "The trap: " + _fill(s["trap"], v), "", _fill(s["restore"], v), "", _fill(s["tried"], v)]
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
        "## Services",
        "",
    ]
    body = [render(n, heading="### ") for n in names()]
    return "\n".join(head) + "\n" + "\n".join(body)
