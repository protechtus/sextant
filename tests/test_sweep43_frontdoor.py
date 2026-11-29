"""Sweep 43: the README's front door says what the install really does (a second machine's first read, round 5).

A stranger had to guess: where `.venv` lands (nothing said to make a folder first), where `init` puts the corpus
and the state, which of setup's sections is theirs, and whether a clone is needed. Each test compares a sentence
of the README with what the code does, so the page cannot drift from the product.
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

_SETTINGS = ("MEMORY_ROOT", "STATE_DIR", "WORKSPACE_ROOT")


def _readme() -> str:
    root = Path(__file__).resolve().parents[1]
    src = root / "docs" / "README-PUBLIC.md"            # the private tree
    if not src.exists():
        src = root / "README.md"                       # the public tree ships it as README.md
    return src.read_text(encoding="utf-8")


def _block_commands() -> list[str]:
    block = _readme().split("```")[1]
    lines = [ln for ln in block.splitlines()[1:] if ln.strip()]
    return [ln.split("#")[0].strip() for ln in lines]


def _home(monkeypatch, tmp_path):
    for name in _SETTINGS:
        monkeypatch.delenv("ATLAS_" + name, raising=False)
        monkeypatch.delenv("SEXTANT_" + name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))


def test_the_block_makes_and_enters_a_folder_before_the_virtual_environment():
    cmds = _block_commands()
    assert cmds[0].startswith("mkdir "), cmds[:3]
    folder = cmds[0].split()[1]
    assert cmds[1] == f"cd {folder}", cmds[:3]
    assert cmds[2].endswith("-m venv .venv"), cmds[:3]
    assert "&&" not in " ".join(cmds)


def test_the_block_names_the_two_folders_init_makes_and_where(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path)
    from atlas_plus import paths
    corpus, state = paths.memory_root(), paths.state_dir()
    if corpus.parent != tmp_path or state.parent != tmp_path:
        pytest.skip("this platform's home folder is not taken from HOME or USERPROFILE")
    block = _readme().split("```")[1]
    init_line = next(ln for ln in block.splitlines() if ln.startswith("sextant init"))
    assert corpus.name in init_line and state.name in init_line, init_line
    assert "home" in init_line.lower(), init_line


def test_every_client_name_the_setup_note_offers_is_one_setup_takes(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path)
    note = re.search(r"To\s+print only your part: `sextant setup --client ([\w-]+)` \(or ([^)]*)\)", _readme())
    assert note, "the README no longer says how to print one client's part of setup"
    names = [note.group(1)] + re.findall(r"`([\w-]+)`", note.group(2))
    assert len(names) >= 3, names
    for name in names:
        done = subprocess.run([sys.executable, "-m", "atlas_plus.setup_cmd", "--client", name],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        assert done.returncode == 0, (name, done.stderr[-400:])
        assert done.stdout.strip(), name


def test_who_this_is_for_does_not_ask_for_a_clone():
    readme = _readme()
    start = readme.index("**Who this is for:**")
    para = readme[start:readme.index("\n\n", start)]
    assert "clon" not in para.replace("no clone", ""), para


def test_the_docker_paragraph_names_what_the_compose_file_reads():
    root = Path(__file__).resolve().parents[1]
    compose = root / "docker-compose.yml"
    if not compose.exists():
        pytest.skip("no compose file in this tree")
    readme = _readme()
    start = readme.index("Prefer containers?")
    para = readme[start:readme.index("\n\n", start)]
    names = set(re.findall(r"\b(?:ATLAS|SEXTANT)_[A-Z0-9_]+\b", para))
    assert names, para
    text = compose.read_text(encoding="utf-8")
    for name in names:
        assert "${" + name in text or name + "=" in text or name + ":" in text, name
