"""Sweep 42 AG142 (SEX-053, AG140 F5): a tool that fails says so on the wire.

Sixteen tools returned an `"error"` payload with isError false, so a client that shows only the
flag reported success. The registration wrapper in server.py now flags such a result and keeps
its text and structured content exactly as before; the module-level tool functions keep
returning the dict (the CLI, verify, the dashboard and the tests call them in-process).

Every case runs the real server over stdio in a child interpreter (sys.executable, the way
`sextant verify` starts it) and talks JSON-RPC to it. The same file passes on mcp 1.x and 2.x.
"""

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

import pytest

_SRC = str(Path(__file__).resolve().parents[1] / "src")

# tool -> arguments that drive its plain failure (an "error" payload).
FAILURES = {
    "memory_read_tool": {"path": "reference/no-such-note.md"},
    "memory_frontmatter_tool": {"path": "reference/no-such-note.md"},
    "memory_remember_tool": {"scope": "bogus:x", "fact": "a fact"},
    "memory_remember_tool_v2": {"scope": "bogus:x", "fact": "a fact"},
    "memory_confirm_tool": {"path": "reference/no-such-note.md"},
    "memory_anti_remember_tool": {"scope": "bogus:x", "reject_pattern": "x"},
    "tickets_create_tool": {"project": "demo", "title": ""},
    "tickets_status_tool": {"ticket_id": "NOPE-999", "status": "done"},
    "personas_adopt_tool": {"name": "no-such-persona"},
    "skills_invoke_tool": {"name": "no-such-skill"},
    "project_state_tool": {"name": "no-such-project"},
    "claims_claim_tool": {"session": "", "intent": "edit", "paths": ["/srv/demo/a.txt"]},
    "claims_renew_tool": {"session": ""},
    "claims_release_tool": {"session": ""},
    "claims_note_tool": {"session": ""},
    "budget_preflight_tool": {"size": "gigantic"},
    "research_search_tool": {"query": "anything"},
    "temporal_build_tool": {"source": "no-such-source"},
    "memory_remember_decision_tool": {"title": "", "decision": ""},
}

# tool -> arguments of a call that answers without failing: never flagged.
ANSWERS = {
    "memory_read_tool": {"path": "reference/kettle.md"},
    "memory_list_tool": {"prefix": "no-such-folder"},
    "memory_search_tool": {"query": "zzqqxxnomatch"},
    "memory_list_confirmed_tool": {},
    "memory_anti_list_tool": {},
    "memory_topics_tool": {},
    "tickets_list_tool": {},
    "personas_list_tool": {},
    "skills_list_tool": {},
    "memory_health": {},
    "temporal_search_tool": {"query": "kettle"},
    "temporal_entities_tool": {},
    "memory_list_decisions_tool": {},
    "claims_who_tool": {},
}


class _Client:
    def __init__(self, tmp: Path):
        mem = tmp / "memory"
        (mem / "reference").mkdir(parents=True)
        (mem / "reference" / "kettle.md").write_text(
            "---\ntitle: kettle\n---\nThe kettle descales on Sundays.\n", encoding="utf-8")
        for name in ("workspace", "state"):
            (tmp / name).mkdir()
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ATLAS_", "SEXTANT_")) and k != "RESEARCH_API_KEY"}
        env.update({
            "ATLAS_WORKSPACE_ROOT": str(tmp / "workspace"), "ATLAS_STATE_DIR": str(tmp / "state"),
            "ATLAS_MEMORY_ROOT": str(mem), "ATLAS_SEMANTIC_SEARCH": "off",
            "ATLAS_EMBED_URL": "http://127.0.0.1:9", "ATLAS_BRAIN_URL": "http://127.0.0.1:9",
            "ATLAS_RESEARCH_API_URL": "http://127.0.0.1:9", "PYTHONIOENCODING": "utf-8",
            "PYTHONPATH": _SRC + os.pathsep + os.environ.get("PYTHONPATH", ""),
        })
        self.err = open(tmp / "server.stderr", "wb")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "atlas_plus.mcp.memory_server.server", "--stdio"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, env=env, cwd=str(tmp))
        self.lines: queue.Queue = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        self.nid = 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "ag142-test", "version": "0"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _pump(self):
        for line in self.proc.stdout:
            self.lines.put(line)

    def send(self, msg):
        self.proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def rpc(self, method, params):
        self.nid += 1
        self.send({"jsonrpc": "2.0", "id": self.nid, "method": method, "params": params})
        while True:
            reply = json.loads(self.lines.get(timeout=120))
            if reply.get("id") == self.nid:
                return reply

    def call(self, tool, args):
        reply = self.rpc("tools/call", {"name": tool, "arguments": args})
        assert "result" in reply, reply
        return reply["result"]

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=20)
        except Exception:
            self.proc.kill()
            self.proc.wait(timeout=20)
        finally:
            self.err.close()


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    c = _Client(tmp_path_factory.mktemp("ag142"))
    yield c
    c.close()


def _payload(result: dict) -> dict:
    text = next(c["text"] for c in result["content"] if c.get("type") == "text")
    return json.loads(text)


def test_every_listed_tool_exists(client):
    names = {t["name"] for t in client.rpc("tools/list", {})["result"]["tools"]}
    missing = (set(FAILURES) | set(ANSWERS)) - names
    assert not missing, missing


@pytest.mark.parametrize("tool", sorted(FAILURES))
def test_a_failure_is_flagged_and_keeps_its_payload(client, tool):
    result = client.call(tool, FAILURES[tool])
    assert result.get("isError") is True, result
    payload = _payload(result)
    assert isinstance(payload.get("error"), str) and payload["error"].strip(), payload
    # The structured content is the same payload the text carries (what a 2025-06 client reads).
    if result.get("structuredContent") is not None:
        assert result["structuredContent"] == payload


@pytest.mark.parametrize("tool", sorted(ANSWERS))
def test_an_answer_is_not_flagged(client, tool):
    result = client.call(tool, ANSWERS[tool])
    assert not result.get("isError"), result


def test_a_refused_claim_is_an_answer_not_a_failure(client):
    path = "/srv/demo/held.txt"
    first = _payload(client.call("claims_claim_tool", {"session": "lane-a", "intent": "edit", "paths": [path]}))
    assert first.get("ok") is True, first
    result = client.call("claims_claim_tool", {"session": "lane-b", "intent": "edit", "paths": [path]})
    payload = _payload(result)
    assert payload.get("refused") is True and payload.get("holders"), payload
    assert not result.get("isError"), result


def test_the_in_process_function_still_returns_the_dict(monkeypatch, tmp_path):
    mem = tmp_path / "memory"
    mem.mkdir()
    monkeypatch.setenv("ATLAS_MEMORY_ROOT", str(mem))
    from atlas_plus.mcp.memory_server import server
    out = server.memory_read_tool("reference/no-such-note.md")
    assert isinstance(out, dict) and out["error"] == "not found"
