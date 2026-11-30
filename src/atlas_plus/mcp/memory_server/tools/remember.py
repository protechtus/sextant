"""P3-T2/T5: memory_remember MCP tool -- opt-in fact writing to .memory/.

Optional git autocommit: set ATLAS_MEMORY_AUTOCOMMIT=on to automatically
`git add <file> && git commit` after every successful memory_remember write.
Requires .memory/ to be a git repository. Failures are logged and ignored --
the remember tool always succeeds regardless of git status.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
from pathlib import Path
from typing import Optional

from atlas_plus.autonomous import require_autonomous_writes

from ..config import MEMORY_ROOT
from ..routing import _NO_FM_CONFIRM, _scrub_controls, append_fact, confirm_fact, resolve_target
from ..versioning import version_before_write
from atlas_plus._readahead import read_note_text

log = logging.getLogger("atlas.mcp.remember")


def _has_conflict_markers(path: Path) -> bool:
    try:
        head = read_note_text(path, "utf-8-sig")
    except OSError:
        return False
    from ..routing import has_conflict_markers
    return has_conflict_markers(head)


def _routing_root():
    from .. import routing as _routing
    return _routing.MEMORY_ROOT


_UNMERGED_CACHE: dict = {"at": float("-inf"), "paths": frozenset()}


def _is_unmerged(target: Path) -> bool:
    """True when git holds this path as unmerged (status UU/AA/UD/DU). The list is cached for two seconds
    per process so a burst of writes costs one `git ls-files -u` (AG57)."""
    import time as _time
    root = Path(_routing_root())  # the writer's root, not the import-time constant (MN49)
    if not (root / ".git").exists():
        return False
    now = _time.monotonic()
    try:
        _imt = (root / ".git" / "index").stat().st_mtime_ns  # a merge rewrites the index: the 2 s cache accepted writes to a fresh UD path (AG70)
    except OSError:
        _imt = 0
    if now - _UNMERGED_CACHE["at"] > 2.0 or _UNMERGED_CACHE.get("root") != str(root) or _UNMERGED_CACHE.get("imt") != _imt:
        try:
            from atlas_plus import gitsafe as _gs
            out = _gs.run(["-c", "core.quotePath=false", "ls-files", "-u", "-z"], root, timeout=5).stdout  # gitsafe: a corpus repo's core.fsmonitor must never run (AG61); never the server's stdin (MN53)
            paths = frozenset(e.split("\t", 1)[1] for e in out.split("\0") if "\t" in e)
        except Exception:  # noqa: BLE001
            paths = frozenset()
        _UNMERGED_CACHE.update(at=now, paths=paths, root=str(root), imt=_imt)
    if not _UNMERGED_CACHE["paths"]:
        return False
    try:
        rel = target.resolve().relative_to(root.resolve()).as_posix()
    except Exception:  # noqa: BLE001
        return False
    hit = rel in _UNMERGED_CACHE["paths"]
    if hit:
        _UNMERGED_CACHE["at"] = float("-inf")  # a refusal re-checks git on the next call: `git add` then a write within two seconds was refused again (MN53)
    return hit


import contextlib as _contextlib


@_contextlib.contextmanager
def _autocommit_lock(git_meta: Path, timeout: float = 30.0, stale: float = 120.0):
    """One autocommit at a time per corpus repo, across processes (AG70: two stdio servers, an HTTP server and the CLI raced
    git's own index.lock). A lock whose owner pid is gone, or older than `stale`, is broken."""
    import random as _random
    import time as _time
    from atlas_plus.summarizer import renderer as _r  # the summarizer lock's AG67 fixes, applied to this sibling (MN61)
    lock = git_meta / "sextant-autocommit.lock"
    deadline = _time.monotonic() + timeout
    held = False
    denied_since = None
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                seen = lock.read_text(encoding="ascii", errors="replace").strip()
                age = _time.time() - lock.stat().st_mtime

                def _judge():
                    try:
                        a = _time.time() - lock.stat().st_mtime
                    except OSError:
                        return False
                    return a > stale or _r._lock_owner_dead(lock) or (not seen and a > 5.0)

                if age > stale or _r._lock_owner_dead(lock) or (not seen and age > 5.0):
                    # re-checked under `<lock>.break`: two waiters judged one dead owner and the second unlinked the
                    # lock the first had just taken (MN61: 1-3 overlapping holders per round of 12 writers)
                    _r._break_lock(lock, seen, _judge)
            except OSError:
                pass
        except PermissionError:
            # Windows: the last holder's unlink is pending while a waiter reads the pid; this wrote unlocked (MN61). A
            # denial that lasts 2 s is a read-only .git, not a pending delete: proceed as before.
            denied_since = denied_since or _time.monotonic()
            if _time.monotonic() - denied_since > 2.0:
                held = None
                break
        except OSError:
            held = None  # no lock possible (read-only .git): proceed as before
            break
        else:
            try:
                os.write(fd, str(os.getpid()).encode())
            finally:
                os.close(fd)
            held = True
            break
        if _time.monotonic() > deadline:
            break
        _time.sleep(0.03 + _random.random() * 0.07)  # jitter: a fixed 50 ms poll starved waiters past 30 s (MN61)
    try:
        yield held is not False
    finally:
        if held:
            try:
                if lock.read_text(encoding="ascii", errors="replace").strip() == str(os.getpid()):
                    _r._unlink_retry(lock)  # a swallowed failed unlink left a live server's lock: 30 s waits (MN61)
            except OSError:
                pass


def _git_autocommit(file_path: Path, scope: str, memory_root: Path = MEMORY_ROOT) -> str:
    """Stage and commit a single .memory/ file if ATLAS_MEMORY_AUTOCOMMIT=on.

    Runs `git -C <memory_root> add <relative>` then `git -C <memory_root> commit -m ...`.
    Non-fatal: any error is logged at DEBUG level and silently ignored.
    Uses a 5-second timeout per subprocess call to avoid blocking the MCP server.
    """
    if os.environ.get("ATLAS_MEMORY_AUTOCOMMIT", "off").lower() not in ("on", "1", "true"):
        return ""
    git_meta = memory_root / ".git"
    if any((git_meta / m).exists() for m in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")):
        log.debug("Memory autocommit skipped: a merge is open in %s (resolve it first)", memory_root)  # MN27
        return f"not auto-committed: a merge is open in {memory_root}; commit after you resolve it"  # the skip was silent (AG57)
    try:
        rel = str(file_path.relative_to(memory_root)).replace("\\", "/")
        git_dir = str(memory_root)
        # Stage the specific file only -- do not `git add .` to avoid capturing secrets
        # Hardened: --no-verify skips only pre-commit/commit-msg; post-commit, fsmonitor and
        # filters still ran from a repo config a sync peer could rewrite (round-B N-J 2026-11-09).
        from atlas_plus import gitsafe
        with _autocommit_lock(git_meta) as _held:  # concurrent writers raced git's own index.lock; a killed commit left it behind (AG70)
            if not _held:
                return f"not auto-committed: another writer held {git_meta / 'sextant-autocommit.lock'} for 30 s; commit {rel} by hand"
            if (git_meta / "index.lock").exists():
                return (f"not auto-committed: {git_meta / 'index.lock'} exists (another git command is running, or one was killed); "
                        "if no git is running, remove that file and commit by hand")
            gitsafe.run(["-C", git_dir, "add", "--", rel], None, timeout=30, text=False)
            msg = f"Sextant auto-commit: {scope} [{file_path.name}]"
            # `-- rel` commits THIS file only: a bare commit took the whole index, so a file the user had staged by hand was
            # committed under Sextant's message (AG70). The 30 s timeout: a 5 s kill left index.lock and HEAD.lock behind.
            result = gitsafe.run(["-C", git_dir, "commit", "-m", msg, "--no-verify", "--", rel], None, timeout=30)
        if result.returncode == 0:
            log.debug("Memory autocommit: %s", rel)
        elif any(s in (result.stdout + result.stderr) for s in ("nothing to commit", "no changes added", "nothing added to commit")):
            # `nothing added to commit but untracked files present`: a peer's `commit -- rel` already took this write (MN61)
            log.debug("Memory autocommit: nothing new to commit for %s", rel)
        else:
            _lines = [ln for ln in (result.stderr or result.stdout).strip().splitlines() if ln.strip()]
            _why = [ln for ln in _lines if ln.startswith(("fatal:", "error:"))][:1] or _lines[-1:]  # not `On branch main` (MN61)
            log.debug("Memory autocommit failed for %s: %s", rel, _why)
            return f"not auto-committed: git said {(_why[0] if _why else 'nothing')[:160]!r}"  # the failure was silent (AG70)
    except Exception as exc:
        log.debug("Memory autocommit error: %s", exc)
        return f"not auto-committed: {type(exc).__name__}: {str(exc)[:160]}"
    return ""

# Minimum Jaccard overlap to flag as a possible duplicate
_DUP_THRESHOLD = 0.45
# Stopwords excluded from duplicate-detection token comparison
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "are", "have", "from",
    "not", "use", "used", "using", "will", "been", "into", "over", "when",
    "what", "which", "such", "more", "than", "also", "any", "all", "its",
    "our", "your", "should", "always", "never", "can", "may", "must", "was",
}


_CJK_RE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]")


def _hint_tokens(s: str) -> set[str]:
    """Duplicate-hint tokens: Latin words (4+, no stopwords) and CJK bigrams, so a repeated
    Japanese fact gets the same hint an English one does (MN23)."""
    try:  # every script, folded like search (the snippet it is compared with is folded and bracketed): MN68
        import unicodedata as _ud
        from ..fts import _dup_fold as _df, _fold_marks as _fm, _recompose as _rc
        s = _df(_fm(_rc(_ud.normalize("NFKC", s)))).casefold().replace("[", " ").replace("]", " ")  # prefixes too (AG89)
    except Exception:  # noqa: BLE001
        s = s.casefold()
    out = {
        w for w in re.findall(r"[^\W\d_][\w-]*", s)
        if len(w) >= 3 and w not in _STOPWORDS and not _CJK_RE.match(w)
    }
    for run in re.findall(_CJK_RE.pattern + "+", s):
        out.update(run[i:i + 2] for i in range(len(run) - 1))
    return out


def _jaccard(a: str, b: str) -> float:
    """Jaccard similarity between word sets of two strings (stopwords removed)."""
    def tokens(s: str) -> set[str]:
        """Lowercase words of four letters or more (stopwords removed) plus every CJK bigram."""
        return _hint_tokens(s)
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _find_duplicate(fact: str, written_to: Path) -> Optional[dict]:
    """Search for a similar existing fact via FTS. Returns {path, score} or None.

    Runs only the first 6 distinctive words of the fact as the query to stay fast.
    Excludes the file we just wrote to (self-match). Returns None on any error.
    """
    try:
        from ..fts import search as fts_search
        # Extract first 6 non-stopword words as search query
        words = [
            w for w in re.findall(r"[^\W\d_][\w-]*", fact)  # every script: Cyrillic, Greek, Arabic and Hebrew facts got no hint (MN62)
            if len(w) >= 4 and w.lower() not in _STOPWORDS
        ][:6]
        bigrams = [t for t in _hint_tokens(fact) if _CJK_RE.search(t)][:4]
        if len(words) < 2 and len(bigrams) < 2:
            return None

        # CJK bigrams are OR-ed (a near repeat shares most of them, rarely all); Latin words AND
        query = " ".join(words) if len(words) >= 2 else "(" + " OR ".join(f'"{b}"' for b in bigrams) + ")"
        results = fts_search(query, limit=5)

        written_rel = str(written_to.relative_to(MEMORY_ROOT)).replace("\\", "/")
        for r in results:
            if r.get("path") == written_rel:
                continue  # skip self
            snippet = r.get("snippet", "") + r.get("content", "")
            sim = _jaccard(fact, snippet)
            if sim >= _DUP_THRESHOLD:
                return {"path": r["path"], "score": round(sim, 3)}
    except Exception:
        pass
    return None


def _same_file_repeat(fact: str, written_to: Path) -> Optional[dict]:
    """The fact's text already stood in this note before the write (two or more copies now)."""
    try:
        needle = " ".join(fact.split()).lower()  # case-insensitive (MN53)
        if len(needle) < 8:
            return None
        lines = read_note_text(written_to, "utf-8-sig").splitlines()
        hits = sum(1 for ln in lines if needle in " ".join(ln.split()).lower())
        if hits >= 2:
            try:
                rel = written_to.resolve().relative_to(Path(_routing_root()).resolve()).as_posix()
            except Exception:  # noqa: BLE001
                rel = written_to.name
            return {"path": rel, "score": 1.0}
    except Exception:  # noqa: BLE001
        pass
    return None


def _already_in_note(fact: str, target: Path) -> bool:
    """The exact fact already stands in this note as a written fact line (`<fact>  <!-- source:... -->`).

    Checked BEFORE the write: the same fact remembered twice was written twice and only then reported
    as sim=1.0 (AG97, sweep 25). Exact text only; a near repeat still writes and gets the hint."""
    try:
        from ..routing import _scrub_controls
        needle = _scrub_controls(fact or "").strip()
        if not needle or not target.exists():
            return False
        raw = read_note_text(target, "utf-8-sig").replace("\r\n", "\n")
        return re.search(r"(?:^|\n)" + re.escape(needle) + r"[ \t]+<!--\s*source:", raw) is not None
    except Exception:  # noqa: BLE001
        return False


def memory_remember(
    scope: str,
    fact: str,
    source: str = "agent",
    confidence: Optional[float] = None,
    session_id: Optional[str] = None,
    task_id: Optional[str] = None,
    interactive: bool = False,
) -> dict:
    """Write a fact to the appropriate .memory/ file.

    An empty fact (nothing left once control and zero-width characters are scrubbed) is
    refused here, so the MCP tools refuse it the way the CLI does (MN20).

    After writing, performs a lightweight duplicate check: if a similar fact
    already exists in another memory file (Jaccard similarity >= 0.45 on
    distinctive words), the response includes `possible_duplicate: true` and
    `duplicate_hint` with the conflicting file path. Agents should review before
    writing the fact again.

    Args:
        scope:      Where to store the fact. Examples:
                    'identity'                 -> identity/user.md
                    'preference:editor'        -> feedback/editor.md
                    'project:myapp'            -> projects/myapp.md
                    'reference:acme'           -> reference/acme.md
                    'decision:use-faiss'       -> decisions/use-faiss.md
                    'constraint:archive-only'  -> constraints/archive-only.md
                    'observation:work-pattern' -> observations/work-pattern.md
        fact:       The fact to record. One or two sentences. No markdown headers.
        source:     Provenance tag (agent | human-direct | suggest-facts | telegram).
        confidence: Numeric 0-1 score from extraction model. Mapped to high/medium/low
                    in frontmatter. None -> 'medium'. Human sources -> 'high' regardless.
        session_id: Brain/Claude session ID for traceability (stored in frontmatter).
        task_id:    Brain task ID that triggered this write (stored in frontmatter).

    Returns {ok, file, version_copy, error, possible_duplicate, duplicate_hint}.
    """
    if not _scrub_controls(fact or "").replace("\u200b", "").replace("\ufeff", "").strip():
        return {"ok": False, "error": "empty fact: nothing to remember (give some words)"}
    from ..routing import has_conflict_markers as _hcm
    if _hcm(fact or ""):
        # the guard checked the note, not the fact: a fact about resolving merges bricked its own
        # note for every later write (AG39, sweep 15)
        return {"ok": False, "file": None, "version_copy": None,
                "error": "a fact may not start a line with <<<<<<< or >>>>>>> (git conflict markers would make the note unwritable): indent those lines, or describe the merge in words"}
    # interactive=True = a user-invoked MCP tool call (explicit consent; see
    # atlas_plus.autonomous). Background callers (Brain, telegram, promotion)
    # never set it and stay behind the ATLAS_AUTONOMOUS kill switch.
    from atlas_plus.autonomous import require_write
    require_write("memory_remember", interactive=interactive)

    try:
        target, fm_template = resolve_target(scope)
    except ValueError as e:
        return {"ok": False, "file": None, "version_copy": None, "error": str(e)}
    if target.exists() and _is_unmerged(target):
        # a modify/delete or add/add conflict has no markers; `git ls-files -u` is the only trace (AG57: the write landed in the file git was holding)
        try:
            _rel = target.resolve().relative_to(Path(_routing_root()).resolve()).as_posix()
        except Exception:  # noqa: BLE001
            _rel = target.name
        return {"ok": False, "file": None, "version_copy": None,
                "error": f"{_rel} is unmerged in git (a modify/delete or add/add conflict): resolve it and `git add` it first (for a modify/delete conflict, `git add` keeps the file and `git rm` deletes it: that is the choice); sextant doctor names such paths"}
    if target.exists() and _has_conflict_markers(target):
        # a git merge left markers in this note: writing into it grows a half-resolved note
        # and search would index the markers (MN27, sweep 14)
        try:
            _rel = target.resolve().relative_to(Path(_routing_root()).resolve()).as_posix()
        except Exception:  # noqa: BLE001
            _rel = target.name
        return {"ok": False, "file": None, "version_copy": None,
                "error": f"{_rel} holds git conflict markers (<<<<<<< / >>>>>>>): resolve the merge first; sextant doctor names such notes"}

    # A corpus that was never initialised is not written into: the write used to succeed by
    # creating a stray `.memory` under the home default whenever the client's env never
    # reached the server (registration without -e, GUI-launched client), so the user's facts
    # landed in a corpus nobody looks at while memory_health said degraded (sweep 2026-11-11).
    from .. import routing as _routing
    root = Path(_routing.MEMORY_ROOT)   # not target.parents[1]: a slash topic is deeper (AG22)
    if not root.exists():
        return {"ok": False, "file": None, "version_copy": None,
                "error": f"memory root does not exist: {root} -- run sextant-init there, or pass "
                         + __import__("atlas_plus._envnames", fromlist=["spell_text"]).spell_text(
                             "ATLAS_MEMORY_ROOT (or ATLAS_WORKSPACE_ROOT) to the MCP server; ")  # AG139
                         + "`sextant setup` prints the registration with them baked in"}

    if _already_in_note(fact, target):
        try:
            _rel = target.resolve().relative_to(Path(_routing_root()).resolve()).as_posix()
        except Exception:  # noqa: BLE001
            _rel = target.name
        return {"ok": True, "file": str(target), "version_copy": None, "error": None,
                "already_remembered": True, "possible_duplicate": False, "duplicate_hint": None,
                "autocommit_note": None, "anti_warning": None,
                "note": f"Already remembered in {_rel}: the same fact stands there, nothing was written"}

    _vh: dict = {"path": None, "before": b""}

    def _version(t: Path) -> None:
        try:
            _vh["before"] = t.read_bytes()
        except OSError:
            _vh["before"] = b""
        _vh["path"] = version_before_write(t)

    try:
        append_fact(
            target, fact, fm_template,
            source=source, confidence=confidence,
            session_id=session_id, task_id=task_id,
            interactive=interactive,
            pre_write=_version,
        )
    except Exception as e:
        vp = _vh["path"]
        from atlas_plus import _next_step  # a read-only corpus named no folder and no next step (SEX-048)
        _msg = _next_step.write_refused(e, target.parent) if _next_step.is_write_refused(e) else str(e)
        return {"ok": False, "file": (str(target) if target.exists() else None), "version_copy": str(vp) if vp else None, "error": _msg}
    version_path = _vh["path"]

    # Optional git autocommit (non-blocking, controlled by ATLAS_MEMORY_AUTOCOMMIT)
    _ac_note = _git_autocommit(target, scope)

    # Post-write duplicate check (non-blocking -- failure returns ok=True anyway)
    dup = _find_duplicate(fact, target)
    if dup is None:
        dup = _same_file_repeat(fact, target)  # a retry after a timeout stores the fact twice in the same note; the FTS check skips self (AG56)
    # A rejected idea stored again gets a warning naming the rejection (AG20, sweep 12): the
    # write stands (a note restating WHY something was rejected is a valid fact), the caller
    # decides.
    anti_hit = None
    try:
        from .anti import anti_matches
        hits = anti_matches(fact)
        if hits:
            h = hits[0]
            anti_hit = (f"this repeats a rejected idea: '{h.get('reject_pattern')}' "
                        f"(anti-memory {h.get('scope')}; reason: {h.get('reason') or 'none given'}); "
                        "review it with memory_anti_list_tool before acting on this fact")
    except Exception:  # noqa: BLE001
        anti_hit = None

    return {
        "ok": True,
        "file": str(target),
        "version_copy": str(version_path) if version_path else None,
        "error": None,
        "already_remembered": False,
        "possible_duplicate": dup is not None,
        "autocommit_note": _ac_note or None,
        "duplicate_hint": f"Similar content at {dup['path']} (sim={dup['score']})" if dup else None,
        "anti_warning": anti_hit,
        **_converted_field(_vh["before"], target, version_path),
    }


def _converted_field(before: bytes, target: Path, version_path) -> dict:
    """{"converted": <sentence>} when the write changed the note's encoding or line ends, else {} (AG140)."""
    if not before:
        return {}
    from ..routing import conversion_note
    conv = conversion_note(before, target, version_path)
    return {"converted": conv} if conv else {}


def memory_confirm(path: str, source: str = "agent", interactive: bool = False) -> dict:
    """Mark a .memory/ file as recently confirmed accurate.

    Updates last_confirmed: and updated: frontmatter without adding new content.
    Use this when you read a fact and verify it is still correct -- it resets the
    effective age of the fact for decay detection purposes.

    Args:
        path:   Relative path within .memory/ (e.g. 'reference/acme.md').
        source: Who confirmed it (agent | human-direct | telegram).

    Returns {ok, path, confirmed, error}.
    """
    # Same write gate as every other MCP write (audit 2026-11-09, row 26):
    # ATLAS_INTERACTIVE_WRITES=off must stop confirms too.
    from atlas_plus.autonomous import require_write
    try:
        require_write("memory_confirm", interactive=interactive)
    except RuntimeError as e:
        return {"ok": False, "path": path, "confirmed": None, "error": str(e)}
    from . import read as _read
    target = _read._safe_resolve(path)
    if target is None:
        return {"ok": False, "path": path, "confirmed": None, "error": "invalid path"}
    try:
        from ..routing import has_conflict_markers as _hcm
        if target.exists() and _hcm(read_note_text(target, "utf-8-sig")):
            return {"ok": False, "path": path, "confirmed": None, "error": f"{path} holds git conflict markers (<<<<<<< / >>>>>>>): resolve the merge first"}  # the sibling of remember's refusal (AG47)
    except OSError:
        pass
    from ..routing import conversion_note, has_frontmatter
    before = b""
    if target.exists():
        try:
            before = target.read_bytes()
        except OSError:
            before = b""
        # A note with no frontmatter has nowhere to record the confirmation: refuse BEFORE the version
        # copy and the rewrite, so a refusal leaves the file and versions/ as they were (AG140).
        if before and not has_frontmatter(read_note_text(target, "utf-8-sig")):
            return {"ok": False, "path": path, "confirmed": None,
                    "error": f"{path}: " + _NO_FM_CONFIRM}
    _vc: dict = {"path": None}

    def _version(t: Path) -> None:
        # Version copy before the frontmatter rewrite, like memory_remember, taken by confirm_fact AFTER
        # it accepted the note: a refused note left a copy under versions/ (AG150).
        # The target is resolved, so the corpus root must be too.
        _vc["path"] = version_before_write(t, root=Path(_read.MEMORY_ROOT).resolve())

    try:
        ok = confirm_fact(target, source=source, pre_write=_version)
        vcopy = _vc["path"]
    except Exception as e:
        from atlas_plus import _next_step  # the sibling of memory_remember's refused write (SEX-048)
        _msg = _next_step.write_refused(e, target.parent) if _next_step.is_write_refused(e) else str(e)
        return {"ok": False, "path": path, "confirmed": None, "error": _msg}
    if not ok:
        return {"ok": False, "path": path, "confirmed": None, "error": f"File not found: {path}"}
    from datetime import date
    confirmed = date.today().isoformat()
    out = {"ok": True, "path": path, "confirmed": confirmed, "error": None}
    conv = conversion_note(before, target, vcopy)
    if conv:
        out["converted"] = conv   # only when the rewrite changed the encoding or the line ends (AG140)
    return out
