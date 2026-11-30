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
    assert (logs["files"], logs["bytes"], logs["loses"]) == (1, 2048, "data")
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
    assert len(backup_guide.names()) == 10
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
    m = re.search(r"`[^`]*backup where (--for) (<service>)`", text)
    assert m, text
    res = _where(m.group(1), m.group(2))  # pasted as printed: "run it with a wrong name to see the list"
    assert res.exit_code == 2 and "Known:" in res.output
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
