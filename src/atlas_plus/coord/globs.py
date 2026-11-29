"""Path and glob handling for the claims board: one normal form, and "could these two overlap?".

The normal form is what makes `src\\Web\\app.py`, `SRC/web/app.py` and `./src/web/../web/app.py` the same
claim on Windows. The rules are applied the same way on every system so a claims file means one thing
wherever it is read:

- backslashes become forward slashes;
- a relative path is joined to the claiming session's working directory;
- `.` and `..` segments are folded, doubled slashes collapse;
- a trailing slash says "this folder and everything in it" and is kept as `/**`;
- a Git Bash drive path (`/c/Work/x`) becomes `c:/Work/x` when a drive letter is plausible (on Windows);
- comparison is case-insensitive everywhere (on a case-sensitive file system two names that differ
  only in case are treated as one: a refused claim costs a question, a missed overlap costs work).

Overlap is conservative: when the answer is not certain it is "yes". A claim on a folder covers
everything under it, so it overlaps a claim on a file inside it. A folder is a last name without an
extension (`src/web`, `.memory`, `exec*`) or anything written with a trailing slash (`v1.2/`); a last
name with an extension (`app.py`, `*.md`) is a file and covers only itself. Without that line a claim
on `src/**/*.py` would meet a claim on `src/notes.md` (as if `notes.md` were a folder of `.py` files).
"""

from __future__ import annotations

import os
import re
from functools import lru_cache

_DRIVE = re.compile(r"^[A-Za-z]:(/|$)")
_BASH_DRIVE = re.compile(r"^/([A-Za-z])(/|$)")
_WILD = frozenset("*?[")


def _is_abs(p: str) -> bool:
    return p.startswith("/") or bool(_DRIVE.match(p))


def _slashes(p: str, windows: bool | None = None) -> str:
    p = p.strip().replace("\\", "/")
    if windows is None:
        windows = os.name == "nt"
    if windows:
        m = _BASH_DRIVE.match(p)
        if m and not p.startswith("//"):
            p = f"{m.group(1)}:/" + p[m.end():]
    return p


def normalize(pattern: str, cwd: str = "", windows: bool | None = None) -> str:
    """The normal form of a path or glob (see the module text). `cwd` anchors a relative one; an
    empty `cwd` leaves a relative pattern relative (it then only overlaps other relative ones)."""
    p = _slashes(pattern, windows)
    if not p:
        return ""
    if not _is_abs(p) and cwd:
        base = _slashes(cwd, windows).rstrip("/")
        p = f"{base}/{p}"
    folder = p.endswith("/")
    unc = p.startswith("//")
    lead = "//" if unc else ("/" if p.startswith("/") else "")
    out: list[str] = []
    for seg in p.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            # never climb above a drive or the root; a `..` after a wildcard is kept as it is
            if out and out[-1] != ".." and not _DRIVE.match(out[-1] + "/") and not (_WILD & set(out[-1])):
                out.pop()
            elif not lead and not (out and _DRIVE.match(out[0] + "/")):
                out.append(seg)
            continue
        out.append(seg)
    if folder and out and out[-1] != "**":
        out.append("**")
    return (lead + "/".join(out)).casefold()


def _segments(norm: str) -> tuple[str, ...]:
    """The pattern's segments, with `**` added when its last name is a folder (see the module text)."""
    segs = tuple(s for s in norm.split("/") if s)
    if segs and segs[-1] != "**" and "." not in segs[-1][1:]:
        segs += ("**",)
    return segs


@lru_cache(maxsize=4096)
def _seg_overlap(a: str, b: str) -> bool:
    """Can one file name match both single-segment patterns? `*` and `?` are worked out exactly;
    a character class (`[...]`) is answered "yes"."""
    if a == b:
        return True
    if "[" in a or "[" in b:
        return True
    la, lb = len(a), len(b)

    @lru_cache(maxsize=None)
    def f(i: int, j: int) -> bool:
        if i == la and j == lb:
            return True
        if i < la and a[i] == "*":
            return f(i + 1, j) or (j < lb and f(i, j + 1))
        if j < lb and b[j] == "*":
            return f(i, j + 1) or (i < la and f(i + 1, j))
        if i == la or j == lb:
            return False
        if a[i] == "?" or b[j] == "?" or a[i] == b[j]:
            return f(i + 1, j + 1)
        return False

    return f(0, 0)


def overlap(a: str, b: str) -> bool:
    """Could one path fall under both normalized patterns? A folder pattern also covers everything
    below it, and `**` stands for any number of folders."""
    if not a or not b:
        return False
    sa = _segments(a)
    sb = _segments(b)
    # a drive or root on one side only never meets a relative pattern on the other
    if _is_abs(a) != _is_abs(b):
        return False
    if a.startswith("//") != b.startswith("//"):
        return False
    la, lb = len(sa), len(sb)

    @lru_cache(maxsize=None)
    def g(i: int, j: int) -> bool:
        if i == la and j == lb:
            return True
        if i < la and sa[i] == "**":
            return g(i + 1, j) or (j < lb and g(i, j + 1))
        if j < lb and sb[j] == "**":
            return g(i, j + 1) or (i < la and g(i + 1, j))
        if i == la or j == lb:
            return False
        return _seg_overlap(sa[i], sb[j]) and g(i + 1, j + 1)

    return g(0, 0)


def any_overlap(mine: list[str], theirs: list[str]) -> list[tuple[str, str]]:
    """Every (mine, theirs) pair that overlaps."""
    return [(m, t) for m in mine for t in theirs if overlap(m, t)]
