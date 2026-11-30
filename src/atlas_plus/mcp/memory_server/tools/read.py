"""memory.read — return the full content of a .memory/ file."""

from pathlib import Path

import yaml
from atlas_plus._readahead import decode_note_bytes
from atlas_plus._yaml import load_mapping_or_none as _load_mapping_or_none

from ..config import MAX_READ_BYTES, MEMORY_ROOT, safe_resolve_within


def _safe_resolve(rel: str) -> Path | None:
    """Resolve rel against MEMORY_ROOT, rejecting traversal, excluded dirs, and dot-dirs.

    Delegates to the shared confiner (audit HIGH-2): this now also blocks dot-prefixed
    paths like ``.git/config`` that the old version leaked.
    """
    return safe_resolve_within(MEMORY_ROOT, rel)


def memory_read(path: str) -> dict:
    """Read a .memory/ file by relative path.

    Returns {path, frontmatter, body, truncated, error}.
    """
    target = _safe_resolve(path)
    if target is None:
        return {"path": path, "error": "invalid path", "frontmatter": {}, "body": "", "truncated": False}

    if not target.exists():
        return {"path": path, "error": "not found", "frontmatter": {}, "body": "", "truncated": False}

    try:
        raw_bytes = target.read_bytes()
    except OSError as e:
        return {"path": path, "error": str(e), "frontmatter": {}, "body": "", "truncated": False}

    truncated = len(raw_bytes) > MAX_READ_BYTES
    # utf-8-sig: a file saved by Windows PowerShell 5.1 carries a BOM that would otherwise
    # show up as a stray character and hide the frontmatter (persona pass 2026-11-10).
    head = raw_bytes[:MAX_READ_BYTES]
    # One decoder for a note's bytes (guardrail G27): Notepad's "Unicode" (UTF-16 with a BOM) is decoded
    # as the index decodes it (AG137), anything else as UTF-8.
    raw = decode_note_bytes(head, "utf-8-sig")
    # One newline convention for every note the tool returns: LF. Only a note with a UTF-16 mark was folded,
    # so UTF-16 without a mark and a CRLF UTF-8 note came back with "\r\n" (AG150, laptop round 6 item 5).
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")

    frontmatter: dict = {}
    body = raw
    if raw.startswith("---"):
        end = raw.find("\n---", 3)
        if end != -1:
            block: dict | None = {}
            try:
                block = _load_mapping_or_none(raw[3:end].strip(), fast=False)
            except Exception:
                pass  # a block that does not parse stays hidden, as before
            if block is None:
                # a rule line over a sentence, a list, a number: not frontmatter but the note's own
                # text, which search finds and snippets show; a read must not drop it (AG120)
                body = raw.strip()
            else:
                frontmatter = block or {}
                body = raw[end + 4:].strip()

    return {
        "path": path,
        "frontmatter": frontmatter,
        "body": body,
        "truncated": truncated,
        "error": None,
    }
