"""MN101 (sweep 42): the upgrade line for a git install names no stale version number.

`sextant upgrade` on a copy installed with `pip install git+...` printed "every build is 0.1.0" while the
installed build said 0.1.1: a hard-coded release number goes stale at every release.
"""
import re


def test_git_upgrade_line_names_no_version_number(monkeypatch):
    from atlas_plus import _next_step
    monkeypatch.setattr(_next_step, "_direct_url",
                        lambda: {"url": "https://example-org.test/fork/sextant", "vcs_info": {"vcs": "git"}})
    line = _next_step.upgrade_line()
    assert "--force-reinstall --no-deps git+https://example-org.test/fork/sextant" in line
    assert "-U is a no-op" in line
    assert re.search(r"\b\d+\.\d+\.\d+\b", line) is None, line


def test_upgrade_redirect_for_a_git_install_names_no_version_number(monkeypatch):
    from typer.testing import CliRunner
    from atlas_plus import _next_step, cli
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setattr(_next_step, "install_kind", lambda: "git")
    monkeypatch.setattr(_next_step, "install_source", lambda: "https://example-org.test/fork/sextant")
    res = CliRunner().invoke(cli.app, ["upgrade"])
    text = " ".join(res.output.split())
    assert "git+https://example-org.test/fork/sextant" in text, text
    assert re.search(r"every build is \d", text) is None, text
