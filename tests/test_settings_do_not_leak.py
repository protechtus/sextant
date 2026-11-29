"""A setting written straight into os.environ by one test is gone before the next (AG147 fold, sweep 43).

The two tests run in file order. The first writes the way `_envnames.adopt_one` and product code do (no
monkeypatch); the second finds nothing left. Without conftest's `_a_settings_snapshot` the second fails.
"""
from __future__ import annotations

import os

from atlas_plus import _envnames

NAMES = ("ATLAS_ZZ_LEAK_PROBE", "SEXTANT_ZZ_LEAK_PROBE", "ATLAS_INTERACTIVE_WRITES", "SEXTANT_INTERACTIVE_WRITES")


def test_one_a_test_writes_settings_without_monkeypatch(monkeypatch):
    os.environ["ATLAS_ZZ_LEAK_PROBE"] = "1"
    os.environ["SEXTANT_ZZ_LEAK_PROBE"] = "1"
    monkeypatch.delenv("ATLAS_INTERACTIVE_WRITES", raising=False)   # unset: monkeypatch records nothing
    monkeypatch.setenv("SEXTANT_INTERACTIVE_WRITES", "off")
    _envnames.adopt_one("ATLAS_INTERACTIVE_WRITES")                 # writes os.environ directly
    assert os.environ["ATLAS_INTERACTIVE_WRITES"] == "off"
    os.environ["ATLAS_AUTONOMOUS"] = "off"                          # a changed value goes back too


def test_two_the_next_test_sees_none_of_them():
    left = {n: os.environ[n] for n in NAMES if n in os.environ}
    assert not left, left
    assert os.environ.get("ATLAS_AUTONOMOUS") == "on"   # conftest's own default for the suite
