"""Coordination between concurrent agent sessions: a claims board.

A session says what it holds (paths, a lane or a ticket) before it edits, and any other session can
ask who holds a file in one call. Claims are leases: a session that died stops blocking when its
lease runs out. Sessions can also leave each other a short note that the reader acknowledges.

Design: docs/SESSION-CLAIMS-DESIGN-2026-11.md. Everything here is the standard library only.
"""

from __future__ import annotations

from .store import (  # noqa: F401
    DEFAULT_LEASE_S,
    MAX_LEASE_S,
    ack,
    check,
    claim,
    db_path,
    inbox,
    list_claims,
    note,
    open_work,
    release,
    renew,
    sent,
    session_from_env,
)
