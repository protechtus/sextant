"""Both spellings of every setting: `SEXTANT_<NAME>` is honoured wherever `ATLAS_<NAME>` is read (SEX-043, AG132).

The code reads `ATLAS_*` at a few hundred places, many at import time; there is no single read helper. Every process
imports this package first, so ONE adoption step at package import makes the new spelling work everywhere, and
because it writes into `os.environ`, every child process the product starts inherits the value.

Rule (docs/CONFIGURATION.md states it for users):
- `SEXTANT_<NAME>` set and `ATLAS_<NAME>` not set: `ATLAS_<NAME>` takes the value (empty values copied as they are).
- both set to the same value: nothing happens.
- both set and different: `ATLAS_<NAME>` wins (it is the spelling every earlier registration and hook line
  carries, so an upgrade never re-points an existing registration); one stderr line per process names both.
  `sextant setup` writes the spelling the user's environment uses (`spelled`), `ATLAS_` when none is set.
- `SEXTANT_PROOF_*` is the benchmark harness's own namespace and is never adopted.
An environment holding only `ATLAS_*` names is left exactly as it was, and nothing is printed.
"""

from __future__ import annotations

import os
import sys

# `MutableMapping` and `Mapping` are only named in annotations (postponed): no `typing` import on the hook path.

NEW_PREFIX = "SEXTANT_"
OLD_PREFIX = "ATLAS_"
_NOT_TWINS = ("SEXTANT_PROOF_",)
_NAME_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")  # no `re` import: every hook pays for this module

_warned: set[str] = set()


def twin_of(new_name: str) -> str | None:
    """The `ATLAS_*` name a `SEXTANT_*` name stands for, or None when it is not an adoptable name."""
    if not new_name.startswith(NEW_PREFIX) or new_name.startswith(_NOT_TWINS):
        return None
    rest = new_name[len(NEW_PREFIX):]
    if not rest or rest[0] == "_" or not _NAME_CHARS.issuperset(rest):
        return None
    return OLD_PREFIX + rest


def _warn(new_name: str, old_name: str) -> None:
    if new_name in _warned:
        return
    _warned.add(new_name)
    stream = sys.stderr
    if stream is None:  # pythonw: a lost warning is fine, prose on stdout (an MCP channel) is not
        return
    try:
        print(f"warning: {new_name} and {old_name} are both set and differ; using {old_name}, the older "
              f"spelling that client settings written by setup carry. Unset one of them (docs/CONFIGURATION.md).",
              file=stream)
    except Exception:  # noqa: BLE001 - a broken stderr must not stop the import
        pass


def adopt_one(old_name: str, environ: MutableMapping[str, str] | None = None) -> None:
    """Apply the rule to one name, for a `SEXTANT_*` value set after import (tests, embedding callers)."""
    env = os.environ if environ is None else environ
    if not old_name.startswith(OLD_PREFIX):
        return
    new_name = NEW_PREFIX + old_name[len(OLD_PREFIX):]
    if twin_of(new_name) != old_name or new_name not in env:
        return
    if old_name not in env:
        env[old_name] = env[new_name]
    elif env[old_name] != env[new_name]:
        _warn(new_name, old_name)


def uses_new_spelling(environ: Mapping[str, str] | None = None) -> bool:
    """True when the user set at least one adoptable `SEXTANT_*` setting (SEX-043, AG139)."""
    env = os.environ if environ is None else environ
    return any(twin_of(k) is not None for k in env if k.startswith(NEW_PREFIX))


def spelled(old_name: str, environ: Mapping[str, str] | None = None) -> str:
    """The name to SHOW (or write into a registration) for the setting `ATLAS_<NAME>`: the spelling the user typed.

    `SEXTANT_<NAME>` when that is set and `ATLAS_<NAME>` is unset or equal (the adopted case); `ATLAS_<NAME>` when
    the user set that one (alone, or differing: it wins, so its name is the one that matters); for a setting set in
    neither spelling, `SEXTANT_<NAME>` when the user set any `SEXTANT_*` setting, else `ATLAS_<NAME>`. An
    environment with no `SEXTANT_*` name answers `ATLAS_<NAME>` for every name, so output stays as it was."""
    env = os.environ if environ is None else environ
    if not old_name.startswith(OLD_PREFIX):
        return old_name
    new_name = NEW_PREFIX + old_name[len(OLD_PREFIX):]
    if twin_of(new_name) != old_name:
        return old_name
    if new_name in env:
        return new_name if (old_name not in env or env[old_name] == env[new_name]) else old_name
    if old_name in env:
        return old_name
    return new_name if uses_new_spelling(env) else old_name


def spelled_for_new_user(old_name: str, environ: Mapping[str, str] | None = None) -> str:
    """`spelled`, for steps a person follows by hand (the backup helper; laptop round 7, F2): an environment
    that sets NO setting in the old spelling is told `SEXTANT_<NAME>`, the name the docs use. Whoever typed an
    `ATLAS_*` setting keeps reading that spelling. Both spellings are read either way."""
    env = os.environ if environ is None else environ
    shown = spelled(old_name, env)
    new_name = NEW_PREFIX + old_name[len(OLD_PREFIX):]
    if shown != old_name or twin_of(new_name) != old_name:
        return shown
    if any(k.startswith(OLD_PREFIX) and twin_of(NEW_PREFIX + k[len(OLD_PREFIX):]) == k for k in env):
        return old_name
    return new_name


def spell_text(text: str, environ: Mapping[str, str] | None = None) -> str:
    """A message with every `ATLAS_<NAME>` it names in the user's spelling (`spelled`). For the product's OWN prose
    (hints, next steps), never for a value the user gave: a path may contain those letters."""
    env = os.environ if environ is None else environ
    if OLD_PREFIX not in text or not uses_new_spelling(env):
        return text
    import re  # only messages pay for it, never the hook's import

    text = re.sub(r"(?<![A-Za-z0-9_])ATLAS_[A-Z0-9_]*[A-Z0-9]", lambda m: spelled(m.group(0), env), text)
    return re.sub(r"(?<![A-Za-z0-9_])ATLAS_\*", NEW_PREFIX + "*", text)  # `ATLAS_*_PORT`: a family of names


def canonical(name: str) -> str:
    """`ATLAS_<NAME>` for either spelling (a name compared with names a registration already carries)."""
    return twin_of(name) or name


def adopt(environ: MutableMapping[str, str] | None = None) -> None:
    """Apply the rule to every `SEXTANT_*` name in the environment."""
    env = os.environ if environ is None else environ
    for name in [k for k in env if k.startswith(NEW_PREFIX)]:
        old = twin_of(name)
        if old is not None:
            adopt_one(old, env)
