"""Claims board MCP tools: claim, renew, release, who holds what, notes between sessions.

One MCP server can serve several sessions at once (the HTTP transport), so the server cannot know
which session is calling: every tool that acts for a session takes its name as an argument. The
server's working directory is not the agent's either, so paths are absolute, or `cwd` says what a
relative one is relative to.
"""

from __future__ import annotations

from atlas_plus.coord import globs as _globs
from atlas_plus.coord import store as _store

_NEED_SESSION = ("give session=<your session's name>: a short label you pick once and reuse for every "
                 "claims call (in Claude Code, the CLAUDE_CODE_SESSION_ID of your shell works).")


def _relative(paths: list[str]) -> list[str]:
    return [p for p in paths if p.strip() and not _globs._is_abs(_globs._slashes(p))]


def claims_claim(
    session: str,
    intent: str,
    paths: list[str] | None = None,
    lane: str = "",
    cwd: str = "",
    shared: bool = False,
    lease_minutes: int = 0,
    host: str = "",
) -> dict:
    if not (session or "").strip():
        return {"ok": False, "error": _NEED_SESSION}
    paths = [p for p in (paths or []) if isinstance(p, str)]
    rel = _relative(paths)
    if rel and not cwd.strip():
        return {"ok": False, "error": f"relative paths need cwd (the folder they are relative to): {rel[:5]}"}
    return _store.claim(session, intent, paths, lane, cwd=cwd.strip() or "/", host=host or None, shared=shared,
                        lease_s=lease_minutes * 60 if lease_minutes and lease_minutes > 0 else None)


def claims_renew(session: str, claim_id: str = "", lease_minutes: int = 0) -> dict:
    if not (session or "").strip():
        return {"ok": False, "error": _NEED_SESSION}
    return _store.renew(session, claim_id, lease_s=lease_minutes * 60 if lease_minutes and lease_minutes > 0 else None)


def claims_release(session: str, claim_id: str = "") -> dict:
    if not (session or "").strip():
        return {"ok": False, "error": _NEED_SESSION}
    return _store.release(session, claim_id)  # never force: an agent releases only what it holds


def claims_who(path: str = "", session: str = "", cwd: str = "") -> dict:
    out = _store.open_work(session)
    if path.strip():
        if _relative([path]) and not cwd.strip():
            out["check"] = {"path": path, "error": "a relative path needs cwd (the folder it is relative to)."}
        else:
            try:
                out["check"] = _store.check(path, cwd=cwd.strip() or "/", session=session)
            except Exception as e:  # noqa: BLE001
                out["check"] = {"path": path, "error": f"the claims board could not be read: {e}"}
        if out["check"].get("error") and not out.get("error"):
            # the question about the path could not be answered: the call failed (isError on the
            # wire), the board's claims still come back beside it
            out["error"] = out["check"]["error"]
    return out


def claims_note(session: str, to: str = "", text: str = "", ack: str = "") -> dict:
    if not (session or "").strip():
        return {"ok": False, "error": _NEED_SESSION}
    if ack.strip():
        return _store.ack(session, ack)
    return _store.note(session, to, text)
