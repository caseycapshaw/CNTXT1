#!/usr/bin/env python3
"""check_skills.py — enforce the mechanical skill-authoring rules on every canonical skill.

Standard: [[skill-authoring-best-practices]] (Anthropic's Skill authoring best practices),
applied to every skill. Lint check 21 runs this; a violation is a FAIL.

Checks, per `.claude/skills/<slug>/SKILL.md` (alias stubs with `metadata.alias_of` are skipped):
  - name: present, == folder, ≤64 chars, [a-z0-9-] only, no "claude"/"anthropic"
  - description: present, ≤1024 chars, no <tags>, says when to use it (a sentence starting "Use …", e.g. "Use when …")
  - metadata.version present (bumped on every ADOPTED line in SYSTEM/skill-impact.md)
  - SKILL.md body < 500 lines
  - every other .md in the folder is linked from SKILL.md (references one level deep),
    links no further .md file itself, and starts with a "Contents" list if > 100 lines
Plus one WARN (never FAILs — exit code is unaffected): dated detail in `## Steps` / `## Gotchas`
(a YYYY-MM-DD date or "currently", outside code, wikilinks and raw/ paths) — incidents and
one-off facts belong in `## History`, steps stay timeless.
The rest of the judgment rules (degrees of freedom, loops, conciseness…) stay a review pass
([[Author a Skill]] step 4).

Usage: python3 SYSTEM/bin/check_skills.py [--root .claude/skills]   # exit 0 clean, 1 problems
Stdlib only.
"""
import re
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent.parent.parent / ".claude" / "skills"
NAME_RE = re.compile(r"^[a-z0-9-]{1,64}$")
TAG_RE = re.compile(r"<[a-zA-Z/][^>]*>")
# A sentence that starts "Use …" (Use when / Use monthly / Use ad-hoc, after …) — not "use" anywhere in the text.
WHEN_RE = re.compile(r"(^|[.;:!?]\s+)use\b|explicit invocation", re.I)
MD_LINK_RE = re.compile(r"\]\((?!https?:)([^)#]+\.md)\)")
TOC_RE = re.compile(r"^#+\s*(contents|table of contents)\b", re.I | re.M)
DATED_RE = re.compile(r"\b20\d\d-\d\d-\d\d\b|\bcurrently\b", re.I)
TIMELESS_SECTION_RE = re.compile(r"^## (Steps|Gotchas)", re.M)
BODY_MAX = 500
REF_TOC_OVER = 100


def _field(fm: str, key: str) -> str:
    """Top-level scalar value of `key`, including YAML block scalars (`>`, `>-`, `|`, `|-` …)
    and plain multi-line continuations (more-indented lines after the key)."""
    lines = fm.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^%s:\s*(.*)$" % re.escape(key), line)
        if not m:
            continue
        first = m.group(1).strip()
        cont = []
        for nxt in lines[i + 1:]:
            if nxt.strip() and not nxt[:1].isspace():
                break
            cont.append(nxt.strip())
        while cont and not cont[-1]:
            cont.pop()
        if re.match(r"^[>|][+-]?\d*$", first):
            sep = "\n" if first.startswith("|") else " "
            return sep.join(cont).strip()
        if first[:1] in "\"'" and first[-1:] == first[:1] and len(first) > 1 and not cont:
            return first[1:-1]
        return " ".join([first] + [c for c in cont if c]).strip().strip('"\'')
    return ""


def check_skill(folder: Path) -> List[str]:
    slug = folder.name
    p = folder / "SKILL.md"
    if not p.is_file():
        return [f"{slug}: no SKILL.md"]
    text = p.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return [f"{slug}: no YAML frontmatter"]
    fm, body = m.groups()
    if re.search(r"^\s+alias_of:", fm, re.M):
        return []
    out = []
    name = _field(fm, "name")
    if not name:
        out.append(f"{slug}: missing name")
    else:
        if not NAME_RE.match(name):
            out.append(f"{slug}: name '{name}' must be ≤64 chars of a-z, 0-9, -")
        if re.search(r"claude|anthropic", name):
            out.append(f"{slug}: name '{name}' uses a reserved word (claude/anthropic)")
        if name != slug:
            out.append(f"{slug}: name '{name}' ≠ folder name")
    desc = _field(fm, "description")
    if not desc:
        out.append(f"{slug}: missing description")
    else:
        if len(desc) > 1024:
            out.append(f"{slug}: description {len(desc)} chars > 1024")
        if TAG_RE.search(desc):
            out.append(f"{slug}: description contains an XML-style tag (use {{placeholder}})")
        if not WHEN_RE.search(desc):
            out.append(f"{slug}: description doesn't say when to use it (add a sentence starting 'Use when …')")
    if not re.search(r"^\s+version:\s*\S", fm, re.M):
        out.append(f"{slug}: metadata.version missing")
    if len(body.splitlines()) >= BODY_MAX:
        out.append(f"{slug}: SKILL.md body {len(body.splitlines())} lines ≥ {BODY_MAX} — split into reference files")
    for ref in sorted(folder.rglob("*.md")):
        if ref.name == "SKILL.md":
            continue
        rel = ref.relative_to(folder).as_posix()
        rtext = ref.read_text(encoding="utf-8")
        if rel not in body and ref.name not in body:
            out.append(f"{slug}: {rel} not linked from SKILL.md (references must be one level deep)")
        if any(Path(t).name != "SKILL.md" for t in MD_LINK_RE.findall(rtext)):  # back-links to SKILL.md are fine
            out.append(f"{slug}: {rel} links another .md file — keep references one level deep from SKILL.md")
        n = len(rtext.splitlines())
        if n > REF_TOC_OVER and not TOC_RE.search(rtext[:4000]):
            out.append(f"{slug}: {rel} is {n} lines — start it with a '## Contents' list")
    return out


def _scrub(text: str) -> str:
    """Drop the places a date is a pointer, not a claim: code, wikilinks, raw/ paths."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"\[\[[^\]]*\]\]", "", text)
    text = re.sub(r"`[^`]*`", "", text)
    return re.sub(r"\S*raw/\S*", "", text)


def warn_skill(folder: Path) -> List[str]:
    """Timeless-body WARN: dated detail in Steps/Gotchas belongs in ## History."""
    p = folder / "SKILL.md"
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", p.read_text(encoding="utf-8"), re.S) if p.is_file() else None
    if not m or re.search(r"^\s+alias_of:", m.group(1), re.M):
        return []
    parts = re.split(r"^(## .*)$", m.group(2), flags=re.M)
    out = []
    for head, sect in zip(parts[1::2], parts[2::2]):
        if not TIMELESS_SECTION_RE.match(head):
            continue
        for line in _scrub(sect).splitlines():
            if DATED_RE.search(line):
                out.append(f"{folder.name}: dated detail in '{head[3:]}' — move to ## History: {line.strip()[:90]}")
    return out


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[args.index("--root") + 1]) if "--root" in args else ROOT
    problems = []
    for folder in sorted(d for d in root.iterdir() if d.is_dir()):
        problems += check_skill(folder)
    for p in problems:
        print(f"FAIL {p}")
    for folder in sorted(d for d in root.iterdir() if d.is_dir()):
        for w in warn_skill(folder):
            print(f"WARN {w}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
