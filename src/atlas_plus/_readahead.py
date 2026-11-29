"""Read many files ahead on threads, handing the texts back in the order asked.

Opening a file that is not in the system's cache costs milliseconds (on Windows it is scanned on open:
7.4 ms a note measured, 150 s for 20,000 notes one by one); the wait is outside the interpreter lock, so
eight readers bring it to about 1.2 ms a note. A corpus already in the cache reads no slower this way.
Below READ_AHEAD_MIN files the pool is not worth starting. Used by the curation report
(``curation/_corpus_pass``) and the search index build (``mcp/memory_server/fts``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterator, Optional, Sequence, Union

READ_THREADS = 8
READ_AHEAD_MIN = 64
READ_WINDOW = 512  # files handed to the pool at a time: bounds the texts held at once


def utf16_without_bom(raw: bytes) -> Optional[str]:
    """``"utf-16-le"`` or ``"utf-16-be"`` when ``raw`` is CERTAINLY UTF-16 saved without a byte-order mark, else
    None. Certain only: such a file puts a NUL in nearly every other byte (the high byte of each Latin letter),
    all at even offsets (big endian) or all at odd ones (little endian). Text with a mark, UTF-8, short or empty
    files, binary data and CJK-heavy UTF-16 (few NULs) answer None: nothing else is guessed (AG140, AG144)."""
    raw = raw[:65536]
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or len(raw) < 8:
        return None
    pairs = len(raw) // 2
    even = raw[0:pairs * 2:2].count(0)
    odd = raw[1:pairs * 2:2].count(0)
    if max(even, odd) < 0.4 * pairs or min(even, odd) > 0.05 * pairs:
        return None
    return "utf-16-le" if odd > even else "utf-16-be"


def read_note_text(path: Path, encoding: str = "utf-8") -> str:
    """``path.read_text(encoding=encoding, errors="replace")``, but a file that starts with a UTF-16
    byte-order mark (Notepad's "Unicode") is decoded as UTF-16, as `sextant import` decodes it: such a note
    was indexed as replacement characters, so a search silently missed every fact in it (MN96). Raises
    OSError like ``read_text``; only a text that begins with two replacement characters is read again."""
    text = path.read_text(encoding=encoding, errors="replace")
    if text.startswith("\ufffd\ufffd"):
        raw = path.read_bytes()
        if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
            text = raw.decode("utf-16", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    elif "\x00" in text:
        # UTF-16 saved without a mark was indexed with a NUL between its letters: no word matched (AG144)
        raw = path.read_bytes()
        enc = utf16_without_bom(raw)
        if enc:
            text = raw.decode(enc, errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return text


def decode_note_bytes(raw: bytes, encoding: str = "utf-8") -> str:
    """A note's BYTES as ``raw.decode(encoding, errors="replace")`` (line endings kept), but bytes that
    start with a UTF-16 byte-order mark are decoded as UTF-16 (line endings kept too), the way
    read_note_text reads the file (AG138): a reader that took ``read_bytes()`` and decoded it as UTF-8
    turned a Notepad "Unicode" note into replacement characters, and a read-modify-write saved them."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    enc = utf16_without_bom(raw) if b"\x00" in raw[:65536] else None
    if enc:
        return raw.decode(enc, errors="replace")  # line endings kept, as for a marked note (AG144)
    return raw.decode(encoding, errors="replace")


def read_or_error(path: Path, encoding: str = "utf-8") -> Union[str, OSError]:
    """``read_note_text(path, encoding)``, or the OSError it raised."""
    try:
        return read_note_text(path, encoding)
    except OSError as exc:
        return exc


def read_texts(paths: Sequence[Path], encoding: str = "utf-8", threads: Optional[int] = None,
               read: Optional[Callable[[Path], Union[str, OSError]]] = None,
               ) -> Iterator[tuple[Path, Union[str, OSError]]]:
    """``(path, text)`` for every path, in the order given; where reading raises OSError, the error comes
    back in place of the text (nothing is raised). ``read`` replaces the plain reader (it must return the
    error, not raise it). The files are read ahead on ``threads`` threads (default READ_THREADS)."""
    reader = read or (lambda p: read_or_error(p, encoding))
    paths = list(paths)
    n_threads = READ_THREADS if threads is None else threads
    if n_threads <= 1 or len(paths) < READ_AHEAD_MIN:
        for p in paths:
            yield p, reader(p)
        return
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=n_threads, thread_name_prefix="atlas-read") as pool:
        for start in range(0, len(paths), READ_WINDOW):
            window = paths[start:start + READ_WINDOW]
            yield from zip(window, pool.map(reader, window))
