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
# A sentence that starts "Use …" (Use when / Use monthly / Use ad-hoc, after …) or "Explicit invocation …"
# — not "use" anywhere in the text. A line start counts (literal block scalars keep their newlines);
# a period after e.g. / i.e. / etc. does not end a sentence.
WHEN_RE = re.compile(r"(?:^|(?<!e\.g)(?<!i\.e)(?<!etc)[.;:!?]\s+)(?:use\b|explicit invocation\b)", re.I | re.M)
MD_LINK_RE = re.compile(r"\]\(\s*(?:<([^>\n]+)>|([^)\s]+))(?:\s+\"[^\"]*\")?\s*\)")  # <angle form> allows spaces
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
BLOCK_HEADER_RE = re.compile(r"^([>|])(?:[1-9][+-]?|[+-][1-9]?)?\s*(?:#.*)?$")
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
        hb = BLOCK_HEADER_RE.match(first)
        if hb:
            sep = "\n" if hb.group(1) == "|" else " "
            return sep.join(cont).strip()
        if first[:1] in "\"'" and first[-1:] == first[:1] and len(first) > 1 and not cont:
            return first[1:-1]
        return " ".join([first] + [c for c in cont if c]).strip().strip('"\'')
    return ""


def _child_lines(fm: str, key: str) -> List[str]:
    """The direct child lines of a top-level mapping key (e.g. `metadata:`)."""
    lines = fm.splitlines()
    for i, line in enumerate(lines):
        if not re.match(r"^%s:\s*(#.*)?$" % re.escape(key), line):
            continue
        block = []
        for nxt in lines[i + 1:]:
            if nxt.strip() and not nxt[:1].isspace():
                break
            if nxt.strip():
                block.append(nxt)
        if not block:
            return []
        indent = len(block[0]) - len(block[0].lstrip())
        return [b[indent:] for b in block if len(b) - len(b.lstrip()) == indent]
    return []


def _read(path: Path, problems: List[str], label: str) -> str:
    """Read UTF-8; a file that isn't valid UTF-8 is a FAIL (named), never a crash."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        problems.append(f"{label}: not valid UTF-8 — re-save it as UTF-8")
        return path.read_text(encoding="utf-8", errors="replace")


def _link_targets(text: str) -> List[str]:
    """Local link targets in markdown links and [[wikilinks]], anchors and URL-encoding removed."""
    from urllib.parse import unquote
    out = []
    for angle, bare in MD_LINK_RE.findall(text):
        t = angle or bare
        if re.match(r"^[a-z][a-z0-9+.-]*:", t, re.I):  # http:, mailto:, obsidian: …
            continue
        t = unquote(t.split("#", 1)[0])
        if t:
            out.append(t)
    out += [w.strip() for w in WIKILINK_RE.findall(text) if w.strip()]
    return out


def _resolve(folder: Path, base: Path, target: str):
    """The skill-folder .md file a link target points at, or None (outside the folder / not a file there)."""
    cands = [target] if target.endswith(".md") else [target + ".md", target]
    root = folder.resolve()
    for c in cands:
        for start in (base, folder):
            p = (start / c).resolve()
            if p.is_file() and p.suffix == ".md" and (p == root or root in p.parents):
                return p
    if not target.endswith(".md") or "/" not in target:  # wikilink-style bare name: match by stem
        stem = Path(target).name[:-3] if target.endswith(".md") else Path(target).name
        for p in folder.rglob("*.md"):
            if p.stem == stem:
                return p.resolve()
    return None


def check_skill(folder: Path) -> List[str]:
    slug = folder.name
    p = folder / "SKILL.md"
    if not p.is_file():
        return [f"{slug}: no SKILL.md"]
    out: List[str] = []
    text = _read(p, out, f"{slug}: SKILL.md")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return out + [f"{slug}: no YAML frontmatter"]
    fm, body = m.groups()
    if re.search(r"^\s+alias_of:", fm, re.M):
        return out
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
    if not any(re.match(r"^version:\s*[^\s#]", c) for c in _child_lines(fm, "metadata")):
        out.append(f"{slug}: metadata.version missing (add `version: \"1.0\"` under `metadata:`)")
    if len(body.splitlines()) >= BODY_MAX:
        out.append(f"{slug}: SKILL.md body {len(body.splitlines())} lines ≥ {BODY_MAX} — split into reference files")
    skill_md = p.resolve()
    linked = {_resolve(folder, folder, t) for t in _link_targets(body)}
    for ref in sorted(folder.rglob("*.md")):
        if ref.name == "SKILL.md":
            continue
        rel = ref.relative_to(folder).as_posix()
        rtext = _read(ref, out, f"{slug}: {rel}")
        if ref.resolve() not in linked:
            out.append(f"{slug}: {rel} not linked from SKILL.md (add a markdown link or [[wikilink]]; references must be one level deep)")
        further = {_resolve(folder, ref.parent, t) for t in _link_targets(rtext)} - {None, skill_md, ref.resolve()}
        if further:  # back-links to SKILL.md and links out of the skill folder are fine
            out.append(f"{slug}: {rel} links another .md file in the skill — keep references one level deep from SKILL.md")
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
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", p.read_text(encoding="utf-8", errors="replace"), re.S) if p.is_file() else None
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
