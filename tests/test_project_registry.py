"""The project registry reader and the three places that now read it (ATL-077).

Every test builds its own registry file in a temp folder. No test reads a real one.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from atlas_plus import project_registry
from atlas_plus.brain import dispatcher
from atlas_plus.brain import learning
from atlas_plus.brain import tasks as task_store
from atlas_plus.hooks import prime
from atlas_plus.hooks import session_start


def _registry(tmp_path: Path, records, monkeypatch=None) -> Path:
    path = tmp_path / "registry" / "projects.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"projects": records}), encoding="utf-8")
    if monkeypatch is not None:
        monkeypatch.setenv("ATLAS_PROJECT_REGISTRY", str(path))
    return path


def _repo(root: Path) -> Path:
    (root / ".git").mkdir(parents=True)
    return root


# ---------------------------------------------------------------------------
# The reader
# ---------------------------------------------------------------------------

def test_no_registry_file_is_an_empty_list(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_PROJECT_REGISTRY", str(tmp_path / "nothing-here.json"))
    assert project_registry.load_projects() == []
    assert project_registry.find_project("anything") is None


def test_unreadable_registry_is_an_empty_list(tmp_path):
    bad = tmp_path / "projects.json"
    for content in ("{not json", "[]", '{"projects": "nope"}', '{"projects": [1, "x", null]}'):
        bad.write_text(content, encoding="utf-8")
        assert project_registry.load_projects(bad) == []


def test_records_resolve_against_the_workspace(tmp_path):
    elsewhere = tmp_path / "far" / "away"
    path = _registry(tmp_path, [
        {"slug": "engine", "name": "Engine", "path": "tools/engine", "state": "active",
         "constraints": "never public", "roadmap": "tools/engine/ROADMAP.md", "tickets": "eng"},
        {"slug": "absolute", "path": str(elsewhere)},
        {"slug": "ENGINE", "path": "duplicate/slug"},   # same slug again: first one wins
        {"slug": "", "path": "no/slug"},
        {"slug": "nopath"},
    ])
    projects = project_registry.load_projects(path, workspace_root=tmp_path / "ws")
    assert [p.slug for p in projects] == ["engine", "absolute"]
    engine, absolute = projects
    assert engine.root == tmp_path / "ws" / "tools" / "engine"
    assert engine.name == "Engine" and engine.constraints == "never public"
    assert absolute.root == elsewhere
    assert absolute.name == "absolute"   # no name given: the slug stands in


def test_find_project_by_slug_ticket_folder_name_or_folder(tmp_path):
    path = _registry(tmp_path, [
        {"slug": "keel", "name": "Keel (private build)", "path": "projects/atlas-memory+", "tickets": "atlas-memory+"},
        {"slug": "site", "name": "The Site", "path": "web/site-src"},
    ])
    projects = project_registry.load_projects(path, workspace_root=tmp_path)
    assert project_registry.find_project("KEEL", projects).slug == "keel"
    assert project_registry.find_project("atlas-memory+", projects).slug == "keel"
    assert project_registry.find_project("the site", projects).slug == "site"
    assert project_registry.find_project("site-src", projects).slug == "site"
    assert project_registry.find_project("unknown", projects) is None
    assert project_registry.find_project("", projects) is None


def test_rules_preamble_is_empty_without_rules(tmp_path):
    path = _registry(tmp_path, [{"slug": "plain", "path": "p"},
                                {"slug": "ruled", "name": "Ruled", "path": "r",
                                 "constraints": "tests before commit", "roadmap": "r/PLAN.md"}])
    plain, ruled = project_registry.load_projects(path, workspace_root=tmp_path)
    assert project_registry.rules_preamble(plain) == ""
    text = project_registry.rules_preamble(ruled)
    assert "tests before commit" in text and "r/PLAN.md" in text and "Ruled" in text


# ---------------------------------------------------------------------------
# The digest lists repositories from the registry
# ---------------------------------------------------------------------------

def test_digest_covers_a_registered_repository_outside_the_projects_folder(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    inside = _repo(ws / "projects" / "alpha")
    outside = _repo(ws / "security-tools")          # not under projects/: invisible before
    not_a_repo = ws / "notes-only"
    not_a_repo.mkdir(parents=True)
    _registry(tmp_path, [
        {"slug": "alpha", "path": "projects/alpha", "last_activity": "2026-01-01"},
        {"slug": "sec", "path": "security-tools", "last_activity": "2026-11-28"},
        {"slug": "notes", "path": "notes-only", "last_activity": "2026-11-27"},
    ], monkeypatch)
    repos = learning._git_repos(ws, ws / ".memory")
    assert outside in repos and inside in repos
    assert not_a_repo not in repos
    assert repos.index(outside) < repos.index(inside)   # most recently active first


def test_digest_keeps_more_than_the_old_cap_when_registered(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    records = []
    for i in range(40):
        _repo(ws / "projects" / f"p{i:02d}")
        records.append({"slug": f"p{i:02d}", "path": f"projects/p{i:02d}"})
    _registry(tmp_path, records, monkeypatch)
    assert len(learning._git_repos(ws, ws / ".memory")) == 40


def test_digest_without_a_registry_lists_the_projects_folder_as_before(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_PROJECT_REGISTRY", str(tmp_path / "absent.json"))
    ws = tmp_path / "ws"
    inside = _repo(ws / "projects" / "alpha")
    _repo(ws / "security-tools")
    assert learning._git_repos(ws, ws / ".memory") == [inside]


# ---------------------------------------------------------------------------
# A dispatched ticket carries its project's rules
# ---------------------------------------------------------------------------

def _ticket(project: str):
    return SimpleNamespace(id="ENG-001", status="todo", assignee="local", priority="normal",
                           title="Tidy the importer", body="Remove the dead branch.", project=project)


def test_dispatched_ticket_starts_with_the_projects_hard_rules(tmp_path, monkeypatch):
    _registry(tmp_path, [{"slug": "engine", "name": "Engine", "path": "tools/engine", "tickets": "eng",
                          "constraints": "never restart a live service; tests before commit",
                          "roadmap": "tools/engine/ROADMAP.md"}], monkeypatch)
    task = dispatcher.dispatch_ticket(_ticket("eng"))
    assert task is not None
    stored = task_store.get_task(task.task_id).instruction
    rules_at = stored.index("never restart a live service; tests before commit")
    assert rules_at < stored.index("Tidy the importer")      # rules are read before the work
    assert "tools/engine/ROADMAP.md" in stored
    assert "Remove the dead branch." in stored


def test_dispatched_ticket_for_an_unregistered_project_is_unchanged(tmp_path, monkeypatch):
    _registry(tmp_path, [{"slug": "engine", "path": "tools/engine", "constraints": "x"}], monkeypatch)
    task = dispatcher.dispatch_ticket(_ticket("somewhere-else"))
    assert task_store.get_task(task.task_id).instruction == "Tidy the importer\n\nRemove the dead branch."


# ---------------------------------------------------------------------------
# Session start shows what the dream asked
# ---------------------------------------------------------------------------

def test_session_start_shows_the_dreams_questions(tmp_path, monkeypatch):
    memory = tmp_path / "memory"
    (memory / "sessions").mkdir(parents=True)
    (memory / "sessions" / "_dream-2026-11-27.md").write_text(
        "# Dream\n\nBody.\n\n5. QUESTIONS:\n- Why does the weekly scan time out?\n"
        "- Which project has no owner?\n- Is the backup restorable?\n- A fourth one.\n",
        encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir()
    for module in (session_start, prime):
        monkeypatch.setattr(module, "MEMORY_ROOT", memory, raising=False)
    monkeypatch.setattr(session_start, "STATE_DIR", state)
    notes = session_start._brain_notes()
    assert "Latest dream: _dream-2026-11-27.md" in notes
    assert "Why does the weekly scan time out?" in notes
    assert "Is the backup restorable?" in notes
    assert "A fourth one." not in notes      # the first three only


def test_session_start_with_a_dream_that_asks_nothing_shows_only_its_name(tmp_path, monkeypatch):
    memory = tmp_path / "memory"
    (memory / "sessions").mkdir(parents=True)
    (memory / "sessions" / "_dream-2026-11-28.md").write_text("# Dream\n\nOne paragraph.\n", encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir()
    for module in (session_start, prime):
        monkeypatch.setattr(module, "MEMORY_ROOT", memory, raising=False)
    monkeypatch.setattr(session_start, "STATE_DIR", state)
    notes = session_start._brain_notes()
    assert "Latest dream: _dream-2026-11-28.md" in notes
    assert "Questions the dream left open" not in notes


# ---------------------------------------------------------------------------
# A ticket task's context pack carries its own project's note
# ---------------------------------------------------------------------------

def _memory_with_notes(tmp_path: Path) -> Path:
    memory = tmp_path / "memory"
    (memory / "projects").mkdir(parents=True)
    (memory / "projects" / "atlas-memory-plus.md").write_text("DEFAULT NOTE BODY", encoding="utf-8")
    (memory / "projects" / "engine.md").write_text("ENGINE NOTE BODY", encoding="utf-8")
    return memory


def test_context_pack_for_a_ticket_task_uses_that_projects_note(tmp_path, monkeypatch):
    from atlas_plus.brain import context as brain_context
    from atlas_plus.tickets import store as ticket_store

    _registry(tmp_path, [{"slug": "engine", "name": "Engine", "path": "tools/engine",
                          "tickets": "eng", "note": "engine.md"}], monkeypatch)
    monkeypatch.setattr(ticket_store, "get_ticket", lambda ref, *a, **k: SimpleNamespace(id=ref, project="eng"))
    task = task_store.create_task("Tidy the importer", session_id="ticket-ENG-001")
    path = brain_context.write_context_artifact(
        task, artifact_root=tmp_path / "artifacts", memory_root=_memory_with_notes(tmp_path),
        research_root=tmp_path / "research")
    text = path.read_text(encoding="utf-8")
    assert "ENGINE NOTE BODY" in text and "## Engine Project Memory" in text
    assert "DEFAULT NOTE BODY" not in text


def test_context_pack_for_any_other_task_keeps_the_default_note(tmp_path, monkeypatch):
    from atlas_plus.brain import context as brain_context

    _registry(tmp_path, [{"slug": "engine", "path": "tools/engine", "note": "engine.md"}], monkeypatch)
    task = task_store.create_task("Something a person asked for")
    path = brain_context.write_context_artifact(
        task, artifact_root=tmp_path / "artifacts", memory_root=_memory_with_notes(tmp_path),
        research_root=tmp_path / "research")
    text = path.read_text(encoding="utf-8")
    assert "DEFAULT NOTE BODY" in text and "ENGINE NOTE BODY" not in text


def test_context_pack_never_follows_a_note_path_out_of_the_projects_folder(tmp_path):
    from atlas_plus.brain import context as brain_context

    memory = _memory_with_notes(tmp_path)
    (memory / "secret.md").write_text("OUTSIDE PROJECTS", encoding="utf-8")
    text = brain_context.build_context_pack(
        "x", memory_root=memory, research_root=tmp_path / "research",
        include_temporal=False, project_note="../secret.md")
    assert "OUTSIDE PROJECTS" not in text
