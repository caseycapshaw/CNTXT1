"""kb_projects.py — where project notes live (the one helper every script uses).

Layout (SYSTEM/SCHEMA.md § Conventions, Projects):
  <projects>/<slug>/<slug>.md            live / pending / paused project
  <projects>/archive/<slug>/<slug>.md    done project
where <projects> is the "projects" folder in kb-folders.json. Supporting files sit
beside the note inside its folder. Not project notes: <projects>/index.md,
"Project TEMPLATE.md", trails/*, and any other .md inside a project folder
(a README, a draft, a working note — those are `type: note` + `of:`).

The legacy flat layout (<projects>/<slug>.md) is still read, so a note that hasn't
moved yet is never lost; lint check 6a reports it and project_to_folder.py moves it.
kb-folders.sh `kb_is_project_note` is the shell twin of this rule — keep them in step.
"""
import json
from pathlib import Path

FOLDERS = json.loads((Path(__file__).resolve().parent / "kb-folders.json").read_text())
PROJECTS = FOLDERS["projects"]
NOT_DIRS = {"archive", "trails"}


def _skip_name(name: str) -> bool:
    return (name == "index.md" or name.endswith(" TEMPLATE.md") or name.startswith(".")
            or ".sync-conflict-" in name)


def _is(p: Path, test) -> bool:
    """p.is_file() / p.is_dir(), False when p can't be looked at (a folder without read
    permission): Python 3.14 already says False there, 3.13 and older raise."""
    try:
        return test(p)
    except OSError:
        return False


def project_notes(folder: Path) -> list:
    """Project notes directly under `folder` (<projects> or <projects>/archive),
    folder layout and legacy flat layout both, sorted by slug."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    out = [p for p in folder.glob("*.md") if _is(p, Path.is_file) and not _skip_name(p.name)]
    for d in folder.iterdir():
        if _is(d, Path.is_dir) and d.name not in NOT_DIRS and not _skip_name(d.name):
            note = d / f"{d.name}.md"
            if _is(note, Path.is_file):
                out.append(note)
    return sorted(out, key=lambda p: (p.stem.lower(), len(p.parts)))


def all_project_notes(projects: Path) -> list:
    """Live + archived project notes."""
    projects = Path(projects)
    return project_notes(projects) + project_notes(projects / "archive")


def flat_project_notes(projects: Path) -> list:
    """Project notes still in the legacy flat layout (<slug>.md, not <slug>/<slug>.md)."""
    projects = Path(projects)
    return [p for f in (projects, projects / "archive") for p in project_notes(f) if p.parent == f]


def is_project_rel(rel: str, projects: str = PROJECTS) -> bool:
    """Is a vault-relative POSIX path a project note (either layout, live or archived)?"""
    if not rel.startswith(projects + "/") or not rel.endswith(".md"):
        return False
    parts = rel[len(projects) + 1:].split("/")
    if parts and parts[0] == "archive":
        parts = parts[1:]
    if any(_skip_name(p) for p in parts[:-1]) or not parts:
        return False
    if len(parts) == 1:
        return not _skip_name(parts[0])
    return len(parts) == 2 and parts[0] not in NOT_DIRS and parts[1] == f"{parts[0]}.md"


def is_project_note(path: Path, vault: Path) -> bool:
    try:
        rel = Path(path).resolve().relative_to(Path(vault).resolve()).as_posix()
    except ValueError:
        return False
    return is_project_rel(rel)

