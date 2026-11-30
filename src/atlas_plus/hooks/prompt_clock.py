"""UserPromptSubmit hook: inject a fresh world-clock line every turn.

Refresh-on-event, not on a timer. The model does not watch a clock; it
reads context only at specific moments. This hook fires at exactly one
of those moments -- the instant the user submits a prompt and the model
is about to reason -- and prepends a freshly-computed world-clock line
to the turn's context. So the model's sense of "now" never goes stale
mid-session, without any background job or cache.

It is pure compute (stdlib zoneinfo via the now_state sensor), emits a
single line, and never blocks: any failure exits 0 silently so a hook
problem can never wedge a prompt. See research/atlas-perception-layer.md.

Claude Code injects this script's stdout into the prompt context.
"""

from __future__ import annotations

import sys


def _renew_claims() -> None:
    """Heartbeat for the claims board: a session that sends a prompt is alive, so its own claims
    move a full lease ahead. Only when a board file exists (nothing is created) and the hook was
    handed a session id. Prints nothing, never raises."""
    try:
        from atlas_plus.coord import store
        if not store.db_path().is_file():
            return
        from atlas_plus.hooks.scope import read_payload
        payload = read_payload(timeout=0.5)
        sid = store._name(payload.get("session_id") if isinstance(payload, dict) else "")
        if sid:
            store.renew(sid)
    except Exception:  # noqa: BLE001 - never block a prompt
        return


def main() -> None:
    _renew_claims()
    try:
        from atlas_plus.mcp.memory_server.tools.now_state import world_clock_line
        line = world_clock_line()
    except Exception:
        return
    if line:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Never block a prompt -- fail silently.
        print(f"# [sextant prompt-clock] error: {e}", file=sys.stderr)
        sys.exit(0)
