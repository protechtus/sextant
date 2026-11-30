"""The backup helper as a real install met it (laptop round 7, items F1 and F2; ticket SEX-072).

F1: an install that is not on PATH was told commands RELATIVE to the folder the user stood in
(`.\\sextant-install\\.venv\\Scripts\\sextant.exe verify`); the steps are followed later and from other folders
(a restore is checked in a new one). Every command the helper prints now works from any folder.
F2: a default install (no setting typed) was told the old `ATLAS_` names in the restore lines, and the doc used
them throughout. It is told `SEXTANT_` now; whoever typed `ATLAS_` settings keeps reading that spelling.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

_SCRIPTS = ("sextant", "sextant-db-backup", "sextant-embed-index", "sextant-backup", "sextant-sync",
            "sextant-fts-rebuild")


def _isolate(monkeypatch, tmp_path: Path) -> Path:
    """A home and client config folders inside tmp_path and NO setting in either spelling: a default install."""
    for name in list(os.environ):
        if name.startswith(("ATLAS_", "SEXTANT_")):
            monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    for var in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(var, str(home))
    for var in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / "cfg" / var.lower()))
    monkeypatch.setenv("COLUMNS", "400")
    monkeypatch.chdir(tmp_path)
    return home


def _install_off_path(monkeypatch, tmp_path: Path) -> Path:
    """An install in a venv below the folder the user stands in, with nothing on PATH (the README's by-hand
    install before the venv is activated). Returns the folder that holds its commands."""
    scripts = tmp_path / "sextant-install" / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    scripts.mkdir(parents=True)
    ext = ".exe" if os.name == "nt" else ""
    for name in _SCRIPTS:
        (scripts / (name + ext)).write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(scripts / ("python" + ext)))
    monkeypatch.setattr(sys, "argv", [str(scripts / ("sextant" + ext))])
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    return scripts


def _where(*args: str):
    from atlas_plus.backup import app
    return CliRunner().invoke(app, ["where", *args])


def _programs(text: str) -> list[str]:
    """The program of every command the text prints between backticks."""
    out = []
    for cmd in re.findall(r"`([^`\n]+)`", text):
        if cmd.startswith(("sextant", ".", "/", "&", '"')) or re.match(r"[A-Za-z]:[\\/]", cmd):
            out.append(cmd.split(" ")[0])
    return out


# --- F1: every printed command works from any folder ---

@pytest.mark.parametrize("args", [(), ("--for", "usb"), ("--for", "git"), ("--for", "onedrive"), ("--for", "rclone")])
def test_printed_commands_do_not_depend_on_where_the_user_stood(monkeypatch, tmp_path, args):
    _isolate(monkeypatch, tmp_path)
    scripts = _install_off_path(monkeypatch, tmp_path)
    res = _where(*args)
    assert res.exit_code == 0, res.output
    programs = _programs(res.output)
    assert programs, res.output
    for prog in programs:
        assert Path(prog).is_absolute(), f"{prog!r} only works from one folder:\n{res.output}"
        assert Path(prog).exists() and Path(prog).parent == scripts, prog
    assert "sextant-install" in res.output  # the install's own path is what was printed
    for rel in (".\\sextant-install", "./sextant-install"):
        assert rel not in res.output, res.output


def test_json_reasons_carry_commands_that_work_from_any_folder(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    scripts = _install_off_path(monkeypatch, tmp_path)
    state = tmp_path / "home" / ".atlas"
    state.mkdir()
    (state / "state.sqlite").write_bytes(b"x")
    (state / "embeddings").mkdir()
    res = _where("--json")
    assert res.exit_code == 0, res.output
    text = json.dumps(json.loads(res.output))
    programs = _programs(text.replace("\\\\", "\\"))
    assert programs, text
    for prog in programs:
        assert Path(prog).is_absolute() and Path(prog).parent == scripts, (prog, text)
    assert ".\\\\sextant-install" not in text and "./sextant-install" not in text


def test_a_path_with_a_space_is_printed_in_a_form_the_shell_takes(monkeypatch, tmp_path):
    spaced = tmp_path / "my things"
    spaced.mkdir()
    _isolate(monkeypatch, tmp_path)
    scripts = _install_off_path(monkeypatch, spaced)
    monkeypatch.chdir(spaced)
    res = _where()
    exe = scripts / ("sextant.exe" if os.name == "nt" else "sextant")
    quoted = f'& "{exe}" verify' if os.name == "nt" else f'"{exe}" verify'
    assert quoted in res.output, res.output


def test_an_install_on_path_still_reads_the_short_name(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    scripts = _install_off_path(monkeypatch, tmp_path)
    monkeypatch.setenv("PATH", str(scripts))
    if os.name == "nt":
        monkeypatch.setenv("PATHEXT", ".EXE")
    else:
        for f in scripts.iterdir():
            f.chmod(0o755)
    res = _where()
    assert "`sextant verify`" in res.output and "sextant-install" not in res.output, res.output


def test_other_messages_keep_the_short_relative_form(monkeypatch, tmp_path):
    """Only text followed later asks for the full path: a next step said on the spot stays as it was."""
    _isolate(monkeypatch, tmp_path)
    _install_off_path(monkeypatch, tmp_path)
    from atlas_plus import _next_step
    assert _next_step.command("init").startswith("`." + os.sep + "sextant-install")
    assert Path(_next_step.command("init", anywhere=True).strip("`").split(" ")[0]).is_absolute()


# --- F2: the names a default install is told ---

def test_a_default_install_is_told_the_sextant_names(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    res = _where()
    assert res.exit_code == 0, res.output
    assert "SEXTANT_MEMORY_ROOT = the restored notes folder; SEXTANT_STATE_DIR = the restored state folder" \
        in res.output, res.output
    assert "ATLAS_" not in res.output, res.output
    from atlas_plus import backup_guide
    for name in backup_guide.names():
        out = _where("--for", name).output
        assert "SEXTANT_MEMORY_ROOT" in out and "SEXTANT_STATE_DIR" in out, (name, out)
        assert "ATLAS_" not in out, (name, out)


@pytest.mark.parametrize("prefix", ["ATLAS_", "SEXTANT_"])
def test_whoever_typed_a_spelling_keeps_reading_it(monkeypatch, tmp_path, prefix):
    _isolate(monkeypatch, tmp_path)
    notes = tmp_path / "notes"
    notes.mkdir()
    monkeypatch.setenv(prefix + "MEMORY_ROOT", str(notes))
    other = "SEXTANT_" if prefix == "ATLAS_" else "ATLAS_"
    for args in ((), ("--for", "usb")):
        out = _where(*args).output
        assert prefix + "MEMORY_ROOT" in out and prefix + "STATE_DIR" in out, out
        assert other not in out, out


def test_one_unrelated_old_setting_keeps_the_old_spelling(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(tmp_path / "ws"))
    out = _where().output
    assert "ATLAS_MEMORY_ROOT = the restored notes folder; ATLAS_STATE_DIR" in out, out


@pytest.mark.parametrize("prefix", ["ATLAS_", "SEXTANT_"])
def test_both_spellings_point_the_check_at_the_restored_folders(monkeypatch, tmp_path, prefix):
    """What the restore line promises: either spelling makes this install read the restored copy."""
    _isolate(monkeypatch, tmp_path)
    notes, state = tmp_path / "restored notes", tmp_path / "restored state"
    notes.mkdir()
    state.mkdir()
    monkeypatch.setenv(prefix + "MEMORY_ROOT", str(notes))
    monkeypatch.setenv(prefix + "STATE_DIR", str(state))
    from atlas_plus import _envnames
    _envnames.adopt()
    out = _where().output
    assert f"Notes folder: {notes}" in out and f"State folder: {state}" in out, out


def test_the_doc_says_sextant_and_names_the_old_spelling_once():
    doc = (Path(__file__).resolve().parents[1] / "docs" / "HOWTO-backup-guide.md").read_text(encoding="utf-8")
    assert "SEXTANT_MEMORY_ROOT" in doc and "SEXTANT_STATE_DIR" in doc
    assert doc.count("ATLAS_") == 1 and "`ATLAS_<NAME>` is read as well" in doc.replace("\r\n", "\n")


def test_the_name_rule_itself():
    from atlas_plus._envnames import spelled, spelled_for_new_user as told
    assert told("ATLAS_MEMORY_ROOT", {}) == "SEXTANT_MEMORY_ROOT"
    assert spelled("ATLAS_MEMORY_ROOT", {}) == "ATLAS_MEMORY_ROOT"  # every other message is as it was
    assert told("ATLAS_MEMORY_ROOT", {"ATLAS_STATE_DIR": "x"}) == "ATLAS_MEMORY_ROOT"
    assert told("ATLAS_MEMORY_ROOT", {"SEXTANT_STATE_DIR": "x"}) == "SEXTANT_MEMORY_ROOT"
    assert told("ATLAS_MEMORY_ROOT", {"ATLAS_MEMORY_ROOT": "a", "SEXTANT_MEMORY_ROOT": "b"}) == "ATLAS_MEMORY_ROOT"
    assert told("PATH", {}) == "PATH"
