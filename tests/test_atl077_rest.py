"""The rest of ATL-077: the four other project listers read the registry, and the dream is repaired.

Every test builds its own registry file, corpus and state database in a temp folder.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from atlas_plus import memory_agent
from atlas_plus import project_registry
from atlas_plus import session_patterns
from atlas_plus.brain import learning
from atlas_plus.curation import dream_mode
from atlas_plus.hooks import session_start


def _registry(tmp_path: Path, records, monkeypatch) -> Path:
    path = tmp_path / "registry" / "projects.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"projects": records}), encoding="utf-8")
    monkeypatch.setenv("ATLAS_PROJECT_REGISTRY", str(path))
    return path


def _workspace(tmp_path: Path, monkeypatch) -> Path:
    """A workspace with one project under projects/ and one registered project beside it."""
    ws = tmp_path / "ws"
    (ws / "projects" / "alpha").mkdir(parents=True)
    (ws / "projects" / ".cache").mkdir()
    (ws / "engine-room").mkdir()
    monkeypatch.setenv("ATLAS_WORKSPACE_ROOT", str(ws))
    monkeypatch.setenv("ATLAS_PROJECTS_ROOT", str(ws / "projects"))
    _registry(tmp_path, [
        {"slug": "alpha", "path": "projects/alpha"},
        {"slug": "engine", "name": "Engine Room", "path": "engine-room", "note": "engine-notes.md"},
        {"slug": "everything", "path": "."},
    ], monkeypatch)
    return ws


# ---------------------------------------------------------------------------
# The shared listing
# ---------------------------------------------------------------------------

def test_known_folder_names_adds_registered_projects_from_anywhere(tmp_path, monkeypatch):
    ws = _workspace(tmp_path, monkeypatch)
    names = project_registry.known_folder_names(ws / "projects")
    assert "alpha" in names and "engine-room" in names
    assert ".cache" not in names
    assert names == sorted(names) and len(names) == len({n.lower() for n in names})


def test_known_folder_names_without_a_registry_is_the_projects_folder(tmp_path, monkeypatch):
    ws = _workspace(tmp_path, monkeypatch)
    monkeypatch.setenv("ATLAS_PROJECT_REGISTRY", str(tmp_path / "absent.json"))
    assert project_registry.known_folder_names(ws / "projects") == ["alpha"]
    assert project_registry.known_folder_names(tmp_path / "no-such-folder") == []


def test_containing_project_is_the_deepest_and_never_the_workspace(tmp_path, monkeypatch):
    ws = _workspace(tmp_path, monkeypatch)
    inside = ws / "engine-room" / "src" / "deep"
    inside.mkdir(parents=True)
    assert project_registry.containing_project(inside).slug == "engine"
    # The record that points at the workspace root claims nothing.
    (ws / "loose").mkdir()
    assert project_registry.containing_project(ws / "loose") is None
    assert project_registry.containing_project(tmp_path) is None


# ---------------------------------------------------------------------------
# The four listers
# ---------------------------------------------------------------------------

def test_dashboard_project_list_includes_a_registered_project_outside_the_projects_folder(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from atlas_plus.web.app import app

    _workspace(tmp_path, monkeypatch)
    client = TestClient(app, raise_server_exceptions=False)
    r = client.get("/api/projects", headers={"Authorization": f"Bearer {os.environ['ATLAS_WEB_API_KEY']}"})
    assert r.status_code == 200
    assert "engine-room" in r.json() and "alpha" in r.json() and ".cache" not in r.json()


def test_session_patterns_see_a_registered_project_and_prefer_the_longer_name(tmp_path, monkeypatch):
    ws = _workspace(tmp_path, monkeypatch)
    (ws / "projects" / "engine").mkdir()
    assert session_patterns._extract_project_from_title("Engine-room: new valve") == "engine-room"
    assert session_patterns._extract_project_from_title("alpha release") == "alpha"
    assert session_patterns._extract_project_from_title("nothing we know") is None


def _memory(tmp_path: Path, monkeypatch, history: str) -> Path:
    memory = tmp_path / "memory"
    (memory / "sessions").mkdir(parents=True)
    (memory / "projects").mkdir()
    (memory / "sessions" / "_history.md").write_text(history, encoding="utf-8")
    monkeypatch.setattr(memory_agent, "MEMORY_ROOT", memory)
    return memory


def test_stale_scan_reads_headings_with_a_time_and_a_double_dash(tmp_path, monkeypatch):
    ws = _workspace(tmp_path, monkeypatch)
    monkeypatch.setattr(memory_agent, "PROJECTS_ROOT", ws / "projects")
    today = date.today().isoformat()
    _memory(tmp_path, monkeypatch, f"## {today} 18:15 -- alpha: a fix\n\nbody\n\n## {today} - engine-room valve\n\nbody\n")
    assert memory_agent._recent_projects_from_history(days=14) == ["alpha", "engine-room"]


def test_stale_scan_finds_the_note_the_registry_names(tmp_path, monkeypatch):
    ws = _workspace(tmp_path, monkeypatch)
    monkeypatch.setattr(memory_agent, "PROJECTS_ROOT", ws / "projects")
    today = date.today().isoformat()
    memory = _memory(tmp_path, monkeypatch, f"## {today} 09:00 -- engine-room valve\n\nbody\n")
    # The note is not "engine-room.md": only the registry knows its name.
    (memory / "projects" / "engine-notes.md").write_text(
        f"---\ntitle: Engine\nupdated: {today}\n---\n\nbody\n", encoding="utf-8")
    assert memory_agent.scan_stale_projects(since_days=14) == []
    (memory / "projects" / "engine-notes.md").unlink()
    assert memory_agent.scan_stale_projects(since_days=14) == [
        {"project": "engine-room", "reason": "no memory file", "days_old": None}]


def test_session_start_knows_a_registered_project_outside_the_projects_folder(tmp_path, monkeypatch):
    ws = _workspace(tmp_path, monkeypatch)
    monkeypatch.setattr(session_start, "PROJECTS_ROOT", ws / "projects")
    inside = ws / "engine-room" / "src"
    inside.mkdir()
    name, root = session_start._detect_project(inside)
    assert name == "engine-room" and root == ws / "engine-room"
    (ws / "loose").mkdir()
    assert session_start._detect_project(ws / "loose") is None


# ---------------------------------------------------------------------------
# The dream
# ---------------------------------------------------------------------------

def _link_folder(link: Path, target: Path) -> str:
    """Link a folder; "junction", "symlink" or "" when this machine can make neither.

    A junction first on Windows: it needs no privilege, and it is the kind of link the walk follows
    on every Python version (a symbolic link is skipped by the older ones).
    """
    if sys.platform == "win32":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if done.returncode == 0 and link.exists():
            return "junction"
    try:
        os.symlink(target, link, target_is_directory=True)
        return "symlink"
    except OSError:
        return ""


def _note(path: Path, title: str, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntitle: {title}\n---\n\n{body}\n", encoding="utf-8")


def test_dream_does_not_read_a_library_linked_into_a_scope_folder(tmp_path):
    root = tmp_path / "memory"
    _note(root / "reference" / "tools.md", "Tools", "The owner prefers ripgrep.")
    _note(root / "reference" / "deep" / "more.md", "More", "A real note in a real subfolder.")
    library = tmp_path / "library"
    for i in range(5):
        _note(library / f"report-{i}.md", f"Report {i}", "LIBRARY REPORT TEXT")
        os.utime(library / f"report-{i}.md", (1_000_000 + i, 1_000_000 + i))   # the oldest files in reach
    kind = _link_folder(root / "reference" / "research", library)
    if not kind:
        pytest.skip("this machine cannot make a folder link")
    corpus, stats = dream_mode.build_corpus(root, ["reference"], rotation_key=0)
    assert "LIBRARY REPORT TEXT" not in corpus
    assert "The owner prefers ripgrep." in corpus and "A real note in a real subfolder." in corpus
    assert stats["files"] == 2
    if kind == "junction":   # the walk reached the five reports and each was refused
        assert stats["linked_skipped"] == 5


_REFLECTION = (
    "1. HIGH CONFIDENCE: The base knows its rules.\n\n"
    "2. UNCERTAIN: One project note is old.\n\n"
    "3. PATTERNS: Copies before edits.\n\n"
    "4. GAPS: No owner for one project.\n\n"
    "5. QUESTIONS:\n"
    "- Why does the weekly scan of the corpus time out?\n"
    "- Which project has no owner on record?\n"
    "2. Is the nightly backup restorable today?\n"
    "- A line that asks nothing.\n"
    "- Does the registry list every repository?\n"
)


def _dream(tmp_path: Path, monkeypatch, reflection: str, day: str = "2026-05-17") -> tuple[dict, list[str]]:
    root = tmp_path / "memory"
    _note(root / "feedback" / f"rule-{day}.md", "A rule", f"OWNER RULE TEXT for {day}.")
    (root / "sessions").mkdir(exist_ok=True)
    monkeypatch.setenv("ATLAS_AUTONOMOUS", "on")
    monkeypatch.setenv("ATLAS_STATE_DIR", str(tmp_path / "state"))
    (tmp_path / "state").mkdir(exist_ok=True)
    monkeypatch.setattr(dream_mode, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(dream_mode, "_date_str", lambda: day)
    prompts: list[str] = []
    result = dream_mode.run_dream(memory_root=root, scopes=["feedback"],
                                  _call_llm_fn=lambda p: prompts.append(p) or reflection)
    return result, prompts


def test_dream_keeps_its_line_breaks_and_asks_after_the_files(tmp_path, monkeypatch):
    result, prompts = _dream(tmp_path, monkeypatch, _REFLECTION)
    text = Path(result["output_path"]).read_text(encoding="utf-8")
    assert "\n- Why does the weekly scan of the corpus time out?\n" in text
    assert "\n5. QUESTIONS:\n" in text
    # The task is the last thing the model reads: a context shorter than the prompt keeps it.
    prompt = prompts[0]
    assert prompt.index("OWNER RULE TEXT") < prompt.index("5. QUESTIONS:")


def test_dream_questions_are_parsed_one_per_line():
    assert dream_mode.parse_questions(_REFLECTION) == [
        "Why does the weekly scan of the corpus time out?",
        "Which project has no owner on record?",
        "Is the nightly backup restorable today?",
        "Does the registry list every repository?",
    ]
    assert dream_mode.parse_questions("One paragraph that asks nothing at all.") == []
    assert dream_mode.parse_questions("") == []


def test_dream_files_its_first_three_questions_for_the_desk_once(tmp_path, monkeypatch):
    result, _ = _dream(tmp_path, monkeypatch, _REFLECTION)
    assert result["questions"] == 4 and result["proposals_filed"] == 3
    rows = learning.list_proposals("pending", 50)
    titles = sorted(r["title"] for r in rows if r["source"] == "dream")
    assert titles == ["Dream question: Is the nightly backup restorable today?",
                      "Dream question: Which project has no owner on record?",
                      "Dream question: Why does the weekly scan of the corpus time out?"]
    assert all(r["kind"] == "ticket" for r in rows)
    # The next night asks the same things: nothing new reaches the desk.
    again, _ = _dream(tmp_path, monkeypatch, _REFLECTION, day="2026-05-18")
    assert again["written"] and again["proposals_filed"] == 0
    assert len(learning.list_proposals("pending", 50)) == 3


def test_dream_stops_filing_while_earlier_questions_wait(tmp_path, monkeypatch):
    for night in range(4):
        reflection = "5. QUESTIONS:\n" + "".join(
            f"- Is item {night}-{i} of the registry still true today?\n" for i in range(3))
        _dream(tmp_path, monkeypatch, reflection, day=f"2026-05-{10 + night:02d}")
    waiting = [r for r in learning.list_proposals("pending", 50) if r["source"] == "dream"]
    assert len(waiting) == dream_mode._MAX_PENDING_DREAM_PROPOSALS


def test_dream_with_no_questions_files_nothing(tmp_path, monkeypatch):
    result, _ = _dream(tmp_path, monkeypatch, "One paragraph about nothing in particular.")
    assert result["written"] and result["questions"] == 0 and result["proposals_filed"] == 0
    assert learning.list_proposals("pending", 50) == []


# ---------------------------------------------------------------------------
# The two weekly lanes that timed out
# ---------------------------------------------------------------------------

def _facts(provider, predicates: list[str]) -> None:
    from atlas_plus.temporal_graph.models import TemporalFact, _now_iso
    now = _now_iso()
    for i, predicate in enumerate(predicates):
        provider.add_fact(TemporalFact(
            fact_id=f"f-{i:03d}", subject_id="e-test", predicate=predicate, object_id=f"o-{i}",
            fact_text=f"{predicate} fact {i}", valid_from="2026-01-01T00:00:00+00:00", observed_at=now,
            ingested_at=now, confidence=0.9, authority="memory"))


def _reflexion(tmp_path, monkeypatch, predicates, **kwargs):
    from atlas_plus.curation import reflexion_loop
    from atlas_plus.temporal_graph.file_provider import FileTemporalProvider
    monkeypatch.setenv("ATLAS_AUTONOMOUS", "off")
    monkeypatch.setattr(reflexion_loop, "STATE_DIR", tmp_path / "state")
    (tmp_path / "state").mkdir(exist_ok=True)
    provider = FileTemporalProvider(graph_root=tmp_path / "graph")
    _facts(provider, predicates)
    prompts: list[str] = []
    monkeypatch.setattr(reflexion_loop, "_call_llm", lambda p: prompts.append(p) or "[]")
    report = reflexion_loop.run_reflexion_loop(lookback_days=30, _provider=provider, **kwargs)
    return report, prompts


def test_reflexion_stops_inside_its_time_budget_and_says_what_it_left(tmp_path, monkeypatch):
    from atlas_plus.curation import reflexion_loop
    ticks = iter(range(0, 100_000, 100))     # every look at the clock is 100 seconds later
    report, prompts = _reflexion(tmp_path, monkeypatch, ["has_rule"] * (reflexion_loop._BATCH_SIZE * 6),
                                 budget_seconds=450, _clock=lambda: next(ticks))
    assert 0 < len(prompts) < 6                       # it reviewed some batches, not all
    assert report["not_reviewed"] == report["facts_reviewed"] - len(prompts) * reflexion_loop._BATCH_SIZE
    assert report["not_reviewed"] > 0 and "time budget" in report["stopped"]
    assert report["aborted"] is None and report["errors"] == 0     # a clean stop is not a failure
    written = json.loads(next((tmp_path / "state").glob("reflexion-report-*.json")).read_text(encoding="utf-8"))
    assert written["not_reviewed"] == report["not_reviewed"]


def test_reflexion_without_a_budget_reviews_everything(tmp_path, monkeypatch):
    from atlas_plus.curation import reflexion_loop
    report, prompts = _reflexion(tmp_path, monkeypatch, ["has_rule"] * (reflexion_loop._BATCH_SIZE * 3))
    assert len(prompts) == 3 and report["not_reviewed"] == 0 and report["stopped"] is None


def test_reflexion_reviews_worded_facts_before_a_programs_counters(tmp_path, monkeypatch):
    from atlas_plus.curation import reflexion_loop
    size = reflexion_loop._BATCH_SIZE
    report, prompts = _reflexion(tmp_path, monkeypatch, ["used_tokens"] * size + ["has_rule"] * size)
    assert len(prompts) == 2
    assert "has_rule fact" in prompts[0] and "used_tokens fact" not in prompts[0]
    assert "used_tokens fact" in prompts[1]


def test_convergence_scan_does_not_read_a_library_linked_into_the_corpus(tmp_path, monkeypatch):
    from typer.testing import CliRunner
    from atlas_plus.curation import cli as curation_cli

    memory = tmp_path / "memory"
    flagged = "---\ntitle: {t}\ncontradictions:\n  - other.md\n---\n\nbody\n"
    (memory / "reference").mkdir(parents=True)
    (memory / "reference" / "mine.md").write_text(flagged.format(t="Mine"), encoding="utf-8")
    library = tmp_path / "library"
    library.mkdir()
    (library / "report.md").write_text(flagged.format(t="Library report"), encoding="utf-8")
    kind = _link_folder(memory / "reference" / "research", library)
    if not kind:
        pytest.skip("this machine cannot make a folder link")
    monkeypatch.setattr(curation_cli, "MEMORY_ROOT", memory)
    result = CliRunner().invoke(curation_cli.app, ["convergence", "--json"])
    assert result.exit_code == 0, result.output
    assert [row["path"] for row in json.loads(result.output)] == ["reference/mine.md"]
