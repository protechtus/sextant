"""AG151 (SEX-072): `sextant backup where` prints every place this install keeps the user's things, and the steps
per backup or sync service. It reads and prints; it creates nothing; it never prints a client config's content.

Every test runs the real command (the backup app the `sextant backup` umbrella passes through to) in-process."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner


def _isolate(monkeypatch, tmp_path: Path) -> Path:
    """A home, a working folder and client config folders inside tmp_path; no setting of the runner leaks in."""
    for name in list(os.environ):
        if name.startswith(("ATLAS_", "SEXTANT_")):
            monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    for var in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(var, str(home))
    for var in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / "cfg" / var.lower()))
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "ws"))
    monkeypatch.chdir(tmp_path)
    return home


def _where(*args: str):
    from atlas_plus.backup import app
    res = CliRunner().invoke(app, ["where", *args])
    return res


def _listing(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def _corpus(root: Path) -> Path:
    (root / "projects").mkdir(parents=True)
    (root / "projects" / "a.md").write_bytes(b"x" * 1000)
    (root / "identity").mkdir()
    (root / "identity" / "user.md").write_bytes(b"y" * 24)
    return root


@pytest.mark.parametrize("prefix", ["ATLAS_", "SEXTANT_"])
def test_relocated_notes_and_state_in_both_spellings(monkeypatch, tmp_path, prefix):
    _isolate(monkeypatch, tmp_path)
    notes = _corpus(tmp_path / "elsewhere" / "my notes")
    state = tmp_path / "elsewhere" / "my state"
    state.mkdir(parents=True)
    monkeypatch.setenv(prefix + "MEMORY_ROOT", str(notes))
    monkeypatch.setenv(prefix + "STATE_DIR", str(state))
    res = _where()
    assert res.exit_code == 0, res.output
    assert f"Notes folder: {notes}" in res.output
    assert f"State folder: {state}" in res.output
    assert f"set by {prefix}MEMORY_ROOT" in res.output
    assert f"set by {prefix}STATE_DIR" in res.output
    other = "SEXTANT_" if prefix == "ATLAS_" else "ATLAS_"
    assert f"set by {other}" not in res.output


def test_missing_state_folder_is_said_and_not_created(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    notes = _corpus(tmp_path / "ws" / ".memory")
    state = tmp_path / "ws" / ".atlas"
    res = _where()
    assert res.exit_code == 0, res.output
    block = res.output.split("State folder:", 1)[1]
    assert "does not exist yet" in block.split("\n\n", 1)[0]
    assert not state.exists()
    data = json.loads(_where("--json").output)
    assert data["state_exists"] is False and not state.exists()
    assert notes.exists()


def test_sizes_match_files_of_known_size(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    state = tmp_path / "ws" / ".atlas"
    (state / "logs").mkdir(parents=True)
    (state / "logs" / "activity.ndjson").write_bytes(b"z" * 2048)
    data = json.loads(_where("--json").output)
    rows = {p["kind"]: p for p in data["places"]}
    assert (rows["notes"]["files"], rows["notes"]["bytes"]) == (2, 1024)
    assert rows["notes"]["size_complete"] is True
    logs = [e for e in rows["state"]["entries"] if e["name"] == "logs"][0]
    assert (logs["files"], logs["bytes"], logs["loses"]) == (1, 2048, "log")
    assert "1.0 KB" in _where().output


def test_time_cap_says_when_it_stopped_early(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    res = _where("--max-seconds", "-1")
    assert res.exit_code == 0, res.output
    assert "stopped counting at the time limit" in res.output
    data = json.loads(_where("--json", "--max-seconds", "-1").output)
    assert data["places"][0]["size_complete"] is False


def test_json_carries_the_same_paths_as_the_text(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    (tmp_path / "ws" / ".atlas").mkdir()
    text = _where().output
    data = json.loads(_where("--json").output)
    for row in data["places"]:
        assert row["path"] in text
    assert data["complete_backup"] in text
    assert all(line in text for line in data["restore_check"])


def test_state_split_and_the_printed_snapshot_command_works(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    state = tmp_path / "ws" / ".atlas"
    state.mkdir()
    (state / "search.sqlite").write_bytes(b"")
    (state / "sync").mkdir()
    (state / "sync" / "devices.json").write_text("{}", encoding="utf-8")
    con = sqlite3.connect(str(state / "state.sqlite"))
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE t (x)")
    con.execute("INSERT INTO t VALUES (1)")
    con.commit()
    con.close()
    data = json.loads(_where("--json").output)
    kinds = {e["name"]: e for e in [p for p in data["places"] if p["kind"] == "state"][0]["entries"]}
    assert kinds["search.sqlite"]["loses"] == "time"
    assert kinds["sync"]["loses"] == "data" and kinds["state.sqlite"]["loses"] == "data"
    assert kinds["state.sqlite"]["safe_while_running"] is False
    assert "search.sqlite" in data["rebuilt_in_state"] and "sync" not in data["rebuilt_in_state"]
    text = _where().output
    m = re.search(r"`([^`]*db-backup(?:\.exe)?\"?) (snapshot)`", text)
    assert m, text
    # the printed command, run as a new process the way a user's shell would (the db_backup module freezes its
    # default paths at import, so in-process would test the wrong folder)
    from atlas_plus._proc import run_bounded
    env = dict(os.environ, ATLAS_STATE_DIR=str(state), PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    r = run_bounded([sys.executable, "-m", "atlas_plus.db_backup.cli", m.group(2)], timeout=120,
                    max_bytes=1 << 20, env=env)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert list((state / "backups").glob("state_*.sqlite"))


def test_nothing_is_created(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    (tmp_path / "ws" / ".atlas" / "logs").mkdir(parents=True)
    (tmp_path / "ws" / ".atlas" / "search.sqlite").write_bytes(b"")
    before = _listing(tmp_path)
    assert _where().exit_code == 0
    assert _where("--json").exit_code == 0
    assert _listing(tmp_path) == before


def test_client_config_path_shown_never_its_content(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    cfg_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
    cfg_dir.mkdir(parents=True)
    token = "sk-" + "ant-" + "api03-" + "Q7x9" * 8
    marker = str(Path(sys.prefix).resolve())
    (cfg_dir / "settings.json").write_text(json.dumps({"env": {"KEY": token}, "command": marker,
                                                       "note": "PLANTED-CONTENT-LINE"}), encoding="utf-8")
    for args in ((), ("--json",)):
        out = _where(*args).output
        assert str(cfg_dir / "settings.json") in out.replace("\\\\", "\\")
        assert token not in out and "Q7x9Q7x9" not in out and "PLANTED-CONTENT-LINE" not in out
    data = json.loads(_where("--json").output)
    assert data["client_configs"] == [{"path": str(cfg_dir / "settings.json"), "names_this_install": True}]


# --- item 2: steps per service, one source for the command and the doc ---

def test_every_service_prints_this_installs_paths(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    notes = _corpus(tmp_path / "n o t e s")
    state = tmp_path / "s t a t e"
    state.mkdir()
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(notes))
    monkeypatch.setenv("ATLAS_STATE_DIR", str(state))
    from atlas_plus import backup_guide
    assert len(backup_guide.names()) == 11
    for name in backup_guide.names():
        res = _where("--for", name)
        assert res.exit_code == 0, (name, res.output)
        assert str(notes) in res.output and str(state) in res.output, name
        assert "<notes folder>" not in res.output and "<state folder>" not in res.output, name
        assert "The trap:" in res.output and ("TRIED" in res.output or "UNVERIFIED" in res.output), name
        assert res.output.isascii(), name


def test_unknown_service_lists_the_known_ones_and_fails(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    from atlas_plus import backup_guide
    res = _where("--for", "carbonite")
    assert res.exit_code != 0
    assert all(n in res.output for n in backup_guide.names())


def test_the_printed_service_hint_does_what_it_says(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    text = _where().output
    m = re.search(r"`[^`]*backup where (--for) (onedrive)`", text)
    assert m, text
    res = _where(m.group(1), m.group(2))  # pasted as printed
    assert res.exit_code == 0 and "OneDrive" in res.output
    res = _where(m.group(1), "rclone")
    assert res.exit_code == 0 and "rclone" in res.output


def test_it_tells_and_never_runs_another_program(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    import subprocess

    def _refuse(*a, **k):
        raise AssertionError(f"a child process was started: {a!r}")
    for fn in ("run", "Popen", "call", "check_output"):
        monkeypatch.setattr(subprocess, fn, _refuse)
    monkeypatch.setattr(os, "system", _refuse)
    from atlas_plus import backup_guide
    assert _where().exit_code == 0 and _where("--json").exit_code == 0
    for name in backup_guide.names():
        assert _where("--for", name).exit_code == 0


def test_the_doc_is_rendered_from_the_same_source():
    from atlas_plus import backup_guide
    doc = Path(__file__).resolve().parents[1] / "docs" / "HOWTO-backup-guide.md"
    assert doc.read_text(encoding="utf-8").replace("\r\n", "\n") == backup_guide.markdown(), (
        "docs/HOWTO-backup-guide.md drifted: regenerate it with `sextant backup where --markdown`")
    for name in backup_guide.names():
        assert f"(--for {name})" in backup_guide.markdown()


@pytest.mark.parametrize("osname, shown, hidden", [("nt", "robocopy \"", "rsync -a"), ("posix", "rsync -a", "robocopy \"")])
def test_the_terminal_shows_this_systems_copy_line(monkeypatch, osname, shown, hidden):
    # Linux and macOS answer "posix": the rsync lines; Windows answers "nt": the robocopy lines. The doc shows both.
    import types
    from atlas_plus import backup_guide
    monkeypatch.setattr(backup_guide, "os", types.SimpleNamespace(name=osname))
    for name in ("onedrive", "google-drive", "dropbox"):
        out = backup_guide.render(name, "/home/user/notes", "/home/user/state")
        assert shown in out and hidden not in out, (name, out)
    assert "robocopy \"" in backup_guide.markdown() and "rsync -a" in backup_guide.markdown()


# --- round 2 (MN104 3.1 to 3.10): printed steps that work on a fresh install, restore back in use ---

_ANSI = re.compile("\x1b\\[[0-9;]*m")


def _child_env(tmp_path: Path, **extra) -> dict:
    """A child process environment: this test's settings, the clone's src first, no git help from the runner."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ATLAS_", "SEXTANT_", "GIT_"))}
    env.update(PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"), PYTHONIOENCODING="utf-8")
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    env.update(GIT_CONFIG_GLOBAL=str(empty), GIT_CONFIG_NOSYSTEM="1", HOME=str(tmp_path / "home"),
               USERPROFILE=str(tmp_path / "home"))
    env.update(extra)
    return env


def _run(argv, env, cwd=None):
    import types
    from atlas_plus._proc import run_bounded
    r = run_bounded(list(argv), timeout=120, max_bytes=1 << 20, env=env, cwd=cwd)

    def _text(b):
        return b.decode("utf-8", "replace") if isinstance(b, (bytes, bytearray)) else (b or "")
    return types.SimpleNamespace(returncode=r.returncode, stdout=_text(r.stdout), stderr=_text(r.stderr_tail))


def test_git_route_works_with_no_default_branch_help(monkeypatch, tmp_path):
    import shutil
    git = shutil.which("git")
    if not git:
        pytest.skip("git is not on PATH: the printed git route cannot be walked here")
    _isolate(monkeypatch, tmp_path)
    notes = _corpus(tmp_path / "ws" / ".memory")
    out = _where("--for", "git").output
    for step in ("git init -b main", "git push -u origin main", "git clone -b main"):
        assert step in out, step  # every step that names the branch also creates it (MN104 3.1)
    env = _child_env(tmp_path, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example-org.invalid",
                     GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example-org.invalid")
    (tmp_path / "home").mkdir(exist_ok=True)
    host = tmp_path / "host.git"
    assert _run([git, "init", "-q", "--bare", str(host)], env).returncode == 0
    for argv in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "backup"],
                 ["remote", "add", "origin", str(host)], ["push", "-q", "-u", "origin", "main"]):
        r = _run([git, *argv], env, cwd=str(notes))
        assert r.returncode == 0, (argv, r.stdout, r.stderr)
    back = tmp_path / "back"
    r = _run([git, "clone", "-q", "-b", "main", str(host), str(back)], env)
    assert r.returncode == 0, r.stderr
    assert (back / "projects" / "a.md").read_bytes() == b"x" * 1000


def test_restore_made_live_is_found_with_the_default_settings(monkeypatch, tmp_path):
    import shutil
    _isolate(monkeypatch, tmp_path)
    ws = tmp_path / "ws"
    notes = ws / ".memory"
    (notes / "projects").mkdir(parents=True)
    (notes / "identity").mkdir()
    (notes / "identity" / "user.md").write_text("# me\n", encoding="utf-8")
    (notes / "projects" / "birds.md").write_text("---\ntitle: birds\n---\nThe heron nests by the north pond.\n",
                                                 encoding="utf-8")
    state = ws / ".atlas"
    state.mkdir()
    (state / ".sextant-state").write_text("x", encoding="utf-8")
    text = _where().output
    assert f"copy the checked notes into {notes} and the checked state into {state}" in text  # THIS install's folders
    for name in ("usb", "git", "restic", "rclone"):
        assert "Put it back in use" in _where("--for", name).output, name
    backup = tmp_path / "drive"
    shutil.copytree(notes, backup / "notes")
    shutil.copytree(state, backup / "state")
    shutil.rmtree(notes)  # the disk is lost
    shutil.rmtree(state)
    restored = tmp_path / "restored"
    shutil.copytree(backup, restored)
    shutil.copytree(restored / "notes", notes)  # way (a): the configured folders were gone
    shutil.copytree(restored / "state", state)
    env = _child_env(tmp_path, ATLAS_WORKSPACE_ROOT=str(ws), COLUMNS="200")
    r = _run([sys.executable, "-m", "atlas_plus", "search", "heron"], env)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "birds.md" in r.stdout


def test_snapshot_with_no_task_database_is_not_an_error(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    env = _child_env(tmp_path, ATLAS_STATE_DIR=str(state), COLUMNS="200")
    r = _run([sys.executable, "-m", "atlas_plus.db_backup.cli", "snapshot"], env)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "Nothing to snapshot yet" in r.stdout and not (state / "backups").exists()
    r = _run([sys.executable, "-m", "atlas_plus.db_backup.cli", "snapshot", "--source", str(state / "x.sqlite")], env)
    assert r.returncode == 1 and "not found" in r.stdout  # an explicit source that is missing stays an error


def test_snapshot_step_comes_from_one_helper(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    state = tmp_path / "ws" / ".atlas"
    state.mkdir()
    from atlas_plus import backup_guide as g
    for name in g.names():
        out = _where("--for", name).output
        assert "db-backup snapshot" not in out.split("The trap:")[0], name
        if g.SNAPSHOT in g.SERVICES[name]["steps"]:
            assert "No snapshot step: this install has no task database" in out, name
    sqlite3.connect(str(state / "state.sqlite")).close()
    want = g._fill(g.snapshot_step(True), g._values("", "", ""))
    for name in g.names():
        out = _where("--for", name).output
        if g.SNAPSHOT in g.SERVICES[name]["steps"]:
            assert want in out and "No snapshot step" not in out, name
    doc_step = g._fill(g.snapshot_step(None), g._values("", "", "", stable=True))
    assert g.markdown().count(doc_step) == sum(g.SNAPSHOT in s["steps"] for s in g.SERVICES.values())


def test_usb_and_drive_name_the_plain_copy_route(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    for name in ("usb", "drive", "USB"):
        res = _where("--for", name)
        assert res.exit_code == 0 and "(--for usb)" in res.output, name
    res = _where("--for", "floppy")
    from atlas_plus import backup_guide as g
    assert res.exit_code == 2 and all(n in res.output for n in g.names()) and "drive = usb" in res.output


def test_every_robocopy_route_says_exit_1_and_every_copy_leaves_logs_out(monkeypatch):
    import types
    from atlas_plus import backup_guide as g
    monkeypatch.setattr(g, "os", types.SimpleNamespace(name="nt"))
    for name in g.names():
        out = g.render(name, "C:\\Notes", "C:\\State", has_db=True)
        if "robocopy \"" in out:
            assert g.ROBOCOPY_EXIT in out, name
            assert "/XD logs" in out, name
        copy_lines = [ln for ln in out.splitlines() if ln.startswith(("robocopy", "rsync", "rclone sync", "restic -r"))]
        state_lines = [ln for ln in copy_lines if "State" in ln]
        assert all("logs" in ln for ln in state_lines), (name, state_lines)
        if copy_lines:
            assert "leaves out logs/" in out, name


def test_where_labels_and_footer_agree(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _corpus(tmp_path / "ws" / ".memory")
    state = tmp_path / "ws" / ".atlas"
    (state / "logs").mkdir(parents=True)
    (state / "logs" / "activity.ndjson").write_text("{}\n", encoding="utf-8")
    (state / "logs" / "mcp-search.ndjson").write_text("{}\n", encoding="utf-8")
    text = _where().output
    assert "LOG   logs" in text and "less the rows marked TIME and LOG" in text
    assert "DATA: only copy" in text and "TIME: rebuilt" in text
    assert "the count includes versions/" not in text  # there is no versions/ folder here
    assert "2 file(s)" in text and "in 1 entry below" in text
    assert text.count("Steps for a backup or sync service") == 1


def test_backup_is_easy_to_find_from_the_cli(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    from atlas_plus.backup import app
    from atlas_plus.coord.cli import app as claims_app
    bare = CliRunner().invoke(app, [])
    other = CliRunner().invoke(claims_app, [])
    assert bare.exit_code == other.exit_code  # the tree's other groups list their commands the same way
    plain = _ANSI.sub("", bare.output)
    assert "where" in plain and plain.index("where") < plain.index("verify")
    assert "--markdown" in _ANSI.sub("", CliRunner().invoke(app, ["where", "--help"]).output)
    from atlas_plus import cli
    row = [ln for ln in _ANSI.sub("", CliRunner().invoke(cli.app, ["--help"]).output).splitlines()
           if re.search(r"\bbackup\b", ln)]
    assert any("where" in ln for ln in row), row
