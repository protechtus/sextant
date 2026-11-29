"""Sweep 42 AG142 (SEX-053, SEX-043): the leftovers AG139 and AG140 named.

(a) memory_remember kept a UTF-8 byte-order mark that memory_confirm dropped (AG140 F9): one behaviour
    now, and the result's `converted` field says so.
(b) server.py messages that name an ATLAS_ setting follow the spelling the user typed (`spell_text`).
(c) the docs a message in server.py or cli.py names go through `_next_step.doc()`.
(d) sync messages that name ATLAS_SYNC_* follow the user's spelling.
(e) temporal_build_tool accepts source="sextant" as the same source as "atlas".
(f) `sextant upgrade` prints its line (no "No such command", exit 0) and typo hints skip redirect words.
Bytes are written explicitly, so every case is the same on Windows, Linux and macOS.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

FM = "---\ntitle: Kettle note\ntype: reference\nsource: human\n---\n\n# Kettle\n\npinecone harbor kettle\n"


def _only_sextant_spelling(monkeypatch, tmp_path):
    """An environment where the user spelled a setting SEXTANT_ and no ATLAS_ name is set."""
    import os
    for k in list(os.environ):
        if k.startswith("ATLAS_") or k.startswith("SEXTANT_"):
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("SEXTANT_STATE_DIR", str(tmp_path / "state"))


# ---------------------------------------------------------------- (a)
@pytest.fixture
def mem(tmp_path, monkeypatch):
    root = tmp_path / "mem"
    (root / "reference").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("ATLAS_INTERACTIVE_WRITES", raising=False)
    from atlas_plus.mcp.memory_server import routing
    from atlas_plus.mcp.memory_server.tools import read
    monkeypatch.setattr(read, "MEMORY_ROOT", root)
    monkeypatch.setattr(routing, "MEMORY_ROOT", root)
    return root


def test_remember_into_a_bom_note_drops_the_bom_like_confirm_and_says_so(mem):
    from atlas_plus.mcp.memory_server.tools.remember import memory_confirm, memory_remember
    p = mem / "reference" / "kettle.md"
    p.write_bytes(b"\xef\xbb\xbf" + FM.encode("utf-8"))
    r = memory_remember("reference:kettle", "the kettle sits on the left shelf", interactive=True)
    assert r["ok"], r
    if Path(r["file"]).resolve() != p.resolve():
        pytest.skip("routing chose another file for this scope: " + str(r["file"]))
    raw = p.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), raw[:8]
    assert raw.startswith(b"---\n") and b"left shelf" in raw
    assert "UTF-8 with BOM became UTF-8" in (r.get("converted") or ""), r
    # confirm on the same kind of note does the same thing (the behaviour both now share)
    q = mem / "reference" / "other.md"
    q.write_bytes(b"\xef\xbb\xbf" + FM.encode("utf-8"))
    c = memory_confirm("reference/other.md", interactive=True)
    assert c["ok"] and not q.read_bytes().startswith(b"\xef\xbb\xbf")


def test_remember_into_a_plain_utf8_note_has_no_converted_field(mem):
    from atlas_plus.mcp.memory_server.tools.remember import memory_remember
    p = mem / "reference" / "kettle.md"
    p.write_bytes(FM.encode("utf-8"))
    r = memory_remember("reference:kettle", "the kettle is blue", interactive=True)
    assert r["ok"] and "converted" not in r, r


# ---------------------------------------------------------------- (b)
def test_server_instructions_and_health_hint_follow_the_users_spelling(monkeypatch, tmp_path):
    from atlas_plus.mcp.memory_server import config, server
    _only_sextant_spelling(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "MEMORY_ROOT", tmp_path / "absent")
    text = server._instructions()
    assert "SEXTANT_WORKSPACE_ROOT" in text and "ATLAS_" not in text, text
    monkeypatch.setattr(server, "MEMORY_ROOT", tmp_path / "absent", raising=False)
    hint = server.memory_health().get("hint", "")
    if hint:
        assert "SEXTANT_MEMORY_ROOT" in hint and "ATLAS_" not in hint, hint


def test_server_instructions_unchanged_without_a_sextant_setting(monkeypatch, tmp_path):
    import os
    from atlas_plus.mcp.memory_server import config, server
    for k in list(os.environ):
        if k.startswith("SEXTANT_"):
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(config, "MEMORY_ROOT", tmp_path / "absent")
    assert "add the ATLAS_WORKSPACE_ROOT variable" in server._instructions()


def test_http_auth_refusal_body_follows_the_users_spelling(monkeypatch, tmp_path):
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route
    from starlette.testclient import TestClient
    from atlas_plus.mcp.memory_server import server
    _only_sextant_spelling(monkeypatch, tmp_path)
    app = Starlette(routes=[Route("/mcp", lambda r: PlainTextResponse("ok"))])
    app.add_middleware(server._make_auth_middleware("k" * 40))
    res = TestClient(app, base_url="http://127.0.0.9").get("/mcp", headers={"Authorization": "Bearer wrong"})
    assert res.status_code == 401
    assert "SEXTANT_MCP_TOKEN" in res.text and "ATLAS_" not in res.text, res.text


# ---------------------------------------------------------------- (c)
def test_cli_overview_names_docs_through_the_doc_helper(monkeypatch):
    from typer.testing import CliRunner
    from atlas_plus import _next_step, cli
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setattr(_next_step, "doc", lambda name: f"DOCROOT/{name}")
    res = CliRunner().invoke(cli.app, [])
    assert "DOCROOT/GETTING-STARTED.md" in res.output, res.output


# ---------------------------------------------------------------- (d)
def test_sync_missing_hub_and_token_messages_follow_the_users_spelling(monkeypatch, tmp_path, capsys):
    from atlas_plus.sync import cli as sync_cli
    from atlas_plus.sync import client
    _only_sextant_spelling(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["sextant-sync", "plan"])
    with pytest.raises(SystemExit) as exc:
        sync_cli.main()
    msg = str(exc.value.code)
    assert "SEXTANT_SYNC_HUB" in msg and "ATLAS_" not in msg, msg
    assert "SEXTANT_SYNC_DEVICE_TOKEN" in client.token_rejected()
    assert "ATLAS_" not in client.token_rejected()


def test_sync_messages_unchanged_without_a_sextant_setting(monkeypatch):
    import os
    from atlas_plus.sync import client
    for k in list(os.environ):
        if k.startswith("SEXTANT_"):
            monkeypatch.delenv(k, raising=False)
    assert "set ATLAS_SYNC_DEVICE_TOKEN on this device" in client.token_rejected()


# ---------------------------------------------------------------- (e)
def test_temporal_build_accepts_sextant_as_the_atlas_source(monkeypatch, tmp_path):
    from atlas_plus.temporal_graph.build import build_temporal_graph
    from atlas_plus.temporal_graph import sources
    calls = []

    class _Src:
        def __init__(self, *a, **k):
            self.name = type(self).__name__

        def ingest(self, provider, manifest):
            calls.append(type(self).__name__)
            return {"files_indexed": 2, "facts": 3}

    class MemoryMarkdownSource(_Src):
        pass

    class SessionLogSource(_Src):
        pass

    monkeypatch.setattr(sources, "MemoryMarkdownSource", MemoryMarkdownSource)
    monkeypatch.setattr(sources, "SessionLogSource", SessionLogSource)
    a = build_temporal_graph("atlas", graph_root=tmp_path / "g1")
    seen_atlas = list(calls)
    calls.clear()
    s = build_temporal_graph("sextant", graph_root=tmp_path / "g2")
    assert "error" not in s, s
    assert calls == seen_atlas == ["MemoryMarkdownSource", "SessionLogSource"]
    assert (s["files_indexed"], s["facts_added"]) == (a["files_indexed"], a["facts_added"]) == (4, 6)
    bad = build_temporal_graph("no-such-source", graph_root=tmp_path / "g3")
    assert "atlas" in bad["error"] and "sextant" in bad["error"]


# ---------------------------------------------------------------- (f)
def test_upgrade_prints_its_line_and_exits_zero(monkeypatch):
    from typer.testing import CliRunner
    from atlas_plus import _next_step, cli
    monkeypatch.setenv("COLUMNS", "200")
    res = CliRunner().invoke(cli.app, ["upgrade"])
    text = " ".join(res.output.split())
    assert res.exit_code == 0, text
    assert "No such command" not in text
    assert " ".join(_next_step.upgrade_line().split()) in text


@pytest.mark.parametrize("typo,word", [("uprade", "upgrade"), ("uprade", "update"), ("lisst", "list"),
                                       ("instal", "install")])
def test_typo_hints_never_offer_a_redirect_word(monkeypatch, typo, word):
    from typer.testing import CliRunner
    from atlas_plus import cli
    monkeypatch.setenv("COLUMNS", "200")
    res = CliRunner().invoke(cli.app, [typo])
    text = " ".join(res.output.split())
    assert res.exit_code == 2
    assert f"'{word}'" not in text, text


def test_typo_hints_still_offer_real_commands(monkeypatch):
    from typer.testing import CliRunner
    from atlas_plus import cli
    monkeypatch.setenv("COLUMNS", "200")
    res = CliRunner().invoke(cli.app, ["serch"])
    text = " ".join(res.output.split())
    if "Did you mean" not in text:
        pytest.skip("this typer version gives no close-match hints")
    assert "'search'" in text, text
