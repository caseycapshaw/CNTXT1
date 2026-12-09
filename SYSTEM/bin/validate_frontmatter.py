"""Validate the YAML frontmatter of every concept / project / area / horizon /
goal / person+org / skill / agent note against its Pydantic schema. Run via
`uv run python SYSTEM/bin/validate_frontmatter.py`, wired into
SYSTEM/bin/lint.sh.

Folder names come from SYSTEM/bin/kb-folders.json (05 concepts/,
03 Projects/ + archive/ (<slug>/<slug>.md, kb_projects.py), 02 Areas/ + Assets/, 01 Horizons/ + Goals/,
04 People/, Skills/<TYPE>/, Agents/ top-level .md only — agent working-data
subfolders are never checked).

Files named "* TEMPLATE.md" are skipped -- they carry illustrative, not
schema-valid, values by design. "<TYPE> Index.md" / "index.md" generated
indexes are also skipped.

--coverage (frontmatter v2, SYSTEM/SCHEMA.md § Frontmatter (v2)): walk EVERY
.md in the content roots (the kb-folders.json folders + raw/ + Agents/,
subfolders included), pick each note's model from where it lives, and check
every `tags:` value against the registry SYSTEM/tags.md (never a tag equal to
the note's type). In 03 Projects/ (and archive/) only <slug>/<slug>.md — or a legacy
flat <slug>.md — is the project note; every other .md in a project folder is a
supporting `type: note` with `of:`. Flags: --summary prints one line (lint check 9 matches it),
--strict exits 1 on any issue, --vault PATH points at another vault (tests).
"""

import json
import re
import sys
from pathlib import Path

import yaml
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))
_FOLDERS = json.loads((Path(__file__).resolve().parent / "kb-folders.json").read_text())
_CONCEPTS = _FOLDERS["concepts"]
_PROJECTS = _FOLDERS["projects"]
_AREAS = _FOLDERS["areas"]
_HORIZONS = _FOLDERS["horizons"]
_HORIZON_GOALS = _FOLDERS["horizon_goals"]
_PEOPLE = _FOLDERS["people"]
_DAILY = _FOLDERS["daily"]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from kb_projects import is_project_rel, project_notes  # noqa: E402  (<slug>/<slug>.md layout)

from SYSTEM.schemas.models import (  # noqa: E402
    AgentFrontmatter, AreaFrontmatter, CheckFrontmatter, ConceptFrontmatter,
    DailyFrontmatter, DoFrontmatter, FormatFrontmatter, GoalFrontmatter,
    HorizonFrontmatter, NoteFrontmatter, OrgFrontmatter, PersonFrontmatter,
    ProjectFrontmatter, RawFrontmatter, RuleFrontmatter, TrailFrontmatter,
)

TARGETS = [
    ("Agents", AgentFrontmatter),
    (_CONCEPTS, ConceptFrontmatter),
    (_PROJECTS, ProjectFrontmatter),
    (f"{_PROJECTS}/archive", ProjectFrontmatter),
    (_AREAS, AreaFrontmatter),
    (f"{_AREAS}/Assets", AreaFrontmatter),
    (_HORIZONS, HorizonFrontmatter),
    (_HORIZON_GOALS, "goals-folder"),  # dispatched per-file: index → horizon, else goal
    (_PEOPLE, "people-folder"),  # dispatched per-file: type: org → org, else person
    ("Skills/DO", DoFrontmatter),
    ("Skills/CHECK", CheckFrontmatter),
    ("Skills/FORMAT", FormatFrontmatter),
    ("Skills/RULE", RuleFrontmatter),
]


def _skip(path: Path, folder: Path) -> bool:
    if path.name.endswith(" TEMPLATE.md"):
        return True
    # Generated per-TYPE index: "<TYPE> Index.md" exactly (e.g. "DO Index.md").
    if path.name == f"{folder.name} Index.md":
        return True
    if path.name == "index.md":
        # 01 Horizons/Goals/index.md is the H3 horizon note, not a generated dir index.
        if folder.as_posix().endswith("Horizons/Goals") or folder.name == "Goals":
            return False
        return True
    return False


def _extract_frontmatter(text: str):
    text = text.lstrip("\ufeff")  # a leading BOM must not hide the block
    if not text.startswith("---"):
        return None, "no frontmatter block (file must start with ---)"
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, "unterminated frontmatter block"
    try:
        data = yaml.safe_load(parts[1])
    except yaml.YAMLError as e:
        return None, f"frontmatter is not valid YAML: {e}"
    if not isinstance(data, dict):
        return None, "frontmatter is not a YAML mapping"
    return data, None


# ---- Coverage mode (frontmatter v2) -----------------------------------------

SCOPE_ROOTS = tuple(f"{_FOLDERS[k]}/" for k in ("concepts", "people", "projects", "areas", "horizons", "daily")) + ("raw/", "Agents/")
# Vault-relative paths an instance deliberately leaves out of coverage (e.g. a
# locked append-only log). Empty in the kit; keep additions few and commented.
COVERAGE_EXCLUDE: set = set()
# Opening `---` line (trailing spaces ok), optional body, closing `---` on its OWN line (trailing
# spaces ok, LF or CRLF, or end of file). `note: a---` does not close the block.
FM_RE = re.compile(r"\A---[ \t]*\r?\n(?:(?P<fm>.*?)\r?\n)?(?P<close>---[ \t]*(?:\r?\n|\Z))", re.S)


def in_scope(rel: str) -> bool:
    if rel in COVERAGE_EXCLUDE or not rel.endswith(".md") or not rel.startswith(SCOPE_ROOTS):
        return False
    parts = rel.split("/")
    if any(p.startswith(".") or p == "__pycache__" for p in parts):
        return False
    name = parts[-1]
    if name.endswith(" TEMPLATE.md") or name.endswith(" Index.md"):
        return False
    if name == "index.md" and rel != f"{_HORIZON_GOALS}/index.md":
        return False  # generated directory indexes; Goals/index.md is the H3 note
    return True


def iter_notes(vault: Path):
    for p in sorted(vault.rglob("*.md")):
        rel = p.relative_to(vault).as_posix()
        if p.is_file() and in_scope(rel):
            yield rel


def load_frontmatter(text: str):
    """(data, error): data is the frontmatter mapping, or None with a reason."""
    m = FM_RE.match(text.lstrip("\ufeff"))  # a leading BOM must not hide the block
    if not m:
        return None, "no frontmatter"
    try:
        data = yaml.safe_load(m.group("fm") or "") or {}
    except yaml.YAMLError:
        data = None
    if not isinstance(data, dict):
        return None, "frontmatter is not a valid YAML mapping"
    return data, None


def model_for(rel: str, data: dict):
    """The model a note must satisfy, decided by where it lives (then its type)."""
    t = data.get("type")
    parts = rel.split("/")
    top = len(parts) == 2
    if rel.startswith(_DAILY + "/"):
        return DailyFrontmatter
    if rel.startswith("raw/"):
        return RawFrontmatter
    if "trails" in parts[:-1]:
        return TrailFrontmatter
    if rel.startswith("Agents/"):
        return AgentFrontmatter if top else NoteFrontmatter
    if rel.startswith(_CONCEPTS + "/") and top:
        return ConceptFrontmatter
    if rel.startswith(_PEOPLE + "/") and top:
        return OrgFrontmatter if t == "org" else PersonFrontmatter
    if rel.startswith(_HORIZON_GOALS + "/") and len(parts) == 3:
        return HorizonFrontmatter if parts[-1] == "index.md" or t == "horizon" else GoalFrontmatter
    if rel.startswith(_HORIZONS + "/") and top:
        return HorizonFrontmatter
    if is_project_rel(rel, _PROJECTS):  # <slug>/<slug>.md (or legacy flat), archive/ too
        return ProjectFrontmatter
    if rel.startswith(_AREAS + "/") and (top or (len(parts) == 3 and parts[1] == "Assets")):
        return AreaFrontmatter
    return NoteFrontmatter  # anything else lives in an owner's folder


def _type_values(model) -> str:
    args = getattr(model.model_fields["type"].annotation, "__args__", ())
    return " or ".join(f"type: {a}" for a in args) or "a type"


def coverage(vault: Path) -> list:
    issues = []
    for rel in iter_notes(vault):
        data, err = load_frontmatter((vault / rel).read_text(encoding="utf-8", errors="replace"))
        if err:
            issues.append(f"{rel}: {err}")
            continue
        model = model_for(rel, data)
        if "type" in model.model_fields and data.get("type") in (None, ""):
            # Models default `type`, so validation alone would accept an empty block.
            issues.append(f"{rel}: type: missing (expected {_type_values(model)})")
        try:
            model.model_validate(data)
        except ValidationError as e:
            for issue in e.errors():
                loc = ".".join(str(p) for p in issue["loc"]) or "(root)"
                issues.append(f"{rel}: {loc}: {issue['msg']}")
    return issues


# A tag is a slug: lowercase letters, digits and hyphens (`home-garden`, never
# `Home`, `home/garden` or `home_garden`). One registry row per tag.
TAG_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TAG_ROW_RE = re.compile(r"^\| `([a-z0-9][a-z0-9-]*)` \|[^|]*\S[^|]*\|\s*$")


def registry(vault: Path):
    """(tags, errors) from SYSTEM/tags.md. Every table row other than the header
    and separator must be a `| <backticked slug> | meaning |` row — a row that doesn't
    parse is an error, never silently dropped."""
    p = vault / "SYSTEM" / "tags.md"
    if not p.exists():
        return set(), []
    tags, errors = set(), []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and (cells[0] == "Tag" or set("".join(cells)) <= set(":- ")):
            continue  # header / separator
        m = TAG_ROW_RE.match(line.strip())
        if m:
            tags.add(m.group(1))
        else:
            errors.append(f"SYSTEM/tags.md:{n}: malformed registry row — use | `slug` | meaning | "
                          "(slug = lowercase letters, digits, hyphens)")
    return tags, errors


def registry_tags(vault: Path) -> set:
    return registry(vault)[0]


def unknown_tags(vault: Path) -> list:
    reg, out = registry(vault)
    if not reg:
        # Fail loud: an absent/empty registry must not make the gate pass silently.
        return out + ["SYSTEM/tags.md: tag registry missing or empty"]
    for rel in iter_notes(vault):
        data, _ = load_frontmatter((vault / rel).read_text(encoding="utf-8", errors="replace"))
        data = data or {}
        tags = data.get("tags") or []
        for t in (tags if isinstance(tags, list) else [tags]):
            if t is None:
                continue
            if data.get("type") is not None and str(t) == str(data["type"]):
                out.append(f"{rel}: tag {str(t)!r} repeats the note's type — drop it")
            elif not TAG_SLUG_RE.match(str(t)):
                out.append(f"{rel}: tag {str(t)!r} is not a slug — lowercase letters, digits and hyphens "
                           "only (e.g. `Home` -> `home`, `home/garden` -> `home-garden`)")
            elif str(t) not in reg:
                out.append(f"{rel}: unknown tag {str(t)!r} — use one from SYSTEM/tags.md or add a row there")
    return out


def run_coverage(argv) -> int:
    vault = Path(argv[argv.index("--vault") + 1]) if "--vault" in argv else REPO_ROOT
    issues, unk = coverage(vault), unknown_tags(vault)
    files = len({i.split(": ", 1)[0] for i in issues})
    rc = 1 if "--strict" in argv and (issues or unk) else 0
    if "--summary" in argv:
        print(f"coverage: {len(issues)} issues in {files} files; {len(unk)} unknown tags")
        return rc
    for line in issues + unk:
        print(line)
    print(f"frontmatter coverage: {len(issues)} issue(s) in {files} file(s); {len(unk)} tag issue(s)")
    return rc


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if "--coverage" in argv:
        return run_coverage(argv)
    errors: list[str] = []
    checked = 0
    for rel, schema in TARGETS:
        folder = REPO_ROOT / rel
        if not folder.is_dir():
            continue
        paths = project_notes(folder) if schema is ProjectFrontmatter else sorted(folder.glob("*.md"))
        for path in paths:
            if _skip(path, folder):
                continue
            checked += 1
            relpath = path.relative_to(REPO_ROOT)
            data, err = _extract_frontmatter(path.read_text(encoding="utf-8"))
            if err:
                errors.append(f"{relpath}: {err}")
                continue
            try:
                if schema == "goals-folder":
                    note_type = data.get("type")
                    if path.name == "index.md" or note_type == "horizon":
                        HorizonFrontmatter.model_validate(data)
                    else:
                        GoalFrontmatter.model_validate(data)
                elif schema == "people-folder":
                    if data.get("type") == "org":
                        OrgFrontmatter.model_validate(data)
                    else:
                        PersonFrontmatter.model_validate(data)
                else:
                    schema.model_validate(data)
            except ValidationError as e:
                for issue in e.errors():
                    loc = ".".join(str(p) for p in issue["loc"]) or "(root)"
                    errors.append(f"{relpath}: {loc}: {issue['msg']}")
    if errors:
        print(f"frontmatter validation: {len(errors)} error(s) in {checked} file(s) checked:")
        for line in errors:
            print(f"  FAIL {line}")
        return 1
    print(f"frontmatter validation: OK ({checked} file(s) checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
