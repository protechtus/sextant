# Backing up Sextant

Rendered from `src/atlas_plus/backup_guide.py` by `sextant backup where --markdown`: edit that file, not this one.

Run `sextant backup where` first. It prints, for YOUR install, the notes folder, the state folder split into what holds data and what is rebuilt by itself, the versions folder, the client configs, their sizes, and what is safe to copy while Sextant runs. It reads and prints; it creates nothing. `sextant backup where --for <service>` prints the steps below with your real paths in place of <notes folder>, <state folder> and <backup folder>.

Sextant tells, it does not do: it never runs, installs or configures another program, asks for a password or uploads anything. Each service ends with what was tried for real and what is UNVERIFIED.

Settings are written `SEXTANT_<NAME>` here. The older spelling `ATLAS_<NAME>` is read as well, and the command prints whichever one your shell already uses.

## Services

### OneDrive (--for onedrive)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. Copy both folders into a folder of their own inside your OneDrive folder, here <your OneDrive folder>/Sextant-backup. The copy leaves out the write locks, the temporary files, the rebuilt search index and the live task database:
        robocopy "<notes folder>" "<your OneDrive folder>\Sextant-backup\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<your OneDrive folder>\Sextant-backup\state" /E /XD logs /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your OneDrive folder>/Sextant-backup/notes/'
        rsync -a --exclude '/logs/' --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your OneDrive folder>/Sextant-backup/state/'
robocopy ends with exit code 1 when it copied files: that is success.
Every copy here leaves out logs/, the activity log: Sextant works without it, and it can hold sensitive text (the rclone route of `sextant-backup now` leaves it out for the same reason).
3. Let OneDrive upload <your OneDrive folder>/Sextant-backup. Run the snapshot and the copy again on a schedule (Task Scheduler, cron, launchd): a copy is only as new as its last run.

The trap: A program that copies a database while Sextant writes it can keep a broken copy. So copy the folders with the copy lines above on a schedule, and never move the live state folder into a synced folder. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

UNVERIFIED: the OneDrive client itself was not run; no cloud account was used. The rsync lines (macOS) were not run. TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), then `sextant verify` on the restored copy: ROUND-TRIP OK.

### Google Drive (--for google-drive)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. Copy both folders into a folder of their own inside your Google Drive for desktop folder, here <your Google Drive for desktop folder>/Sextant-backup. The copy leaves out the write locks, the temporary files, the rebuilt search index and the live task database:
        robocopy "<notes folder>" "<your Google Drive for desktop folder>\Sextant-backup\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<your Google Drive for desktop folder>\Sextant-backup\state" /E /XD logs /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your Google Drive for desktop folder>/Sextant-backup/notes/'
        rsync -a --exclude '/logs/' --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your Google Drive for desktop folder>/Sextant-backup/state/'
robocopy ends with exit code 1 when it copied files: that is success.
Every copy here leaves out logs/, the activity log: Sextant works without it, and it can hold sensitive text (the rclone route of `sextant-backup now` leaves it out for the same reason).
3. Let Google Drive upload <your Google Drive for desktop folder>/Sextant-backup. Run the snapshot and the copy again on a schedule (Task Scheduler, cron, launchd): a copy is only as new as its last run.

The trap: A program that copies a database while Sextant writes it can keep a broken copy. So copy the folders with the copy lines above on a schedule, and never move the live state folder into a synced folder. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

UNVERIFIED: the Google Drive client itself was not run; no cloud account was used. The rsync lines were not run (no rsync on the test machine). TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), then `sextant verify` on the restored copy: ROUND-TRIP OK.

### Dropbox (--for dropbox)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. Copy both folders into a folder of their own inside your Dropbox folder, here <your Dropbox folder>/Sextant-backup. The copy leaves out the write locks, the temporary files, the rebuilt search index and the live task database:
        robocopy "<notes folder>" "<your Dropbox folder>\Sextant-backup\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<your Dropbox folder>\Sextant-backup\state" /E /XD logs /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your Dropbox folder>/Sextant-backup/notes/'
        rsync -a --exclude '/logs/' --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your Dropbox folder>/Sextant-backup/state/'
robocopy ends with exit code 1 when it copied files: that is success.
Every copy here leaves out logs/, the activity log: Sextant works without it, and it can hold sensitive text (the rclone route of `sextant-backup now` leaves it out for the same reason).
3. Let Dropbox upload <your Dropbox folder>/Sextant-backup. Run the snapshot and the copy again on a schedule (Task Scheduler, cron, launchd): a copy is only as new as its last run.

The trap: A program that copies a database while Sextant writes it can keep a broken copy. So copy the folders with the copy lines above on a schedule, and never move the live state folder into a synced folder. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

UNVERIFIED: the Dropbox client itself was not run; no cloud account was used. The rsync lines were not run (no rsync on the test machine). TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), then `sextant verify` on the restored copy: ROUND-TRIP OK.

### iCloud Drive (--for icloud)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. Copy both folders into a folder of their own inside your iCloud Drive folder, here <your iCloud Drive folder>/Sextant-backup. The copy leaves out the write locks, the temporary files, the rebuilt search index and the live task database:
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your iCloud Drive folder>/Sextant-backup/notes/'
        rsync -a --exclude '/logs/' --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your iCloud Drive folder>/Sextant-backup/state/'
Every copy here leaves out logs/, the activity log: Sextant works without it, and it can hold sensitive text (the rclone route of `sextant-backup now` leaves it out for the same reason).
3. Let iCloud Drive upload <your iCloud Drive folder>/Sextant-backup. Run the snapshot and the copy again on a schedule (Task Scheduler, cron, launchd): a copy is only as new as its last run.

The trap: A program that copies a database while Sextant writes it can keep a broken copy. So copy the folders with the copy lines above on a schedule, and never move the live state folder into a synced folder. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

UNVERIFIED: not run (no macOS on the test machine); the rsync lines were not run either.

### a USB stick or a network drive (a plain copy) (--for usb)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. Plug in the drive and copy both folders into a folder of their own on it, here <your drive>/Sextant-backup:
        robocopy "<notes folder>" "<your drive>\Sextant-backup\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<your drive>\Sextant-backup\state" /E /XD logs /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your drive>/Sextant-backup/notes/'
        rsync -a --exclude '/logs/' --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your drive>/Sextant-backup/state/'
robocopy ends with exit code 1 when it copied files: that is success.
Every copy here leaves out logs/, the activity log: Sextant works without it, and it can hold sensitive text (the rclone route of `sextant-backup now` leaves it out for the same reason).
3. Run the snapshot and the copy again whenever you want a newer backup. Optional on Windows: add <your drive>/Sextant-backup to File History (--for file-history) to keep older versions of it.

The trap: A program that copies a database while Sextant writes it can keep a broken copy. So copy the folders with the copy lines above on a schedule, and never move the live state folder into a synced folder. A drive that stays plugged in dies with the machine in a fire or a theft: keep one copy somewhere else.

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

TRIED (Windows): the robocopy lines into a local folder standing in for the drive, restore, check, put back in use (way a), then a search with the default settings found the fact. The rsync lines were not run (no rsync on the test machine).

### Syncthing (--for syncthing)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. Copy <notes folder> and <state folder> into a folder of their own (the copy lines under --for usb), here <backup folder>.
3. In Syncthing, add <backup folder> as a folder and share it with your backup device. Mark it Send Only on this machine and Receive Only on the backup device.
4. Add these lines to the folder's ignore patterns (.stignore): _atlas/.locks, *.w-tmp, *.imp-tmp, *.v-tmp, search.sqlite*, state.sqlite-wal, state.sqlite-shm, /state/logs.

The trap: Syncthing between two machines that both run Sextant on one folder is the two writers trap. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

UNVERIFIED: Syncthing is not installed on the test machine and none was installed.

### Windows File History (a USB or network drive) (--for file-history)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. File History saves Libraries, the Desktop and the folders you add. Copy both folders into a folder you add to File History, here <a folder you add to File History>\Sextant-backup:
        robocopy "<notes folder>" "<a folder you add to File History>\Sextant-backup\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<a folder you add to File History>\Sextant-backup\state" /E /XD logs /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
robocopy ends with exit code 1 when it copied files: that is success.
Every copy here leaves out logs/, the activity log: Sextant works without it, and it can hold sensitive text (the rclone route of `sextant-backup now` leaves it out for the same reason).
3. Settings, Update and Security, Backup, More options: Add a folder: <a folder you add to File History>\Sextant-backup. Pick the drive under Back up using File History. No File History? Use --for usb.

The trap: A program that copies a database while Sextant writes it can keep a broken copy: File History copies a file at whatever moment it runs, and it skips a file another program holds open. So let it back up the copy, never the live state folder.

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

UNVERIFIED: File History was not switched on (it is a system setting). TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), then `sextant verify` on the restored copy: ROUND-TRIP OK.

### macOS Time Machine (a USB or network drive) (--for time-machine)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. Time Machine backs up your whole home folder, so <notes folder> and <state folder> are in it when they live under your home folder. Run the snapshot before the hourly backup (a launchd job).
3. Optional: System Settings, General, Time Machine, Options: exclude <state folder>/search.sqlite (rebuilt) and <state folder>/logs.

The trap: A program that copies a database while Sextant writes it can keep a broken copy. The snapshot in backups/ is the copy to trust.

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

UNVERIFIED: not run (no macOS on the test machine).

### rclone (--for rclone)

1. `sextant-backup now` does this for you once a remote is set: see `sextant-backup verify`. By hand:
2. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
        rclone sync "<notes folder>" <remote>:sextant/notes --exclude "_atlas/.locks/**" --exclude "*.w-tmp" --exclude "*.imp-tmp" --exclude "*.v-tmp"
        rclone sync "<state folder>" <remote>:sextant/state --exclude "search.sqlite*" --exclude "state.sqlite" --exclude "state.sqlite-wal" --exclude "state.sqlite-shm" --exclude "logs/**"
3. For a cloud remote, wrap it in a crypt remote first (https://rclone.org/crypt/).

The trap: rclone sync deletes on the remote what is gone here: point it at a folder used only for this. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: rclone copy <remote>:sextant/notes and <remote>:sextant/state into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

TRIED: rclone v1.73.5, sync to a local folder, rclone check (0 differences), rclone copy back into a new folder, `sextant verify`: ROUND-TRIP OK. A cloud remote was not used. `sextant-backup now` itself was not run against a remote.

### restic (--for restic)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip this step when the state folder has no state.sqlite yet).
2. Back up both folders into your restic repository:
        restic -r <repository> backup "<notes folder>" "<state folder>" --exclude "search.sqlite*" --exclude ".locks" --exclude "*.w-tmp" --exclude "*.imp-tmp" --exclude "*.v-tmp" --exclude "state.sqlite-wal" --exclude "state.sqlite-shm" --exclude "<state folder>/logs"
Every copy here leaves out logs/, the activity log: Sextant works without it, and it can hold sensitive text (the rclone route of `sextant-backup now` leaves it out for the same reason).
3. restic asks for the repository password; keep it somewhere other than this machine.

The trap: restic reads the live state.sqlite too: the snapshot in backups/ is the copy to trust. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: restic -r <repository> restore latest --target <a NEW folder> (restic puts the whole original path under it, for example <new folder>/C/Users/you/.memory), never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Check it: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to the restored folders in one shell and run `sextant verify`. Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

TRIED: restic 0.17.3, init and backup to a local repository, restore latest into a new folder, `sextant verify`: ROUND-TRIP OK. No cloud repository was used.

### a private git repository (--for git)

1. git keeps the NOTES folder only. Inside <notes folder>: git init -b main, then git add -A and git commit -m backup (the first time, git asks for your name and email: git config --global user.name and user.email set them).
2. Make an EMPTY private repository on your git host, then git remote add origin <its address> and git push -u origin main.
3. What git leaves out: the .gitignore `sextant init` wrote skips versions/ (the history copies of your notes) and _atlas/sync-conflicts/, so neither is in this backup; copy them another way if you want them. The .gitattributes it wrote stores notes with Unix line ends, so a note saved with Windows line ends comes back with Unix line ends (the words are the same).
4. The state folder (<state folder>) holds databases: back it up with one of the other ways, not git.

The trap: A public repository publishes your memory: keep it private. Two machines pushing the same notes means hand merges of every note both wrote that day (GETTING-STARTED.md, Backing up). Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: git clone -b main <address> <a NEW folder>. Check it: set SEXTANT_MEMORY_ROOT to it and SEXTANT_STATE_DIR to a new empty state folder in one shell and run `sextant verify` (the search index is rebuilt from the notes). Put it back in use, one of two ways. (a) The folders this install uses (<notes folder> and <state folder>) are gone or empty: copy the checked notes into <notes folder> and the checked state into <state folder>, close that check shell, and run `sextant verify` in a new one. (b) You keep the restored folders where they are: set SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR to them where your assistant and hooks read settings, then run `sextant setup` and use the line it prints.

TRIED (round 2): with an empty home folder and no global or system git settings (GIT_CONFIG_GLOBAL an empty file, GIT_CONFIG_NOSYSTEM=1): git init -b main, commit, push to a bare repository in the sandbox, clone -b main into a new folder, `sextant verify`: ROUND-TRIP OK. No hosted repository.
