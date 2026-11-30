"""One reader for the project registry: what projects exist, where they live, what their rules are.

Before this module every part of the engine that needed "the projects" listed the folders under
``paths.projects_root()`` on its own. A project that lives anywhere else in the workspace was
invisible to all of them, and each had its own cap and its own idea of what counts as a project.

The registry is a JSON file an operator's own tooling writes: by default
``<state dir>/keeper/projects.json``, or the file named by ``ATLAS_PROJECT_REGISTRY``. Shape::

    {"projects": [{"slug": "...", "name": "...", "path": "projects/x", "state": "active",
                   "constraints": "...", "roadmap": "...", "note": "...", "tickets": "...",
                   "last_activity": "2026-11-28"}, ...]}

Only ``slug`` and ``path`` are required per record; ``path`` is relative to the workspace root
(an absolute path is taken as given). Every other field is optional and passed through.

No registry file, an unreadable one, or one with no usable record gives an empty list, and every
caller then behaves exactly as it did before this module existed. Nothing here writes.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from atlas_plus import paths as atlas_paths

# A registry is a list of a few dozen short records. Anything far larger is not one.
_MAX_BYTES = 4_000_000
_MAX_PROJECTS = 500


@dataclass(frozen=True)
class Project:
    """One registry record. ``root`` is the resolved folder; ``raw`` keeps every field as written."""

    slug: str
    name: str
    root: Path
    state: str = ""
    constraints: str = ""
    roadmap: str = ""
    note: str = ""
    tickets: str = ""
    last_activity: str = ""
    raw: dict = field(default_factory=dict, compare=False, hash=False)


def registry_path() -> Path:
    """Where the registry is read from: ``ATLAS_PROJECT_REGISTRY``, else the state dir."""
    override = os.environ.get("ATLAS_PROJECT_REGISTRY", "").strip()
    if override:
        return Path(override).expanduser()
    return atlas_paths.state_dir() / "keeper" / "projects.json"


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def load_projects(path: Optional[Path] = None, *, workspace_root: Optional[Path] = None) -> list[Project]:
    """Every usable record in the registry, in file order. Never raises; [] when there is none."""
    source = path or registry_path()
    try:
        if not source.is_file() or source.stat().st_size > _MAX_BYTES:
            return []
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    records = data.get("projects") if isinstance(data, dict) else None
    if not isinstance(records, list):
        return []
    base = workspace_root or atlas_paths.workspace_root()
    out: list[Project] = []
    seen: set[str] = set()
    for rec in records[:_MAX_PROJECTS]:
        if not isinstance(rec, dict):
            continue
        slug, rel = _text(rec.get("slug")), _text(rec.get("path"))
        if not slug or not rel or slug.lower() in seen:
            continue
        root = Path(rel)
        if not root.is_absolute():
            root = base / root
        seen.add(slug.lower())
        out.append(Project(
            slug=slug,
            name=_text(rec.get("name")) or slug,
            root=root,
            state=_text(rec.get("state")),
            constraints=_text(rec.get("constraints")),
            roadmap=_text(rec.get("roadmap")),
            note=_text(rec.get("note")),
            tickets=_text(rec.get("tickets")),
            last_activity=_text(rec.get("last_activity")),
            raw=rec,
        ))
    return out


def find_project(name: str, projects: Optional[list[Project]] = None) -> Optional[Project]:
    """The record a ticket or a task means by ``name``.

    Matches, in order and without regard to case: the slug, the ``tickets`` field (the folder a
    project's tickets are filed under), the display name, then the last part of the path. None
    when nothing matches or ``name`` is empty.
    """
    wanted = (name or "").strip().lower()
    if not wanted:
        return None
    records = load_projects() if projects is None else projects
    for key in (lambda p: p.slug, lambda p: p.tickets, lambda p: p.name, lambda p: p.root.name):
        for project in records:
            if key(project).lower() == wanted:
                return project
    return None


def known_folder_names(projects_root: Optional[Path] = None,
                       projects: Optional[list[Project]] = None) -> list[str]:
    """Every project's folder name: the folders under the projects folder, plus every registered
    project's folder wherever it lives. Sorted, no name twice (compared without regard to case).

    With no registry this is exactly the old listing of the projects folder, which is what the
    callers did on their own before. Never raises.
    """
    names: dict[str, str] = {}
    root = atlas_paths.projects_root() if projects_root is None else Path(projects_root)
    try:
        for entry in root.iterdir():
            if entry.is_dir() and not entry.name.startswith("."):
                names.setdefault(entry.name.lower(), entry.name)
    except OSError:
        pass
    for project in (load_projects() if projects is None else projects):
        name = project.root.name
        if name and not name.startswith("."):
            names.setdefault(name.lower(), name)
    return sorted(names.values())


def containing_project(path: Path, projects: Optional[list[Project]] = None) -> Optional[Project]:
    """The registered project whose folder holds ``path``; the deepest one when folders nest.

    The workspace root itself is never an answer: a record that points at it would claim every
    folder on the machine's workspace. None when nothing matches. Never raises.
    """
    try:
        here = Path(path).resolve()
        workspace = atlas_paths.workspace_root().resolve()
    except (OSError, ValueError, RuntimeError):
        return None
    best: Optional[Project] = None
    best_depth = -1
    for project in (load_projects() if projects is None else projects):
        try:
            root = project.root.resolve()
            if root == workspace or not here.is_relative_to(root):
                continue
        except (OSError, ValueError, RuntimeError):
            continue
        if len(root.parts) > best_depth:
            best, best_depth = project, len(root.parts)
    return best


def rules_preamble(project: Project) -> str:
    """The lines a worker must read before it touches ``project``; "" when the record has none.

    Written as the operator's standing rules for that project, since that is what the registry's
    ``constraints`` field holds.
    """
    lines: list[str] = []
    if project.constraints:
        lines.append(f"Hard rules for the project {project.name} (from the project registry; they bind this task):")
        lines.append(project.constraints)
    if project.roadmap:
        lines.append(f"Roadmap: {project.roadmap}")
    return "\n".join(lines)
