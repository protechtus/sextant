"""SEX-065: CI tests the MCP SDK major a fresh install resolves, and a job proves it.

On 2026-11-29 a fresh `pip install sextant-ai` resolved mcp 2.3.0 while an install made before mcp 2 shipped
kept 1.30.0. CI already ran both (the test job installs without constraints; job `mcp-sdk-1` forces 1.x), but
nothing failed if the test job stopped resolving the major a new user gets. These tests hold the workflow to
the pins: the major `constraints.txt` names is the one the test job and the wheel job assert, and every older
major the dependency range still allows has its own job.
"""
from __future__ import annotations

import importlib.metadata
import re
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]


def _workflow() -> str:
    wf = _REPO / ".github" / "workflows" / "ci.yml"
    if not wf.exists():
        pytest.skip("workflows are not part of this tree")
    return wf.read_text(encoding="utf-8")


def _job(text: str, name: str) -> str:
    lines = text.splitlines()
    start = lines.index(f"  {name}:")
    out = []
    for line in lines[start + 1:]:
        if re.match(r"  \S", line) and not line.lstrip().startswith("#"):
            break
        out.append(line)
    return "\n".join(out)


def _pinned_major() -> int:
    c = _REPO / "constraints.txt"
    if not c.exists():
        pytest.skip("constraints.txt is not part of this tree")
    m = re.search(r"^mcp==(\d+)\.", c.read_text(encoding="utf-8"), re.M)
    assert m, "constraints.txt no longer pins mcp: the test lost its source"
    return int(m.group(1))


def _range() -> tuple[int, int]:
    """(lowest major allowed, first major refused) from the dependency line, in this tree's pyproject or,
    in the source tree, wherever the build keeps it."""
    pat = re.compile(r'"mcp>=(\d+)\.[\d.]+,<(\d+)"')
    for rel in ("pyproject.toml", "scripts/build_public_repo.py"):
        f = _REPO / rel
        if f.exists():
            m = pat.search(f.read_text(encoding="utf-8"))
            if m:
                return int(m.group(1)), int(m.group(2))
    raise AssertionError("no `mcp>=A,<B` dependency line found: the test lost its source")


def _asserted_majors(job: str) -> set[int]:
    """The majors a job's shell `case` lets through: `case "$v" in 2.*) ;;`."""
    return {int(n) for n in re.findall(r'case "\$v" in (\d+)\.\*\) ;;', job)}


def test_the_test_job_fails_unless_it_runs_the_pinned_major():
    job = _job(_workflow(), "test")
    install = job.split("- name: Install", 1)[1].split("- name:", 1)[0]
    commands = [l for l in install.splitlines() if not l.lstrip().startswith("#")]
    assert not any("constraints" in l for l in commands), "the test job must install the way a new user does"
    assert _asserted_majors(job) == {_pinned_major()}, (
        "the test job must print the resolved mcp version and fail unless its major is the one "
        "constraints.txt pins; move the step and constraints.txt together"
    )
    assert job.index('case "$v" in') < job.index("python -m pytest tests"), "assert before the tests run"


def test_the_wheel_job_asserts_the_same_major_on_a_user_install():
    job = _job(_workflow(), "public-package")
    assert "/tmp/consumer/bin/python -m pip install -q /tmp/dist/*.whl" in job
    assert _asserted_majors(job) == {_pinned_major()}


def test_every_older_major_the_range_allows_has_its_own_job():
    low, stop = _range()
    pinned = _pinned_major()
    assert low <= pinned < stop, f"constraints.txt pins mcp {pinned}, outside the range >={low},<{stop}"
    text = _workflow()
    for major in range(low, pinned):
        job = _job(text, f"mcp-sdk-{major}")
        assert _asserted_majors(job) == {major}, f"job mcp-sdk-{major} must force and assert mcp {major}.x"
        assert f"<{major + 1}" in job


def test_the_sdk_running_these_tests_is_a_major_ci_runs():
    low, stop = _range()
    major = int(importlib.metadata.version("mcp").split(".")[0])
    assert low <= major < stop, f"this environment runs mcp {major}.x, outside the supported range"
