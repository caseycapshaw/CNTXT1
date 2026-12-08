#!/usr/bin/env python3
"""kb_lookup — ranked "where is X / what is X?" search over the vault.

The one call to make before saying anything is missing from the KB. Unlike a raw text
search (every line, every file, unranked), this scores NOTES: title / aliases /
description / tags first, then body, weights compiled notes (areas, people, projects,
concepts) above raw captures and day notes, drops machine noise (logs, generated
stats, rolled-up daily weeks, the Skills mirror), and prints the best matching fact
lines under each hit — so a two-noun query lands on the note that holds the fact,
with the line that states it, not on a page of log lines.

It always says what it searched, so "no match" is a claim about a named scope, not a
shrug. Stdlib only; vault resolved from this file's location; content-folder names
come from kb-folders.json.

Usage:  kb_lookup.py [-n N] TERM [TERM ...]      (CLI wrapper: SYSTEM/bin/kb-lookup.sh)
Also exposed as the `kb_lookup` tool in kb-mcp-server.py.
See: SYSTEM/SCHEMA.md § Lookup rule
"""
import json
import re
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parent.parent.parent
FOLDERS = json.loads((Path(__file__).resolve().parent / "kb-folders.json").read_text())
DAILY = FOLDERS["daily"] + "/"
PROJECT_ARCHIVE = FOLDERS["projects"] + "/archive/"

# Whole path segments / prefixes that are machine output, not knowledge.
SKIP_PARTS = {".git", ".obsidian", ".stfolder", ".stversions", "node_modules", "__pycache__",
              "Skills", "attachments", "excalidraw"}
SKIP_PREFIXES = ("SYSTEM/link-map", "SYSTEM/log.md", "SYSTEM/log/", "SYSTEM/log.d/",
                 "SYSTEM/kb-stats", "SYSTEM/stats/", "SYSTEM/.cache/")
TYPE_WEIGHT = {"area": 1.25, "person": 1.15, "org": 1.15, "project": 1.0, "concept": 1.0,
               "goal": 1.0, "skill": 0.9, "note": 0.8, "raw": 0.5, "daily": 0.3}
SUFFIXES = ("ing", "ers", "er", "es", "s", "ed")
USAGE = "usage: kb-lookup.sh [-n N] TERM [TERM ...]"


def stem(t):
    for suf in SUFFIXES:
        if t.endswith(suf) and len(t) - len(suf) >= 4:
            return t[: -len(suf)]
    return t


def variants(term):
    t = term.lower().strip()
    return {t, stem(t)} - {""}


def word_re(vs):
    return re.compile(r"\b(?:" + "|".join(re.escape(v) for v in sorted(vs, key=len, reverse=True)) + ")", re.I)


def split_front(text):
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    fm, key = {}, None
    for line in text[text.find("\n") + 1:end].splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            fm[key] = val.strip("\"'") if val and not val.startswith("[") else (
                [x.strip(" \"'") for x in val[1:-1].split(",") if x.strip()] if val.startswith("[") else "")
        elif key and re.match(r"^\s*-\s+", line):
            if not isinstance(fm.get(key), list):
                fm[key] = []
            fm[key].append(re.sub(r"^\s*-\s+", "", line).strip(" \"'"))
    return fm, text[end + 4:]


def as_text(v):
    return " ".join(v) if isinstance(v, list) else (v or "")


def iter_notes(vault):
    for p in sorted(vault.rglob("*.md")):
        rel = p.relative_to(vault).as_posix()
        parts = set(p.relative_to(vault).parts)
        if "sync-conflict" in p.name:
            continue
        in_skills = rel.startswith(".claude/skills/")
        if not in_skills and any(x.startswith(".") for x in p.relative_to(vault).parts):
            continue
        if not in_skills and (parts & SKIP_PARTS or rel.startswith(SKIP_PREFIXES)):
            continue
        if rel.startswith(DAILY) and "/" in rel[len(DAILY):]:
            continue  # rolled-up weeks (rollup-daily-weeks.sh); loose current-week notes stay
        yield p, rel, in_skills


def note_type(fm, rel, in_skills):
    t = as_text(fm.get("type")).lower()
    if in_skills:
        return "skill"
    if t in TYPE_WEIGHT:
        return t
    if rel.startswith("raw/"):
        return "raw"
    if rel.startswith(DAILY):
        return "daily"
    if rel.startswith("SYSTEM/"):
        return "note"
    return t or "note"


def lookup(terms, vault=VAULT, limit=8):
    """Return (hits, searched_count, vsets, total_matching).
    hits = [(score, rel, type, description, fact_lines)], at most `limit` (minimum 1)."""
    limit = max(1, limit)
    vsets = [variants(t) for t in terms if t.strip()]
    if not vsets:
        raise ValueError("give at least one plain search term, e.g. kb_lookup passport renewal")
    pats = [word_re(v) for v in vsets]
    scored, searched = [], 0
    for p, rel, in_skills in iter_notes(vault):
        searched += 1
        text = p.read_text(encoding="utf-8", errors="replace")
        fm, body = split_front(text)
        name = (p.parent.name if p.name == "SKILL.md" else p.stem).lower().replace("-", " ").replace("_", " ")
        aliases, desc = as_text(fm.get("aliases")), as_text(fm.get("description"))
        meta = " ".join(as_text(fm.get(k)) for k in ("tags", "role", "relation", "org", "title", "name"))
        h1 = next((m.group(1) for m in re.finditer(r"^#\s+(.+)$", body, re.M)), "")
        heads = re.findall(r"^#{2,4}\s+(.+)$", body, re.M)
        score, matched = 0.0, 0
        for pat, vs in zip(pats, vsets):
            s = 0.0
            if name in vs or name.replace(" ", "") in vs:
                s += 12
            elif pat.search(name):
                s += 8
            if pat.search(aliases):
                s += 8
            if pat.search(h1):
                s += 5
            if pat.search(desc):
                s += 6
            if pat.search(meta):
                s += 3
            s += 2 * min(3, sum(1 for h in heads if pat.search(h)))
            s += 0.6 * min(5, len(pat.findall(body)))
            if s:
                matched += 1
                score += s
        if not matched:
            continue
        if len(pats) > 1:
            score *= (matched / len(pats)) ** 1.5
        ntype = note_type(fm, rel, in_skills)
        w = TYPE_WEIGHT.get(ntype, 0.7)
        if rel.startswith(PROJECT_ARCHIVE):
            w *= 0.7
        scored.append((score * w, rel, ntype, desc, body, matched))
    scored.sort(key=lambda r: (-r[0], r[1]))
    hits = []
    for score, rel, ntype, desc, body, matched in scored[:limit]:
        lines = []
        for ln in body.splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#") or ln.startswith("```"):
                continue
            n = sum(1 for pat in pats if pat.search(ln))
            if n:
                lines.append((n, ln))
        lines.sort(key=lambda x: -x[0])
        facts = [re.sub(r"\s+", " ", ln)[:230] for _, ln in lines[:3]]
        hits.append((round(score, 1), rel, ntype, desc, facts))
    return hits, searched, vsets, len(scored)


def render(terms, vault=VAULT, limit=8):
    limit = max(1, limit)
    hits, searched, vsets, total = lookup(terms, vault, limit)
    head = (f'kb-lookup "{" ".join(terms)}" — {total} matching notes of {searched} searched '
            f"(terms: {', '.join(sorted(set().union(*vsets)))})")
    scope = ("Scope: every Markdown note in the vault — root files, areas, people, projects, concepts, horizons, "
             "raw captures, loose (not rolled-up) day notes, SYSTEM/ docs (nested ones are searched too), skills. "
             "Excluded as noise: logs, generated stats and link map, rolled-up daily weeks, the Skills mirror, "
             "attachments and excalidraw folders, hidden folders.")
    if not hits:
        return (f"{head}\nNO MATCH. This is a claim about that scope only — before saying it is missing, "
                f"try synonyms / a related noun, a literal text search (`kb_search` / `rg -i --hidden`), "
                f"and the folder indexes.\n{scope}")
    out = [head]
    for i, (score, rel, ntype, desc, facts) in enumerate(hits, 1):
        out.append(f"{i}. {rel} [{ntype}] ({score})" + (f" — {desc[:170]}" if desc else ""))
        out.extend(f"     · {f}" for f in facts)
    if total > limit:
        out.append(f"({total - limit} more matches — add a term or raise -n)")
    out.append(scope)
    return "\n".join(out)


def main(argv):
    limit, terms, i = 8, [], 0
    while i < len(argv):
        if argv[i] == "-n":
            try:
                limit = int(argv[i + 1])
            except (IndexError, ValueError):
                print(f"kb-lookup: -n needs a whole number. {USAGE}", file=sys.stderr); return 2
            i += 2
        else:
            terms.append(argv[i]); i += 1
    if not argv:
        print(__doc__); return 2
    if not any(t.strip() for t in terms):
        print(f"kb-lookup: no search term given. {USAGE}", file=sys.stderr); return 2
    print(render(terms, VAULT, limit)); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
