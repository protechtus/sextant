"""The claims board (atlas_plus.coord): what a session is told, tested on outcomes.

Two sessions that ask for the same file at the same moment: exactly one is told yes. A holder that
dies stops blocking when its lease runs out, and one killed in the middle of a write leaves the
board usable. A note waits until its reader acknowledges it. Windows spellings of one path are one
path. Every test drives the store, the command line or the MCP tool the way a session would.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from atlas_plus.coord import globs, store

REPO = Path(__file__).resolve().parents[1]


def _cli(*args: str, env: dict | None = None, cwd: str | None = None) -> subprocess.CompletedProcess:
    full = dict(os.environ)
    full.pop("ATLAS_SESSION_NAME", None)
    full.pop("SEXTANT_SESSION_NAME", None)
    full.pop("CLAUDE_CODE_SESSION_ID", None)
    full["PYTHONPATH"] = str(REPO / "src") + os.pathsep + full.get("PYTHONPATH", "")
    full["PYTHONIOENCODING"] = "utf-8"
    full.update(env or {})
    return subprocess.run([sys.executable, "-m", "atlas_plus.coord.cli", *args], capture_output=True,
                          text=True, encoding="utf-8", env=full, cwd=cwd, timeout=120)


@pytest.fixture()
def db(tmp_path) -> Path:
    return tmp_path / "board" / "claims.sqlite"


# ---- the race -------------------------------------------------------------------------------------

_RACER = """
import json, sys, time
sys.path.insert(0, sys.argv[1])
from atlas_plus.coord import store
db, name, start = sys.argv[2], sys.argv[3], float(sys.argv[4])
while time.time() < start:
    pass
res = store.claim(name, "race", ["src/atlas_plus/web/app.py"], cwd="C:/repo", db=db)
print(json.dumps({"name": name, "ok": res["ok"], "holders": [h["session"] for h in res.get("holders", [])]}))
"""


def test_many_processes_race_for_one_glob_and_exactly_one_wins(tmp_path, db):
    script = tmp_path / "racer.py"
    script.write_text(_RACER, encoding="utf-8")
    n = 8
    start = time.time() + 3.0  # every process is up and spinning before the gate opens
    procs = [subprocess.Popen([sys.executable, str(script), str(REPO / "src"), str(db), f"racer-{i}", str(start)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for i in range(n)]
    results = []
    for p in procs:
        out, err = p.communicate(timeout=120)
        assert p.returncode == 0, err
        results.append(json.loads(out.strip().splitlines()[-1]))
    winners = [r for r in results if r["ok"]]
    losers = [r for r in results if not r["ok"]]
    assert len(winners) == 1, results
    assert len(losers) == n - 1
    for r in losers:  # every loser is told who holds it
        assert r["holders"] == [winners[0]["name"]], r
    live = store.list_claims(db=db)
    assert [c["session"] for c in live] == [winners[0]["name"]]


# ---- overlap rules --------------------------------------------------------------------------------

@pytest.mark.parametrize("a,b,expected", [
    ("src/web/app.py", "src/web/app.py", True),
    ("src/web/app.py", "src/web/other.py", False),
    ("src/web", "src/web/app.py", True),               # a folder covers what is under it
    ("src/web/", "src/web/static/x.css", True),
    ("src/web", "src/webhooks/app.py", False),          # a name that only starts the same is another folder
    ("src/**/*.py", "src/a/b/c.py", True),
    ("src/**/*.py", "src/a/b/c.md", False),
    ("src/**/*.py", "src/notes.md", False),            # a name with an extension is a file, not a folder
    ("src/v1.2/", "src/v1.2/x.py", True),              # a trailing slash makes any name a folder
    ("src/v1.2", "src/v1.2/x.py", False),
    (".memory", ".memory/sessions/_history.md", True),  # a leading dot is not an extension
    ("src/*.py", "src/a/b.py", False),                  # one star stays inside one folder
    ("src/brain/*.py", "src/brain/exec*", True),        # two wildcards that can name the same file
    ("src/brain/a*.py", "src/brain/b*.py", False),
    ("docs/*.md", "src/*.md", False),
    ("**/app.py", "src/web/app.py", True),
    ("src/web/[ab]pp.py", "src/web/app.py", True),      # a character class is answered yes
    ("src/web/app.py", "tests/**", False),
    ("**", "anything/at/all.txt", True),
])
def test_overlap_of_two_patterns(a, b, expected):
    na, nb = globs.normalize(a, "C:/repo"), globs.normalize(b, "C:/repo")
    assert globs.overlap(na, nb) is expected
    assert globs.overlap(nb, na) is expected  # the answer does not depend on who asked first


def test_a_second_session_is_refused_and_told_the_holder_and_a_disjoint_claim_is_taken(db):
    first = store.claim("keeper2", "brain executors fix", ["src/atlas_plus/brain/*.py"], cwd="C:/repo", db=db)
    assert first["ok"]
    second = store.claim("looper", "fold sweep 41", ["src/atlas_plus/brain/executors.py"], cwd="C:/repo", db=db)
    assert second["ok"] is False and second["refused"] is True
    assert [h["session"] for h in second["holders"]] == ["keeper2"]
    assert "keeper2" in second["error"] and "brain executors fix" in second["error"]
    assert second["holders"][0]["overlap"]  # which of its globs met which of theirs
    third = store.claim("looper", "docs", ["docs/**"], cwd="C:/repo", db=db)
    assert third["ok"]
    assert {c["session"] for c in store.list_claims(db=db)} == {"keeper2", "looper"}


def test_a_session_may_claim_again_inside_its_own_claim(db):
    assert store.claim("a", "wide", ["src/**"], cwd="C:/repo", db=db)["ok"]
    assert store.claim("a", "narrow", ["src/x.py"], cwd="C:/repo", db=db)["ok"]
    assert len(store.list_claims("a", db=db)) == 2


def test_shared_records_the_claim_and_names_the_other_holders(db):
    store.claim("a", "editing", ["src/x.py"], cwd="C:/repo", db=db)
    res = store.claim("b", "reading along", ["src/x.py"], cwd="C:/repo", shared=True, db=db)
    assert res["ok"] and res["claim"]["shared"] is True
    assert [h["session"] for h in res["overlaps"]] == ["a"]
    # a shared claim is still a claim: a third session that wants it alone is refused by both
    third = store.claim("c", "alone", ["src/x.py"], cwd="C:/repo", db=db)
    assert third["ok"] is False and {h["session"] for h in third["holders"]} == {"a", "b"}


def test_a_lane_or_ticket_id_is_held_like_a_path(db):
    assert store.claim("a", "fold", lane="ATL-070", db=db)["ok"]
    res = store.claim("b", "also fold", lane="atl-070", db=db)
    assert res["ok"] is False and res["holders"][0]["same_lane"] is True
    assert store.claim("b", "other ticket", lane="ATL-071", db=db)["ok"]


def test_a_claim_needs_a_holder_and_something_to_hold(db):
    assert store.claim("", "x", ["a.py"], db=db)["ok"] is False
    assert store.claim("a", "x", [], db=db)["ok"] is False
    assert store.list_claims(db=db) == []


# ---- expiry and a dead holder ---------------------------------------------------------------------

def test_an_expired_lease_no_longer_blocks_and_is_gone_from_the_list(db):
    assert store.claim("a", "short", ["src/x.py"], cwd="C:/repo", lease_s=1, db=db)["ok"]
    assert store.claim("b", "wants it", ["src/x.py"], cwd="C:/repo", db=db)["ok"] is False
    time.sleep(1.3)
    assert store.list_claims(db=db) == []  # dropped on read
    assert store.claim("b", "wants it", ["src/x.py"], cwd="C:/repo", db=db)["ok"]


def test_a_renewed_claim_outlives_its_first_lease_and_an_expired_one_cannot_be_renewed(db):
    t0 = 1_000_000.0
    c = store.claim("a", "long job", ["src/x.py"], cwd="C:/repo", lease_s=60, now=t0, db=db)["claim"]
    assert store.renew("a", now=t0 + 50, db=db)["renewed"] == 1
    assert [x["id"] for x in store.list_claims(now=t0 + 100, db=db)] == [c["id"]]  # 60 s after the claim, alive
    late = store.renew("a", c["id"], now=t0 + 200, db=db)  # 150 s after the last heartbeat
    assert late["ok"] is False and "claim it again" in late["error"]
    assert store.list_claims(now=t0 + 200, db=db) == []


def test_the_list_leads_with_the_oldest_heartbeat(db):
    t0 = 2_000_000.0
    store.claim("old", "x", ["a/**"], cwd="C:/r", now=t0, db=db)
    store.claim("mid", "x", ["b/**"], cwd="C:/r", now=t0 + 10, db=db)
    store.claim("new", "x", ["c/**"], cwd="C:/r", now=t0 + 20, db=db)
    store.renew("old", now=t0 + 30, db=db)
    listed = store.list_claims(now=t0 + 31, db=db)
    assert [c["session"] for c in listed] == ["mid", "new", "old"]
    assert listed[0]["heartbeat_age_s"] == 21


_CRASH_HOLDING = """
import os, sys
sys.path.insert(0, sys.argv[1])
from atlas_plus.coord import store
res = store.claim("crasher", "about to die", ["src/x.py"], cwd="C:/repo", lease_s=2, db=sys.argv[2])
assert res["ok"], res
os._exit(137)   # no release, no cleanup: the process is simply gone
"""

_CRASH_MID_WRITE = """
import os, sys
sys.path.insert(0, sys.argv[1])
from atlas_plus.coord import store
with store._tx(sys.argv[2]) as conn:   # holds the write lock
    conn.execute("INSERT INTO claims (id, session, host, cwd, intent, globs, asked, lane, shared, created, "
                 "heartbeat, lease_s, expires) VALUES ('C-half','crasher','h','c','half written','[\\"c:/repo/src/x.py\\"]',"
                 "'[\\"src/x.py\\"]','',0,1,1,999999999,99999999999)")
    os._exit(137)                       # dies before the commit
"""


def test_a_crashed_holder_blocks_only_until_its_lease_runs_out(tmp_path, db):
    script = tmp_path / "crash.py"
    script.write_text(_CRASH_HOLDING, encoding="utf-8")
    p = subprocess.run([sys.executable, str(script), str(REPO / "src"), str(db)], capture_output=True, text=True)
    assert p.returncode == 137, p.stderr
    blocked = store.claim("b", "next", ["src/x.py"], cwd="C:/repo", db=db)
    assert blocked["ok"] is False and blocked["holders"][0]["session"] == "crasher"
    time.sleep(2.3)
    assert store.claim("b", "next", ["src/x.py"], cwd="C:/repo", db=db)["ok"]


def test_a_holder_killed_in_the_middle_of_a_write_leaves_no_half_claim_and_no_stuck_lock(tmp_path, db):
    store.claim("seed", "makes the file", ["docs/**"], cwd="C:/repo", db=db)
    script = tmp_path / "midwrite.py"
    script.write_text(_CRASH_MID_WRITE, encoding="utf-8")
    p = subprocess.run([sys.executable, str(script), str(REPO / "src"), str(db)], capture_output=True, text=True)
    assert p.returncode == 137, p.stderr
    t = time.time()
    res = store.claim("b", "next", ["src/x.py"], cwd="C:/repo", db=db)
    assert res["ok"], res                       # the half-written row never landed
    assert time.time() - t < 10                 # and nobody waited on a dead process's lock
    assert {c["session"] for c in store.list_claims(db=db)} == {"seed", "b"}


# ---- release --------------------------------------------------------------------------------------

def test_only_the_holder_releases_and_force_is_the_operators_override(db):
    c = store.claim("a", "x", ["src/x.py"], cwd="C:/repo", db=db)["claim"]
    denied = store.release("b", c["id"], db=db)
    assert denied["ok"] is False and "belongs to a" in denied["error"]
    assert len(store.list_claims(db=db)) == 1
    assert store.release("", c["id"], force=True, db=db)["ok"]
    assert store.list_claims(db=db) == []


def test_release_without_an_id_gives_up_everything_the_session_holds_and_nothing_else(db):
    store.claim("a", "x", ["src/x.py"], cwd="C:/repo", db=db)
    store.claim("a", "y", ["docs/**"], cwd="C:/repo", db=db)
    store.claim("b", "z", ["tests/**"], cwd="C:/repo", db=db)
    assert len(store.release("a", db=db)["released"]) == 2
    assert [c["session"] for c in store.list_claims(db=db)] == ["b"]
    assert store.claim("c", "now free", ["src/x.py"], cwd="C:/repo", db=db)["ok"]


# ---- who holds this file --------------------------------------------------------------------------

def test_check_a_path_names_the_holder_and_a_free_path_is_free(db):
    store.claim("keeper2", "web view", ["src/atlas_plus/web/**"], cwd="C:/Work/proj", db=db)
    held = store.check("src/atlas_plus/web/app.py", cwd="C:/Work/proj", session="looper", db=db)
    assert held["held"] is True and [h["session"] for h in held["holders"]] == ["keeper2"]
    free = store.check("src/atlas_plus/cli.py", cwd="C:/Work/proj", session="looper", db=db)
    assert free["held"] is False and free["holders"] == []
    own = store.check("src/atlas_plus/web/app.py", cwd="C:/Work/proj", session="keeper2", db=db)
    assert own["held"] is False and [c["session"] for c in own["mine"]] == ["keeper2"]
    # asking about a folder finds a claim on a file inside it
    folder = store.check("C:/Work/proj/src", session="looper", db=db)
    assert folder["held"] is True


@pytest.mark.parametrize("spelling", [
    r"C:\Work\proj\src\atlas_plus\web\app.py",
    r"c:\work\PROJ\SRC\atlas_plus\Web\App.py",
    "C:/Work/proj/src/atlas_plus/web/app.py",
    r"C:\Work\proj\src\atlas_plus\brain\..\web\.\app.py",
    "C:/Work//proj/src/atlas_plus/web/app.py/",
    r"src\atlas_plus\WEB\app.py",            # relative to the claimer's folder
    "./src/atlas_plus/web/app.py",
])
def test_windows_case_and_separators_are_one_path(db, spelling):
    cwd = r"C:\Work\proj"
    assert store.claim("a", "x", [spelling], cwd=cwd, db=db)["ok"]
    res = store.claim("b", "y", ["C:/Work/proj/src/atlas_plus/web/app.py"], cwd="D:/elsewhere", db=db)
    assert res["ok"] is False, spelling
    assert store.check("SRC/ATLAS_PLUS/web/APP.PY", cwd=cwd.upper(), session="b", db=db)["held"] is True


def test_the_same_relative_path_in_two_folders_is_two_files(db):
    assert store.claim("a", "x", ["src/app.py"], cwd="E:/sextant-proof/wt-one", db=db)["ok"]
    assert store.claim("b", "y", ["src/app.py"], cwd="E:/sextant-proof/wt-two", db=db)["ok"]


def test_a_git_bash_drive_path_is_the_same_file_on_windows():
    assert globs.normalize("/c/Work/x.py", windows=True) == globs.normalize(r"C:\Work\x.py", windows=True)
    assert globs.normalize("/c/Work/x.py", windows=False) == "/c/work/x.py"  # elsewhere it is a real folder


def test_dotdot_never_climbs_above_the_drive():
    assert globs.normalize(r"C:\a\..\..\..\b.py") == "c:/b.py"
    assert globs.normalize("../x.py", "C:/repo/sub") == "c:/repo/x.py"


# ---- notes ----------------------------------------------------------------------------------------

def test_a_note_waits_until_its_reader_acknowledges_it_and_the_sender_sees_the_ack(db):
    sent = store.note("looper", "keeper2", "I need brain/executors.py for the fold: are you done with it?", db=db)
    assert sent["ok"]
    nid = sent["note"]["id"]
    assert store.inbox("looper", db=db) == []                       # the sender is not its own reader
    assert store.inbox("someone-else", db=db) == []
    waiting = store.inbox("keeper2", db=db)
    assert [n["id"] for n in waiting] == [nid] and waiting[0]["from"] == "looper"
    assert store.inbox("keeper2", db=db)[0]["id"] == nid            # reading is not acknowledging
    assert store.sent("looper", db=db)[0]["acks"] == []
    wrong = store.ack("someone-else", nid, db=db)
    assert wrong["ok"] is False and "addressed to keeper2" in wrong["error"]
    assert store.ack("keeper2", nid, db=db)["ok"]
    assert store.inbox("keeper2", db=db) == []
    assert [n["id"] for n in store.inbox("keeper2", include_acked=True, db=db)] == [nid]
    acks = store.sent("looper", db=db)[0]["acks"]
    assert [a["by"] for a in acks] == ["keeper2"] and acks[0]["at"]


def test_a_note_to_everyone_is_acknowledged_by_each_reader_on_its_own(db):
    nid = store.note("steward", "*", "main moves to a new head in ten minutes", db=db)["note"]["id"]
    assert [n["id"] for n in store.inbox("a", db=db)] == [nid]
    assert [n["id"] for n in store.inbox("b", db=db)] == [nid]
    store.ack("a", nid, db=db)
    assert store.inbox("a", db=db) == []
    assert [n["id"] for n in store.inbox("b", db=db)] == [nid]
    assert [x["by"] for x in store.sent("steward", db=db)[0]["acks"]] == ["a"]


def test_a_note_is_one_line_of_plain_text_whatever_was_sent(db):
    res = store.note("a", "b", "line one\n\x1b[31mline two\x07\r\n" + "x" * 5000, db=db)
    text = res["note"]["text"]
    assert "\n" not in text and "\x1b" not in text and "\x07" not in text and len(text) <= 2000
    assert store.note("a", "b", "   ", db=db)["ok"] is False
    assert store.note("a", "", "hello", db=db)["ok"] is False


def test_open_work_is_the_one_call_answer(db):
    store.claim("keeper2", "executors", ["src/brain/executors.py"], cwd="C:/repo", db=db)
    store.note("keeper2", "looper", "done in five minutes", db=db)
    work = store.open_work("looper", db=db)
    assert [c["session"] for c in work["claims"]] == ["keeper2"]
    assert [n["text"] for n in work["notes_for_you"]] == ["done in five minutes"]


def test_asking_an_absent_board_creates_no_file(db):
    assert store.list_claims(db=db) == []
    assert store.check("C:/x.py", db=db)["held"] is False
    assert store.inbox("a", db=db) == [] and store.sent("a", db=db) == []
    assert store.open_work("a", db=db) == {"claims": [], "notes_for_you": []}
    assert not db.exists() and not db.parent.exists()


# ---- the command line -----------------------------------------------------------------------------

def test_cli_refusal_exits_3_names_the_holder_and_the_next_step(tmp_path):
    env = {"ATLAS_CLAIMS_DB": str(tmp_path / "b" / "claims.sqlite")}
    work = tmp_path / "repo"
    work.mkdir()
    ok = _cli("claim", "src/web/*.py", "--intent", "the web view", "--session", "keeper2", env=env, cwd=str(work))
    assert ok.returncode == 0 and "claimed" in ok.stdout, ok.stderr
    no = _cli("claim", r"SRC\Web\app.py", "--intent", "fold", "--session", "looper", env=env, cwd=str(work))
    assert no.returncode == 3
    assert "keeper2" in no.stderr and "the web view" in no.stderr
    assert "note" in no.stderr.strip().splitlines()[-1]      # the last line is the next step
    assert "Traceback" not in no.stderr
    chk = _cli("check", "src/web/app.py", "--session", "looper", "--json", env=env, cwd=str(work))
    assert chk.returncode == 3 and json.loads(chk.stdout)["holders"][0]["session"] == "keeper2"
    free = _cli("check", "README.md", "--session", "looper", env=env, cwd=str(work))
    assert free.returncode == 0 and "free" in free.stdout
    listed = json.loads(_cli("list", "--json", env=env, cwd=str(work)).stdout)
    assert [c["session"] for c in listed] == ["keeper2"]
    rel = _cli("release", "--session", "keeper2", env=env, cwd=str(work))
    assert rel.returncode == 0 and "released 1" in rel.stdout
    again = _cli("claim", "src/web/app.py", "--intent", "fold", "--session", "looper", env=env, cwd=str(work))
    assert again.returncode == 0


def test_cli_takes_the_session_name_from_the_environment_and_says_so_when_there_is_none(tmp_path):
    env = {"ATLAS_CLAIMS_DB": str(tmp_path / "b" / "claims.sqlite")}
    none = _cli("claim", "a.py", "--intent", "x", env=env, cwd=str(tmp_path))
    assert none.returncode == 2 and "--session" in none.stderr and "Traceback" not in none.stderr
    named = _cli("claim", "a.py", "--intent", "x", env={**env, "ATLAS_SESSION_NAME": "night-shift"}, cwd=str(tmp_path))
    assert named.returncode == 0, named.stderr
    cc = _cli("list", "--mine", "--json", env={**env, "CLAUDE_CODE_SESSION_ID": "abc-123"}, cwd=str(tmp_path))
    assert json.loads(cc.stdout) == []
    mine = _cli("list", "--mine", "--json", env={**env, "SEXTANT_SESSION_NAME": "night-shift"}, cwd=str(tmp_path))
    assert [c["session"] for c in json.loads(mine.stdout)] == ["night-shift"]


def test_cli_note_and_ack_between_two_sessions(tmp_path):
    env = {"ATLAS_CLAIMS_DB": str(tmp_path / "b" / "claims.sqlite")}
    left = _cli("note", "keeper2", "are you done with executors.py?", "--session", "looper", "--json", env=env)
    nid = json.loads(left.stdout)["note"]["id"]
    seen = _cli("notes", "--session", "keeper2", env=env)
    assert nid in seen.stdout and "are you done with executors.py?" in seen.stdout
    assert _cli("ack", nid, "--session", "keeper2", env=env).returncode == 0
    assert "No notes." in _cli("notes", "--session", "keeper2", env=env).stdout
    sent = json.loads(_cli("notes", "--sent", "--session", "looper", "--json", env=env).stdout)
    assert [a["by"] for a in sent[0]["acks"]] == ["keeper2"]
    bad = _cli("ack", "N-nope", "--session", "keeper2", env=env)
    assert bad.returncode == 1 and "notes" in bad.stderr.strip().splitlines()[-1]


def test_the_umbrella_command_reaches_the_board(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from atlas_plus import cli

    store.claim("keeper2", "x", ["src/x.py"], cwd="C:/repo")  # the per-test board (conftest)
    monkeypatch.setattr(sys, "argv", ["sextant"])
    res = CliRunner().invoke(cli.app, ["claims", "list", "--json"], prog_name="sextant")
    assert res.exit_code == 0, res.output
    assert [c["session"] for c in json.loads(res.stdout)] == ["keeper2"]


# ---- the MCP tools --------------------------------------------------------------------------------

def _call(name: str, args: dict) -> dict:
    import anyio

    from atlas_plus.mcp.memory_server import server

    async def _run():
        return await server.mcp.call_tool(name, args)

    result = anyio.run(_run)
    # mcp 1.x returns (content, structured) or a content list; 2.x an object with structured_content
    blob = json.dumps(result, default=lambda o: getattr(o, "model_dump", lambda: str(o))())
    for candidate in _json_objects(json.loads(blob)):
        if isinstance(candidate, dict) and ("ok" in candidate or "claims" in candidate or "as_of_utc" in candidate):
            return candidate
    raise AssertionError(blob[:800])


def _json_objects(node):
    """Every dict in a tool result, including the ones carried as JSON text."""
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _json_objects(v)
    elif isinstance(node, list):
        for v in node:
            yield from _json_objects(v)
    elif isinstance(node, str) and node[:1] in "{[":
        try:
            yield from _json_objects(json.loads(node))
        except ValueError:
            return


def test_mcp_server_lists_the_claims_tools():
    import anyio

    from atlas_plus.mcp.memory_server import server

    names = {t.name for t in anyio.run(server.mcp.list_tools)}
    assert {"claims_claim_tool", "claims_renew_tool", "claims_release_tool", "claims_who_tool",
            "claims_note_tool"} <= names


def test_mcp_claim_refusal_who_note_and_release():
    a = _call("claims_claim_tool", {"session": "keeper2", "intent": "web view",
                                    "paths": ["C:/Work/proj/src/atlas_plus/web/**"]})
    assert a["ok"] is True
    b = _call("claims_claim_tool", {"session": "looper", "intent": "fold",
                                    "paths": [r"c:\work\proj\src\atlas_plus\web\app.py"]})
    assert b["ok"] is False and b["refused"] is True and b["holders"][0]["session"] == "keeper2"
    who = _call("claims_who_tool", {"path": "src/atlas_plus/web/app.py", "session": "looper",
                                    "cwd": "C:/Work/proj"})
    assert who["check"]["held"] is True and who["check"]["holders"][0]["intent"] == "web view"
    assert [c["session"] for c in who["claims"]] == ["keeper2"]
    left = _call("claims_note_tool", {"session": "looper", "to": "keeper2", "text": "when are you done?"})
    mine = _call("claims_who_tool", {"session": "keeper2"})
    assert [n["id"] for n in mine["notes_for_you"]] == [left["note"]["id"]]
    assert _call("claims_note_tool", {"session": "keeper2", "ack": left["note"]["id"]})["ok"] is True
    assert _call("claims_who_tool", {"session": "keeper2"})["notes_for_you"] == []
    # an agent releases only what it holds
    theirs = _call("claims_release_tool", {"session": "looper", "claim_id": a["claim"]["id"]})
    assert theirs["ok"] is False
    assert _call("claims_renew_tool", {"session": "keeper2"})["renewed"] == 1
    assert len(_call("claims_release_tool", {"session": "keeper2"})["released"]) == 1
    assert _call("claims_claim_tool", {"session": "looper", "intent": "fold",
                                       "paths": ["C:/Work/proj/src/atlas_plus/web/app.py"]})["ok"]


def test_mcp_tools_need_a_session_name_and_an_anchor_for_relative_paths():
    assert "session" in _call("claims_claim_tool", {"session": " ", "intent": "x", "paths": ["C:/a.py"]})["error"]
    rel = _call("claims_claim_tool", {"session": "a", "intent": "x", "paths": ["src/a.py"]})
    assert rel["ok"] is False and "cwd" in rel["error"]
    assert store.list_claims() == []
    assert _call("claims_claim_tool", {"session": "a", "intent": "x", "paths": ["src/a.py"], "cwd": "C:/repo"})["ok"]


def test_now_state_tool_returns_the_open_work_its_instructions_promise(tmp_path):
    from atlas_plus.mcp.memory_server import server
    from atlas_plus.tickets import store as tickets

    assert "open" in server._instructions() and "now_state_tool" in server._instructions()
    made = tickets.create_ticket(title="Wire the claims board", project="atlas")
    tickets.update_ticket_status(made.id, "in-progress")
    tickets.create_ticket(title="Later", project="atlas")
    store.claim("keeper2", "web view", ["C:/repo/src/web/**"])
    store.note("keeper2", "looper", "done soon")
    state = _call("now_state_tool", {"zones": ["UTC"], "session": "looper"})
    assert state["zones"][0]["key"] == "UTC"                      # still the clock
    work = state["open_work"]
    assert [c["session"] for c in work["claims"]] == ["keeper2"]
    assert [n["text"] for n in work["notes_for_you"]] == ["done soon"]
    assert [t["id"] for t in work["tickets"]["in_progress"]] == [made.id]
    assert work["tickets"]["todo_by_project"] == {"atlas": 1} and work["tickets"]["todo_total"] == 1
    clock_only = _call("now_state_tool", {"zones": ["UTC"], "work": False})
    assert "open_work" not in clock_only and "as_of_utc" in clock_only


def test_the_clock_is_answered_when_the_board_cannot_be_read(tmp_path, monkeypatch):
    from atlas_plus.mcp.memory_server.tools import now_state as ns

    broken = tmp_path / "not-a-db" / "claims.sqlite"
    broken.parent.mkdir()
    broken.write_bytes(b"this is not a database" * 100)
    monkeypatch.setenv("ATLAS_CLAIMS_DB", str(broken))
    work = ns.open_work("a")
    assert work["claims"] == [] and "could not be read" in work["error"]
    assert "tickets" in work
