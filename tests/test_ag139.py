"""SEX-043, AG139: a user who typed SEXTANT_<NAME> is shown (and registered with) SEXTANT_<NAME>.

setup's "baked in" line and every registration form, init's relocate hint, doctor's autonomy lines, the components
rows, and the hook launcher's `--env` flags follow the spelling in the user's environment; an environment with no
SEXTANT_* name prints exactly what it printed before. `sextant components` at 80 columns keeps every setting name
and path on one line. The children run this package from the tree under test (sys.executable + PYTHONPATH),
never a console-script name; every service URL points at a dead port.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import atlas_plus
from atlas_plus import _proc

_SRC = str(Path(atlas_plus.__file__).resolve().parents[1])
_DEAD = {"MCP_URL": "http://127.0.0.1:9/mcp", "WEB_URL": "http://127.0.0.1:9", "BRAIN_URL": "http://127.0.0.1:9",
         "OLLAMA_URL": "http://127.0.0.1:9", "BRAIN_OLLAMA_URL": "http://127.0.0.1:9", "SYNC_URL": "http://127.0.0.1:9",
         "MCP_PORT": "9", "WEB_PORT": "9", "BRAIN_PORT": "9", "SYNC_PORT": "9", "EMBED_URL": "http://127.0.0.1:9"}
_OLD_NAME = re.compile(r"(?<![A-Za-z0-9_])ATLAS_[A-Z]")


def _env(tmp_path: Path, prefix: str | None) -> dict[str, str]:
    """A child environment with no setting at all (prefix None) or every setting in one spelling."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("ATLAS_", "SEXTANT_"))}
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env.update(PYTHONPATH=_SRC, PYTHONIOENCODING="utf-8", HOME=str(home), USERPROFILE=str(home), COLUMNS="80",
               LINES="50", TERM="dumb")
    env.pop("NO_COLOR", None)
    if prefix:
        env[prefix + "WORKSPACE_ROOT"] = str(tmp_path / "ws")
        env[prefix + "MEMORY_ROOT"] = str(tmp_path / "corpus")
        env[prefix + "STATE_DIR"] = str(tmp_path / "state")
        for k, v in _DEAD.items():
            env[prefix + k] = v
    return env


def _run(env: dict[str, str], *args: str, cwd: Path, input: str | None = None, stdout_only: bool = False) -> str:
    r = _proc.run_bounded([sys.executable, *args], timeout=180, max_bytes=4 << 20, env=env, cwd=str(cwd),
                          input=input)
    assert r.returncode == 0, (args, r.stdout_text()[-2000:], r.stderr_text()[-2000:])
    return r.stdout_text() if stdout_only else r.stdout_text() + r.stderr_text()


# ---- the helper ---------------------------------------------------------------------------------------------------

def test_spelled_follows_the_user():
    from atlas_plus import _envnames as n
    assert n.spelled("ATLAS_MEMORY_ROOT", {"PATH": "x"}) == "ATLAS_MEMORY_ROOT"
    assert n.spelled("ATLAS_MEMORY_ROOT", {"ATLAS_MEMORY_ROOT": "/a"}) == "ATLAS_MEMORY_ROOT"
    assert n.spelled("ATLAS_MEMORY_ROOT", {"SEXTANT_MEMORY_ROOT": "/a"}) == "SEXTANT_MEMORY_ROOT"
    # adopted (both equal): the user typed SEXTANT_
    assert n.spelled("ATLAS_MEMORY_ROOT", {"SEXTANT_MEMORY_ROOT": "/a", "ATLAS_MEMORY_ROOT": "/a"}) == "SEXTANT_MEMORY_ROOT"
    # both set and different: ATLAS_ wins, so its name is the one that matters
    assert n.spelled("ATLAS_MEMORY_ROOT", {"SEXTANT_MEMORY_ROOT": "/a", "ATLAS_MEMORY_ROOT": "/b"}) == "ATLAS_MEMORY_ROOT"
    # a setting in neither spelling follows the user's habit
    assert n.spelled("ATLAS_AUTONOMOUS", {"SEXTANT_STATE_DIR": "/s"}) == "SEXTANT_AUTONOMOUS"
    assert n.spelled("ATLAS_AUTONOMOUS", {"SEXTANT_PROOF_X": "1"}) == "ATLAS_AUTONOMOUS"   # not a twin
    # an ATLAS_ name the user set keeps its spelling even when other names are SEXTANT_
    assert n.spelled("ATLAS_HOOK_SCOPE", {"SEXTANT_STATE_DIR": "/s", "ATLAS_HOOK_SCOPE": "/p"}) == "ATLAS_HOOK_SCOPE"


def test_spell_text_rewrites_names_only():
    from atlas_plus._envnames import spell_text
    env = {"SEXTANT_STATE_DIR": "/s"}
    assert spell_text("set ATLAS_MCP_TOKEN=x; ports from ATLAS_*_PORT; atlas_plus.hooks.run", env) == \
        "set SEXTANT_MCP_TOKEN=x; ports from SEXTANT_*_PORT; atlas_plus.hooks.run"
    assert spell_text("set ATLAS_MCP_TOKEN=x", {"PATH": "x"}) == "set ATLAS_MCP_TOKEN=x"
    assert spell_text("MY_ATLAS_X stays", env) == "MY_ATLAS_X stays"


# ---- setup ---------------------------------------------------------------------------------------------------------

def test_setup_prints_the_spelling_the_user_typed(tmp_path):
    out = _run(_env(tmp_path, "SEXTANT_"), "-m", "atlas_plus", "setup", cwd=tmp_path)
    baked = next(ln for ln in out.splitlines() if "baked in" in ln)
    assert "SEXTANT_MEMORY_ROOT=" in baked and "SEXTANT_STATE_DIR=" in baked and "ATLAS_" not in baked
    assert "-e 'SEXTANT_MEMORY_ROOT=" in out or "-e SEXTANT_MEMORY_ROOT=" in out      # the claude mcp add line
    assert "--env 'SEXTANT_STATE_DIR=" in out or "--env SEXTANT_STATE_DIR=" in out    # hook lines / codex
    assert "SEXTANT_MCP_TOKEN" in out and "SEXTANT_SESSION_AUTONOMOUS=on" in out
    assert not _OLD_NAME.search(out), [ln for ln in out.splitlines() if _OLD_NAME.search(ln)][:5]


def test_setup_json_env_keys_follow_the_user(tmp_path):
    info = json.loads(_run(_env(tmp_path, "SEXTANT_"), "-m", "atlas_plus", "setup", "--json", cwd=tmp_path, stdout_only=True))
    assert sorted(info["env"]) == ["SEXTANT_MEMORY_ROOT", "SEXTANT_STATE_DIR", "SEXTANT_WORKSPACE_ROOT"]
    entry = info["client_config_json"]["mcpServers"]["sextant"]
    assert set(entry["env"]) == set(info["env"])


def test_setup_with_the_old_spelling_names_no_new_spelling(tmp_path):
    out = _run(_env(tmp_path, "ATLAS_"), "-m", "atlas_plus", "setup", cwd=tmp_path)
    assert "SEXTANT_" not in out
    assert "ATLAS_MEMORY_ROOT=" in next(ln for ln in out.splitlines() if "baked in" in ln)


def test_server_registered_from_the_new_spelling_writes_where_it_says(tmp_path):
    """The registration setup prints, with ONLY the SEXTANT_ spelling, serves the corpus it names (verify starts
    the server with the registration's variables, remembers a fact and finds it)."""
    env = _env(tmp_path, "SEXTANT_")
    _run(env, "-m", "atlas_plus", "init", cwd=tmp_path)
    info = json.loads(_run(env, "-m", "atlas_plus", "setup", "--json", cwd=tmp_path, stdout_only=True))
    reg = info["client_config_json"]["mcpServers"]["sextant"]["env"]
    parent = _env(tmp_path, None)          # the client launching the server has no setting of its own
    for k, v in _DEAD.items():
        parent["SEXTANT_" + k] = v
    argv = ["-m", "atlas_plus", "verify", "--project", "ag139"]
    for k, v in reg.items():
        argv += ["--env", f"{k}={v}"]
    out = _run(parent, *argv, cwd=tmp_path)
    assert "ROUND-TRIP: OK" in out, out[-1500:]
    written = [p for p in (tmp_path / "corpus").rglob("*.md") if "ag139" in p.read_text(encoding="utf-8", errors="replace")]
    assert written, "the fact did not land in the corpus SEXTANT_MEMORY_ROOT names"
    assert not (tmp_path / "home" / ".atlas").exists()


# ---- the hook launcher and the hook merge (siblings of the hook lines setup now writes) ------------------------------

def test_hook_env_flag_in_the_new_spelling_beats_an_inherited_old_one(tmp_path):
    env = _env(tmp_path, "ATLAS_")       # the shell (or the user-wide settings) carries the OLD spelling
    (tmp_path / "theirs").mkdir()
    out = _run(env, "-m", "atlas_plus.hooks.run", "--env", f"SEXTANT_MEMORY_ROOT={tmp_path / 'theirs'}",
               "session-start", cwd=tmp_path, input="{}")
    assert f"Corpus: {tmp_path / 'theirs'}" in out, out[:800]


def test_rerun_with_the_new_spelling_replaces_a_hook_written_with_the_old(tmp_path):
    from atlas_plus import setup_cmd
    ws = str(tmp_path / "ws")
    py = sys.executable
    old = setup_cmd.hooks_json(py, {"ATLAS_WORKSPACE_ROOT": ws})
    for item in old["hooks"]["Stop"]:                 # the flag setup tells the user to add by hand
        for h in item["hooks"]:
            h["command"] = h["command"][: -len(" stop")] + " --env ATLAS_SESSION_AUTONOMOUS=on stop"
    new = setup_cmd.hooks_json(py, {"SEXTANT_WORKSPACE_ROOT": ws})
    merged = setup_cmd._merge(json.loads(json.dumps(old)), new)
    stops = merged["hooks"]["Stop"]
    assert len(stops) == 1, stops                     # one install, one Stop hook
    cmd = stops[0]["hooks"][0]["command"]
    assert "SEXTANT_WORKSPACE_ROOT=" in cmd and "ATLAS_WORKSPACE_ROOT=" not in cmd
    assert cmd.count("SESSION_AUTONOMOUS=on") == 1     # the hand-added flag is kept, once
    assert len(merged["hooks"]["SessionStart"]) == 1


# ---- init, doctor, components --------------------------------------------------------------------------------------

def test_init_relocate_hint_names_the_users_spelling(tmp_path):
    out = _run(_env(tmp_path, "SEXTANT_"), "-m", "atlas_plus", "init", "--dry-run", cwd=tmp_path)
    flat = " ".join(out.split())
    assert "relocate with SEXTANT_MEMORY_ROOT and SEXTANT_STATE_DIR" in flat, flat[:1200]
    (tmp_path / "o").mkdir()
    out_old = _run(_env(tmp_path / "o", "ATLAS_"), "-m", "atlas_plus", "init", "--dry-run", cwd=tmp_path)
    assert "relocate with ATLAS_MEMORY_ROOT and ATLAS_STATE_DIR" in " ".join(out_old.split())


def test_doctor_names_the_users_spelling(tmp_path):
    out = _run(_env(tmp_path, "SEXTANT_"), "-m", "atlas_plus", "doctor", cwd=tmp_path)
    assert "SEXTANT_AUTONOMOUS: (not set)" in out and "SEXTANT_SESSION_AUTONOMOUS: (not set)" in out
    assert "ATLAS_AUTONOMOUS:" not in out and "ATLAS_SESSION_AUTONOMOUS:" not in out


def test_components_at_80_columns_keeps_names_and_paths_whole(tmp_path):
    env = _env(tmp_path, "SEXTANT_")
    out = _run(env, "-m", "atlas_plus", "components", cwd=tmp_path)
    lines = out.splitlines()
    for token in ("SEXTANT_SEMANTIC_SEARCH=off", "SEXTANT_AUTONOMOUS=on", "SEXTANT_TELEGRAM_BOT_TOKEN",
                  str(tmp_path / "corpus")):
        assert any(token in ln for ln in lines), (token, out[:1500])
    assert not _OLD_NAME.search(out)
    old = _run(_env(tmp_path, "ATLAS_"), "-m", "atlas_plus", "components", cwd=tmp_path).splitlines()
    assert any("ATLAS_SEMANTIC_SEARCH=off" in ln for ln in old)


def test_verify_with_a_new_spelling_root_does_not_point_at_the_home_corpus(tmp_path):
    """`verify --env SEXTANT_MEMORY_ROOT=<missing>` failed with "no corpus yet at ~/.memory", a folder the server
    never read; the server's own error names the user's spelling."""
    parent = _env(tmp_path, None)
    for k, v in _DEAD.items():
        parent["SEXTANT_" + k] = v
    missing = tmp_path / "nothing-here"
    r = _proc.run_bounded([sys.executable, "-m", "atlas_plus", "verify", "--project", "ag139",
                           "--env", f"SEXTANT_MEMORY_ROOT={missing}", "--env", f"SEXTANT_STATE_DIR={tmp_path / 's'}"],
                          timeout=180, max_bytes=1 << 20, env=parent, cwd=str(tmp_path))
    out = r.stdout_text() + r.stderr_text()
    assert r.returncode == 1, out[-1500:]
    assert "no corpus yet at" not in out, out[-1500:]
    assert "pass SEXTANT_MEMORY_ROOT (or SEXTANT_WORKSPACE_ROOT)" in " ".join(out.split()), out[-1500:]
