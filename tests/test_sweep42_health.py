"""Sweep 42 (ticket SEX-043, lane AG139's item 5): the MCP server's /health body names the product, additively.

A fresh user's first HTTP check printed {"status":"ok","service":"atlas-mcp"}: the old name and nothing else.
An installed user's uptime monitor may match that text, so both old pairs stay exactly as they were and a new
key says which product answers. Both builds of the HTTP app are held: with a bearer token and without one.
"""
from __future__ import annotations

import importlib

import pytest


def _server():
    return importlib.import_module("atlas_plus.mcp.memory_server.server")


@pytest.mark.parametrize("token", ["k" * 40, ""], ids=["with-token", "no-auth"])
def test_health_names_the_product_and_keeps_what_monitors_match(monkeypatch, token):
    starlette_testclient = pytest.importorskip("starlette.testclient")
    monkeypatch.delenv("ATLAS_MCP_HOST", raising=False)
    monkeypatch.delenv("ATLAS_MCP_ALLOWED_HOSTS", raising=False)
    monkeypatch.setenv("ATLAS_NTFY_URL", "http://127.0.0.1:9")
    app = _server()._build_http_app(token)
    # No `with`: the route is answered by middleware, and the SDK's session manager can start only once
    # in a process (another test in the same run owns that start).
    client = starlette_testclient.TestClient(app, base_url="http://127.0.0.1:9651")
    resp = client.get("/health")  # no Authorization header: the liveness route needs none
    assert resp.status_code == 200
    body = resp.json()
    assert body["product"] == "sextant"
    assert body["status"] == "ok" and body["service"] == "atlas-mcp"  # unchanged for existing monitors
    assert '"status":"ok","service":"atlas-mcp"' in resp.text  # the exact text a keyword check greps for
