# Backing up Sextant

Rendered from `src/atlas_plus/backup_guide.py` by `sextant backup where --markdown`: edit that file, not this one.

Run `sextant backup where` first. It prints, for YOUR install, the notes folder, the state folder split into what holds data and what is rebuilt by itself, the versions folder, the client configs, their sizes, and what is safe to copy while Sextant runs. It reads and prints; it creates nothing. `sextant backup where --for <service>` prints the steps below with your real paths in place of <notes folder>, <state folder> and <backup folder>.

Sextant tells, it does not do: it never runs, installs or configures another program, asks for a password or uploads anything. Each service ends with what was tried for real and what is UNVERIFIED.

## Services

### OneDrive (--for onedrive)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip it when the state folder has no state.sqlite).
2. Copy both folders into a folder of their own inside your OneDrive folder, here <your OneDrive folder>/Sextant-backup. The copy leaves out the write locks, the temporary files, the rebuilt search index and the live task database:
        robocopy "<notes folder>" "<your OneDrive folder>\Sextant-backup\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<your OneDrive folder>\Sextant-backup\state" /E /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your OneDrive folder>/Sextant-backup/notes/'
        rsync -a --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your OneDrive folder>/Sextant-backup/state/'
3. robocopy ends with exit code 1 when it copied files: that is success. Let OneDrive upload <your OneDrive folder>/Sextant-backup. Run the snapshot and the copy again on a schedule (Task Scheduler, cron, launchd): a copy is only as new as its last run.

The trap: A sync client that copies a database while Sextant writes it can keep a broken copy. So copy the folders into the synced folder on a schedule (the copy in step 2), and never move the live state folder into it. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

UNVERIFIED: the OneDrive client itself was not run; no cloud account was used. The rsync lines (macOS) were not run. TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), then `sextant verify` on the restored copy: ROUND-TRIP OK.

### Google Drive (--for google-drive)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip it when the state folder has no state.sqlite).
2. Copy both folders into a folder of their own inside your Google Drive for desktop folder, here <your Google Drive for desktop folder>/Sextant-backup. The copy leaves out the write locks, the temporary files, the rebuilt search index and the live task database:
        robocopy "<notes folder>" "<your Google Drive for desktop folder>\Sextant-backup\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<your Google Drive for desktop folder>\Sextant-backup\state" /E /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your Google Drive for desktop folder>/Sextant-backup/notes/'
        rsync -a --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your Google Drive for desktop folder>/Sextant-backup/state/'
3. robocopy ends with exit code 1 when it copied files: that is success. Let Google Drive upload <your Google Drive for desktop folder>/Sextant-backup. Run the snapshot and the copy again on a schedule (Task Scheduler, cron, launchd): a copy is only as new as its last run.

The trap: A sync client that copies a database while Sextant writes it can keep a broken copy. So copy the folders into the synced folder on a schedule (the copy in step 2), and never move the live state folder into it. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

UNVERIFIED: the Google Drive client itself was not run; no cloud account was used. The rsync lines were not run (no rsync on the test machine). TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), then `sextant verify` on the restored copy: ROUND-TRIP OK.

### Dropbox (--for dropbox)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip it when the state folder has no state.sqlite).
2. Copy both folders into a folder of their own inside your Dropbox folder, here <your Dropbox folder>/Sextant-backup. The copy leaves out the write locks, the temporary files, the rebuilt search index and the live task database:
        robocopy "<notes folder>" "<your Dropbox folder>\Sextant-backup\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<your Dropbox folder>\Sextant-backup\state" /E /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your Dropbox folder>/Sextant-backup/notes/'
        rsync -a --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your Dropbox folder>/Sextant-backup/state/'
3. robocopy ends with exit code 1 when it copied files: that is success. Let Dropbox upload <your Dropbox folder>/Sextant-backup. Run the snapshot and the copy again on a schedule (Task Scheduler, cron, launchd): a copy is only as new as its last run.

The trap: A sync client that copies a database while Sextant writes it can keep a broken copy. So copy the folders into the synced folder on a schedule (the copy in step 2), and never move the live state folder into it. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

UNVERIFIED: the Dropbox client itself was not run; no cloud account was used. The rsync lines were not run (no rsync on the test machine). TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), then `sextant verify` on the restored copy: ROUND-TRIP OK.

### iCloud Drive (--for icloud)

1. Run `sextant-db-backup snapshot` so the task database has a closed copy in backups/ (skip it when the state folder has no state.sqlite).
2. Copy both folders into a folder of their own inside your iCloud Drive folder, here <your iCloud Drive folder>/Sextant-backup. The copy leaves out the write locks, the temporary files, the rebuilt search index and the live task database:
        rsync -a --exclude '_atlas/.locks/' --exclude '*.w-tmp' --exclude '*.imp-tmp' --exclude '*.v-tmp' '<notes folder>/' '<your iCloud Drive folder>/Sextant-backup/notes/'
        rsync -a --exclude 'search.sqlite*' --exclude 'state.sqlite' --exclude 'state.sqlite-wal' --exclude 'state.sqlite-shm' '<state folder>/' '<your iCloud Drive folder>/Sextant-backup/state/'
3. Let iCloud Drive upload <your iCloud Drive folder>/Sextant-backup. Run the snapshot and the copy again on a schedule (Task Scheduler, cron, launchd): a copy is only as new as its last run.

The trap: A sync client that copies a database while Sextant writes it can keep a broken copy. So copy the folders into the synced folder on a schedule (the copy in step 2), and never move the live state folder into it. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

UNVERIFIED: not run (no macOS on the test machine); the rsync lines were not run either.

### Syncthing (--for syncthing)

1. Run `sextant-db-backup snapshot`, then copy <notes folder> and <state folder> into a folder of their own (the copy lines under onedrive or icloud), here <backup folder>.
2. In Syncthing, add <backup folder> as a folder and share it with your backup device. Mark it Send Only on this machine and Receive Only on the backup device.
3. Add these lines to the folder's ignore patterns (.stignore): _atlas/.locks, *.w-tmp, *.imp-tmp, *.v-tmp, search.sqlite*, state.sqlite-wal, state.sqlite-shm.

The trap: Syncthing between two machines that both run Sextant on one folder is the two writers trap. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

UNVERIFIED: Syncthing is not installed on the test machine and none was installed.

### Windows File History (a USB or network drive) (--for file-history)

1. File History saves Libraries, the Desktop and the folders you add. Run `sextant-db-backup snapshot`, then copy both folders into a folder you add to File History, here <backup folder>:
        robocopy "<notes folder>" "<backup folder>\notes" /E /XD .locks /XF *.w-tmp *.imp-tmp *.v-tmp
        robocopy "<state folder>" "<backup folder>\state" /E /XF search.sqlite* state.sqlite state.sqlite-wal state.sqlite-shm
2. Settings, Update and Security, Backup, More options: Add a folder: <backup folder>. Pick the drive under Back up using File History.

The trap: A sync client that copies a database while Sextant writes it can keep a broken copy. So copy the folders into the synced folder on a schedule (the copy in step 2), and never move the live state folder into it. File History copies a file at whatever moment it runs, and it skips a file another program holds open.

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

UNVERIFIED: File History was not switched on (it is a system setting). TRIED (Windows): the robocopy lines into a local folder standing in for the synced folder, with a database held open by a writer: snapshot, copy, restore from the snapshot (the row came back), then `sextant verify` on the restored copy: ROUND-TRIP OK.

### macOS Time Machine (a USB or network drive) (--for time-machine)

1. Time Machine backs up your whole home folder, so <notes folder> and <state folder> are in it when they live under your home folder.
2. Run `sextant-db-backup snapshot` before the hourly backup (a launchd job), so the task database has a closed copy.
3. Optional: System Settings, General, Time Machine, Options: exclude <state folder>/search.sqlite (rebuilt).

The trap: A sync client that copies a database while Sextant writes it can keep a broken copy. The snapshot in backups/ is the copy to trust.

Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

UNVERIFIED: not run (no macOS on the test machine).

### rclone (--for rclone)

1. `sextant-backup now` does this for you once a remote is set: see `sextant-backup verify`. By hand:
2. Run `sextant-db-backup snapshot`.
        rclone sync "<notes folder>" <remote>:sextant/notes --exclude "_atlas/.locks/**" --exclude "*.w-tmp" --exclude "*.imp-tmp" --exclude "*.v-tmp"
        rclone sync "<state folder>" <remote>:sextant/state --exclude "search.sqlite*" --exclude "state.sqlite" --exclude "state.sqlite-wal" --exclude "state.sqlite-shm" --exclude "logs/**"
3. For a cloud remote, wrap it in a crypt remote first (https://rclone.org/crypt/).

The trap: rclone sync deletes on the remote what is gone here: point it at a folder used only for this. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: rclone copy <remote>:sextant/notes and <remote>:sextant/state into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

TRIED: rclone v1.73.5, sync to a local folder, rclone check (0 differences), rclone copy back into a new folder, `sextant verify`: ROUND-TRIP OK. A cloud remote was not used. `sextant-backup now` itself was not run against a remote.

### restic (--for restic)

1. Run `sextant-db-backup snapshot`.
        restic -r <repository> backup "<notes folder>" "<state folder>" --exclude "search.sqlite*" --exclude ".locks" --exclude "*.w-tmp" --exclude "*.imp-tmp" --exclude "*.v-tmp" --exclude "state.sqlite-wal" --exclude "state.sqlite-shm"
2. restic asks for the repository password; keep it somewhere other than this machine.

The trap: restic reads the live state.sqlite too: the snapshot in backups/ is the copy to trust, so run `sextant-db-backup snapshot` first. Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: restic -r <repository> restore latest --target <new folder>. restic puts the whole original path under the target (for example <new folder>/C/Users/you/.memory). Restore: copy notes and state from the backup into a NEW folder, never over the live one. When state.sqlite is missing there, copy the newest backups/state_<time>.sqlite to state.sqlite. Then set ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR to the restored folders and run `sextant verify`.

TRIED: restic 0.17.3, init and backup to a local repository, restore latest into a new folder, `sextant verify`: ROUND-TRIP OK. No cloud repository was used.

### a private git repository (--for git)

1. git keeps the NOTES folder only. Inside <notes folder>: git init, then git add -A and git commit. `sextant init` wrote a .gitignore there that leaves out versions/, the locks, the index and the temporary files.
2. Make an EMPTY private repository on your git host, then git remote add origin <its address> and git push -u origin main.
3. The state folder (<state folder>) holds databases: back it up with one of the other ways, not git.

The trap: A public repository publishes your memory: keep it private. Two machines pushing the same notes means hand merges of every note both wrote that day (GETTING-STARTED.md, Backing up). Two machines writing one synced folder fight: each one's index and databases overwrite the other's, and notes come back as conflicted copies. For two machines use `sextant-sync`: one machine is the hub, the other sends and receives notes one write at a time, and a clash is kept as a conflict note instead of a lost write (see HOWTO-sync.md).

Restore: git clone -b main <address> <new folder>, set ATLAS_MEMORY_ROOT to it and ATLAS_STATE_DIR to a new state folder, then run `sextant verify`: the search index is rebuilt from the notes.

TRIED: git init in a copy of the notes folder, commit, push to a bare repository in the sandbox, clone -b main into a new folder, `sextant verify`: ROUND-TRIP OK. No hosted repository.
