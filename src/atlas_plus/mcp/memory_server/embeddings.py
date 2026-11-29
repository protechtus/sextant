"""Hybrid semantic search: local embeddings fused with FTS (product gap G-2).

FTS5 finds what you literally said; this finds what you meant. Vectors come
from a LOCAL Ollama embeddings endpoint (no cloud on the search path, ever)
and live as packed float32 blobs in the same state.sqlite the FTS index
uses -- no new dependencies at corpus scale (a few thousand small files;
pure-Python cosine costs milliseconds).

DEGRADATION IS THE CONTRACT: with no Ollama, no index, or any error, search
behaves exactly as before (FTS-only) and says so via `retrieval: "fts-only"`.
A public install without Ollama loses nothing it had.

Index:   atlas-embed-index [--force | --status]   (also nightly via Brain)
Query:   memory_search_tool fuses both retrievers by Reciprocal Rank Fusion.
Env:     ATLAS_SEMANTIC_SEARCH=off   kill switch (default: auto)
         ATLAS_EMBED_URL             default http://127.0.0.1:11434
         ATLAS_EMBED_MODEL           default nomic-embed-text
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import struct
import sqlite3
import sys
import urllib.request
from pathlib import Path

from . import fts as _fts
from .fts import _connect, _walk_memory
from atlas_plus._readahead import read_note_text

_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_vectors (
    path         TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    dim          INTEGER NOT NULL,
    vec          BLOB NOT NULL
);
"""

RRF_K = 60


def _ensure_schema(conn) -> None:
    conn.execute(_SCHEMA)


def enabled() -> bool:
    return os.environ.get("ATLAS_SEMANTIC_SEARCH", "").strip().lower() not in ("off", "0", "false", "no")  # `0` left embedding calls on (AG77)


class OllamaEmbedder:
    """Minimal client for Ollama's embeddings endpoint. Stdlib only."""

    def __init__(self, base_url: str | None = None, model: str | None = None,
                 timeout: float | None = None) -> None:
        self.base_url = (base_url or os.environ.get("ATLAS_EMBED_URL")
                         or "http://127.0.0.1:11434").rstrip("/")
        if timeout is None:
            # 15 s is the budget for a cold model load on a loopback Ollama; a hung remote
            # service costs that per search, so it is configurable (MN8, sweep 10).
            try:
                timeout = float(os.environ.get("ATLAS_EMBED_TIMEOUT") or 15.0)
            except ValueError:
                timeout = 15.0
        # Scheme allowlist (bandit B310 hardening): ATLAS_EMBED_URL is
        # user-config; refuse file:// and custom schemes before any urlopen.
        if not self.base_url.startswith(("http://", "https://")):
            raise ValueError(
                f"ATLAS_EMBED_URL must be http(s), got: {self.base_url!r}"
            )
        self.model = model or os.environ.get("ATLAS_EMBED_MODEL") or "nomic-embed-text"
        self.timeout = timeout
        # Proxy variables are skipped for loopback only: a remote ATLAS_EMBED_URL behind a
        # required corporate proxy went direct and failed silently (MN8, sweep 10).
        self.uses_proxy = not _is_loopback_url(self.base_url)
        # neither opener follows a redirect: a 301/302/303 from the configured URL turned the POST into a GET
        # to wherever Location named, and that answer became the stored vector (AG135, SEX-061)
        self._opener = urllib.request.build_opener(_NoRedirect()) if self.uses_proxy else _NO_PROXY_OPENER

    def embed(self, text: str) -> list[float]:
        # /api/embed (modern), not the legacy /api/embeddings: newer Ollama
        # hard-errors the legacy endpoint on over-context input ("the input
        # length exceeds the context length") where /api/embed truncates
        # gracefully -- an Ollama update silently broke embedding for every
        # corpus file over the model's context (found 2026-10-04: the same
        # 68 large files failed on every index run).
        payload = json.dumps({"model": self.model, "input": text}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/api/embed", data=payload,
            headers={"Content-Type": "application/json"},
        )
        # A loopback call never goes through HTTPS_PROXY (AG11: a proxy variable added 1.9 s to
        # every search and 3.8 s to doctor).
        with self._opener.open(req, timeout=self.timeout) as resp:  # nosec B310 (scheme allowlisted in __init__)
            data = json.loads(resp.read().decode("utf-8"))
        rows = data.get("embeddings")
        vec = rows[0] if isinstance(rows, list) and rows else None
        if not isinstance(vec, list) or not vec:
            raise ValueError("embed endpoint returned no vector")
        return [float(x) for x in vec]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None  # a 3xx surfaces as HTTPError: the embed fails and search stays keyword-only (AG135)


_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _is_loopback_url(url: str) -> bool:
    import urllib.parse
    host = (urllib.parse.urlsplit(url).hostname or "").strip("[]").lower()
    return host in ("localhost", "::1") or host.startswith("127.")


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0:
        return vec
    return [x / norm for x in vec]


def _pack(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def _unpack(blob: bytes, dim: int) -> list[float]:
    return list(struct.unpack(f"{dim}f", blob))


def _body_of(path: Path) -> str:
    """File text minus YAML frontmatter (search should match content, not keys)."""
    try:
        text = read_note_text(path, "utf-8-sig")
    except OSError:
        return ""
    from .fts import _parse_md, strip_provenance
    # the keyword index's parser: the init template dropped (AG111) and a top block that is not key/value pairs
    # kept as text (AG119); this pass cut that block and its words were never embedded (AG121). The content
    # hash then differs for exactly those notes, so the next embed-index run re-embeds them once.
    return strip_provenance(_parse_md(text)[1]).strip()   # the `<!-- source:... -->` tag is not meaning: keyword search drops it too (AG99)


def index_status() -> dict:
    from . import fts as _fts
    if not _fts.FTS_DB.exists():
        # A report never creates the search index: `sextant components` before init used to
        # leave ~/.atlas/search.sqlite behind (MN1 and MN6, pipeline sweep 2026-11-11).
        return {"indexed": False, "reason": "no search index yet"}
    conn = _connect()
    try:
        _ensure_schema(conn)
        indexed = conn.execute("SELECT COUNT(*) FROM memory_vectors").fetchone()[0]
    finally:
        conn.close()
    # the scandir walk the index itself uses (parity-tested with _walk_memory): an lstat and a stat
    # per note cost doctor 2.3 s at 20,000 notes (AG92, sweep 24)
    total = sum(1 for _ in _fts._walk_memory_stats())
    return {
        "indexed": indexed,
        "corpus_files": total,
        "model": os.environ.get("ATLAS_EMBED_MODEL") or "nomic-embed-text",
        "enabled": enabled(),
    }


def rebuild_index(embedder=None, force: bool = False) -> dict:
    """Incrementally (re)embed changed files. Returns counters; never raises
    on a per-file embed failure (skips and counts it)."""
    if embedder is None:
        embedder = OllamaEmbedder()
    conn = _connect()
    added = updated = skipped = removed = failed = truncated = 0
    try:
        _ensure_schema(conn)
        existing = {
            row[0]: row[1]
            for row in conn.execute("SELECT path, content_hash FROM memory_vectors")
        }
        seen: set[str] = set()
        for rel, abs_path in _walk_memory():
            seen.add(rel)
            body = _body_of(Path(abs_path))
            if not body:
                if rel in existing:
                    # a vector made before the note became empty to the index (the untouched init template,
                    # embedded before AG111: SEX-052 item 9) is dropped, not kept as a hit forever
                    conn.execute("DELETE FROM memory_vectors WHERE path = ?", (rel,))
                    removed += 1
                continue
            content_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()
            if not force and existing.get(rel) == content_hash:
                skipped += 1
                continue
            if len(body) > 8000:
                # Visible, not silent (expert pass 2026-10-05, finding 10):
                # only the head of an over-length file is embedded (and the
                # model's own context truncates further) -- semantic recall
                # for the tail is weaker. The count surfaces it to the
                # operator; splitting/chunking stays a deliberate decision.
                truncated += 1
            try:
                vec = _normalize(embedder.embed(body[:8000]))
            except Exception:
                failed += 1
                continue
            conn.execute(
                "INSERT OR REPLACE INTO memory_vectors(path, content_hash, dim, vec)"
                " VALUES (?,?,?,?)",
                (rel, content_hash, len(vec), _pack(vec)),
            )
            if rel in existing:
                updated += 1
            else:
                added += 1
        gone = set(existing) - seen
        for rel in gone:
            conn.execute("DELETE FROM memory_vectors WHERE path = ?", (rel,))
            removed += 1
        if added or updated or removed:
            gen = int(conn.execute("PRAGMA user_version").fetchone()[0])
            conn.execute(f"PRAGMA user_version = {gen + 1}")
        conn.commit()
    finally:
        conn.close()
    return {"added": added, "updated": updated, "skipped": skipped,
            "removed": removed, "failed": failed,
            "truncated_to_head": truncated}


# Vector cache (measured, quality loop run 31): per-query load+unpack of
# every row cost 63ms of the 146ms vector leg at ~2,200 vectors. Cache the
# unpacked vectors keyed by the DB file's (st_mtime_ns, st_size) -- an
# embed-index run rewrites the DB and invalidates naturally. Built-then-
# swapped as one tuple, so concurrent readers see old-or-new, never torn.
# numpy, WHEN IMPORTABLE, turns the 91ms pure-python cosine loop into a
# 0.2ms matmul; it is an optional fast path, never a dependency.
_vec_cache: tuple | None = None  # (stat_key, paths, dims, vecs, np_matrix)

# The variables OpenBLAS reads for its thread count. One of them set by the user is the user's
# decision and is left alone.
_BLAS_THREAD_VARS = ("OPENBLAS_NUM_THREADS", "GOTO_NUM_THREADS", "OMP_NUM_THREADS")


def _import_numpy():
    """numpy, or None when it is not installed; loaded with ONE BLAS thread unless the environment
    already names a thread count.

    Measured 2026-11-27 (Windows, 24 logical cores, numpy 2.4.4): the OpenBLAS inside the numpy
    wheel commits one 32 MB buffer per logical core when it loads, so `import numpy` alone took a
    fresh process from 9 MB to 790 MB of private bytes, and every MCP client session starts its own
    server process. The only BLAS call here is one matrix-vector product over a few thousand rows;
    one thread does it in 0.13 ms (0.29 ms with 24 threads) and the same process holds 95 MB.
    OpenBLAS reads the variable once, when it loads: it is set for the import only and removed
    again, so child processes do not inherit it.
    """
    if "numpy" in sys.modules or any(os.environ.get(v, "").strip() for v in _BLAS_THREAD_VARS):
        try:
            import numpy
        except ImportError:
            return None
        return numpy
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    try:
        import numpy
    except ImportError:  # exercised on minimal installs
        return None
    finally:
        os.environ.pop("OPENBLAS_NUM_THREADS", None)
    return numpy


_np = _import_numpy()  # optional accelerator only: the engine never requires numpy


def _index_generation() -> int:
    """PRAGMA user_version of the index DB: bumped by every rebuild_index write."""
    try:
        conn = sqlite3.connect(str(_fts.FTS_DB), timeout=5)
        try:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return 0


def _load_vectors():
    """Return (paths, dims, vecs|None, np_matrix|None) for all rows, cached: the vectors are in
    the matrix when there is one, else in `vecs`."""
    global _vec_cache
    try:
        # The vectors share fts.py's state.sqlite; read the path through
        # the module so test monkeypatching of fts.FTS_DB is honored. Any
        # DB write (embed-index OR an FTS freshness sweep) bumps the stat
        # key -- over-invalidation is correctness-safe, just a reload.
        st = os.stat(_fts.FTS_DB)
        # (mtime, size) alone missed two index writes inside one timestamp tick with equal size
        # (AG8: a re-index served stale 1 in 30); the generation counter rebuild_index bumps
        # cannot collide.
        key = (st.st_mtime_ns, st.st_size, _index_generation())
    except OSError:
        key = None
    cached = _vec_cache
    if cached is not None and cached[0] == key and key is not None:
        return cached[1], cached[2], cached[3], cached[4]
    conn = _connect()
    try:
        _ensure_schema(conn)
        rows = conn.execute("SELECT path, dim, vec FROM memory_vectors").fetchall()
    finally:
        conn.close()
    paths = [r[0] for r in rows]
    dims = [r[1] for r in rows]
    vecs = [_unpack(blob, dim) for _, dim, blob in rows]
    matrix = None
    if _np is not None and vecs:
        main_dim = max(set(dims), key=dims.count)
        if all(d == main_dim for d in dims):
            matrix = _np.array(vecs, dtype=_np.float32)
            # The matrix now holds every vector. The unpacked lists are the same numbers again as
            # Python floats, 24 bytes a number and more (measured 2026-11-27: 54.6 MB beside a
            # 6.8 MB matrix at 2,323 vectors of 768), and every session's server kept both.
            vecs = None
    if key is not None:
        _vec_cache = (key, paths, dims, vecs, matrix)
    return paths, dims, vecs, matrix


def vector_search(query: str, scope: str = "", limit: int = 10,
                  embedder=None) -> list[dict]:
    """Top-k cosine matches: [{path, score(0..1)}]. [] on ANY failure."""
    try:
        paths, dims, vecs, matrix = _load_vectors()
        if not paths:
            # No semantic index: never dial the embedder for a result that cannot exist (AG11:
            # a stranger without Ollama paid 2 s per search for a refused connection).
            return []
        if embedder is None:
            embedder = OllamaEmbedder()
        qvec = _normalize(embedder.embed(query))
        # a scope naming a file matches that file; otherwise a directory prefix
        prefix = scope if scope.lower().endswith(".md") else (scope.rstrip("/") + "/" if scope else "")
        scored: list[tuple[float, str]] = []
        if matrix is not None and matrix.shape[1] == len(qvec):
            sims = matrix @ _np.array(qvec, dtype=_np.float32)
            for i, path in enumerate(paths):
                if prefix and not path.startswith(prefix):
                    continue
                scored.append((float(sims[i]), path))
        elif vecs is not None:  # None: the matrix holds them, and the query has another length
            for path, dim, vec in zip(paths, dims, vecs):
                if prefix and not path.startswith(prefix):
                    continue
                if len(vec) != len(qvec):
                    continue  # model changed; stale row until next rebuild
                cos = sum(a * b for a, b in zip(qvec, vec))
                scored.append((cos, path))
        scored.sort(reverse=True)
        return [
            {"path": p, "score": max(0.0, min(1.0, round(c, 4)))}
            for c, p in scored[:limit]
        ]
    except Exception:
        return []


def _snippet_for(rel: str, length: int = 150) -> str:
    from .config import MEMORY_ROOT

    body = _body_of(MEMORY_ROOT / rel)
    return body[:length] + ("..." if len(body) > length else "")


def hybrid_search(query: str, scope: str = "", limit: int = 10,
                  embedder=None, loose: bool = False) -> tuple[list[dict], str]:
    """Fuse FTS and vector retrieval by RRF. Returns (results, mode).

    Result contract preserved for confidence bands: `score` stays a 0..1
    quality signal (the best of the two retrievers' normalized scores for
    that file); ORDERING comes from RRF. Each result lists its sources.
    `loose` is passed to the keyword search (see fts.search); a result that
    is only a partial keyword match keeps its `loose_match` flag.
    """
    from .fts import search as fts_search

    fts_results = fts_search(query, scope=scope, limit=limit, loose=loose)
    if not enabled():
        return fts_results, "fts-only"
    vec_results = vector_search(query, scope=scope, limit=limit, embedder=embedder)
    if not vec_results:
        return fts_results, "fts-only"

    fused: dict[str, dict] = {}
    for rank, r in enumerate(fts_results):
        entry = fused.setdefault(r["path"], {
            "path": r["path"], "score": 0.0, "rrf": 0.0, "sources": [],
        })
        entry["rrf"] += 1.0 / (RRF_K + rank + 1)
        entry["score"] = max(entry["score"], float(r.get("score", 0.0)))
        entry["snippet"] = r.get("snippet", "")
        entry["sources"].append("fts")
        if r.get("loose_match"):
            entry["loose_match"] = True
    for rank, r in enumerate(vec_results):
        entry = fused.setdefault(r["path"], {
            "path": r["path"], "score": 0.0, "rrf": 0.0, "sources": [],
        })
        entry["rrf"] += 1.0 / (RRF_K + rank + 1)
        entry["score"] = max(entry["score"], float(r.get("score", 0.0)))
        entry["sources"].append("vector")
        entry.pop("loose_match", None)      # found by meaning as well: no longer only a partial keyword match

    merged = sorted(fused.values(), key=lambda e: e["rrf"], reverse=True)[:limit]
    for entry in merged:
        entry.pop("rrf", None)
        if not entry.get("snippet"):
            entry["snippet"] = _snippet_for(entry["path"])
    return merged, "hybrid"


def main() -> None:
    """Entry point for atlas-embed-index."""
    import argparse

    from atlas_plus import _next_step  # usage errors name --help (LES-054)
    parser = _next_step.ArgumentParser(
        prog=__import__("atlas_plus.branding", fromlist=["prog"]).prog("atlas-embed-index"),
        description="Build/refresh the local semantic index (Ollama embeddings).",
    )
    parser.add_argument("--force", action="store_true", help="re-embed everything")
    parser.add_argument("--status", action="store_true", help="show index status and exit")
    args = parser.parse_args()

    if args.status:
        print(json.dumps(index_status(), indent=2))
        return
    from .config import MEMORY_ROOT
    if not MEMORY_ROOT.is_dir():  # the sibling of sextant-fts-rebuild before init (AG102)
        raise SystemExit(_next_step.say(f"{parser.prog}: no corpus yet at {MEMORY_ROOT} (nothing was embedded).",
                                        f"run {_next_step.command('init')} first."))
    result = rebuild_index(force=args.force)
    print(json.dumps(result, indent=2))
    if result["failed"] and not any(
        (result["added"], result["updated"])
    ):
        raise SystemExit(
            "all embeds failed -- is Ollama running with the embed model pulled? "
            "(ollama pull nomic-embed-text)"
        )


if __name__ == "__main__":
    main()
