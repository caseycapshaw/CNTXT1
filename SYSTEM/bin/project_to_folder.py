#!/usr/bin/env python3
"""project_to_folder.py — move a flat project note into its own folder.

    python3 SYSTEM/bin/project_to_folder.py --all              # dry run: what would move
    python3 SYSTEM/bin/project_to_folder.py --all --write      # do it
    python3 SYSTEM/bin/project_to_folder.py my-slug --write    # one project, by slug or path

<projects>/<slug>.md -> <projects>/<slug>/<slug>.md (archive/ the same way), the layout
lint check 6a requires (<projects> = the "projects" folder in kb-folders.json). If a
sibling folder <projects>/<slug>/ already exists, the note moves into it and its files
stay where they are; otherwise the folder is created. Relative Markdown links in the
moved note (`[t](<slug>/file.md)`, `[t](../SYSTEM/x.md)`) are rewritten so they still
reach the same file; links whose target doesn't exist relative to the note and
[[wikilinks]] are left alone (wikilinks resolve by name, and the note keeps its name).
Bare, `<angle bracket>` and `"titled"` link forms are all handled; the form, the
title and any #anchor are kept.

Links INTO a moved note are rewritten too, in every other .md file of the vault
(.claude/ included; .git, .obsidian, sync-tool folders and symlinks skipped), so
earlier runs and later runs fit together. Left alone, with a WARN naming the stale
links, is text SCHEMA says machines never rewrite: raw/, SYSTEM/log.md + log/ +
log.d/, SYSTEM/decisions.md, the journals, SYSTEM/skill-impact.md and trails/
(append-only), notes with
`author_type: human` in their frontmatter, and the lines of a `> [!human]` callout
(nested or in a list item too, up to the next blank line); also files that aren't
valid UTF-8. Skipped silently: the generated Skills/ and Agents/*.md mirrors
(regen-all.sh rebuilds them from .claude/), but not the hand-kept `* TEMPLATE.md`
files there. An edited linking note gets its own mtime + 1 ms (SCHEMA), so a sync tool
prefers a concurrent human edit made elsewhere. A linking note that changes, vanishes or can't be written while the
run is going is left alone with a WARN, and the run exits 3 (links left stale).
The moved note gets the same care: its `> [!human]` lines are left alone with a
WARN, a note with `author_type: human` is refused (move it by hand), it is
rewritten atomically, and if it changed after the plan read it nothing moves
(an edit landing mid-run is kept: that note moves unrewritten, with a WARN, exit 3).
A moved note that vanishes mid-run, whose <slug>/<slug>.md appears meanwhile (a sync
tool delivering a copy), or whose <slug>/ has become a symlink, is left where it was with
a WARN (exit 3). The copy and the symlink are checked right before each move, not
atomically with it (a file landing in that instant is still replaced). The other notes
still move, no link is re-pointed at a note that didn't, the links of a note left behind
follow the notes that did, and a copy that appeared is left alone, with a WARN if its
links are now stale. A folder that can't be listed is skipped with a WARN (its links aren't checked, as with an
unreadable note; the exit code doesn't count them).
Unknown options, and --all together with a slug, are refused (exit 2). Not rewritten: reference-style link
definitions (`[1]: path.md`), links that match only by letter case, links whose
file name is half percent-encoded or in another Unicode normal form than the file
(kebab-case slugs avoid both), and links in symlinked files. Links inside code spans and fences are rewritten like any other.

Links to another project in the same batch point at where that project ends up.
Safe by default: dry run unless --write (the dry run prints exactly the moves and
edits --write makes); line endings and bytes outside the rewritten links are kept.
Every note is read and decoded and every write checked for permission before
anything moves; it refuses to overwrite an existing <slug>/<slug>.md, a file in the
folder's place, a symlinked note, a note that isn't valid UTF-8, a name that clashes
with a sibling only by letter case (Shed.md beside shed/ — one folder on macOS), a
note named archive.md or trails.md (reserved folder names), a planned write without
permission, or anything that isn't a flat project note (nothing moves if any one is
refused). --vault PATH points at another vault
(tests). Afterwards run SYSTEM/bin/regen-all.sh (link map + indexes).
"""
import contextlib
import os
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import quote, unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kb_projects import NOT_DIRS, PROJECTS, flat_project_notes  # noqa: E402

# [text]( target [ "title" | 'title' | (title) ] ) — target bare or <angle bracketed>
LINK = re.compile(r"""(!?\[[^\]\n]*\]\()(<[^<>\n]+>|[^)\s<][^)\s]*)"""
                  r"""((?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'|\([^()\n]*\)))?[ \t]*\))""")
SKIP = ("http:", "https:", "mailto:", "obsidian:", "#", "/")
SKIP_DIRS = {".git", ".obsidian", ".stfolder", ".stversions", ".trash", ".venv", "node_modules", "__pycache__"}


class _Changed(Exception):
    """A linking note changed on disk between the plan and the write."""


def _key(p) -> str:
    return os.path.normpath(os.path.abspath(p))


def rewrite(text: str, old_dir: Path, new_dir: Path, plan_map: dict, only_plan: bool = False):
    """Re-point relative Markdown links of a note moving old_dir -> new_dir. A link to
    any note in the move plan points at that note's final path; with only_plan, every
    other link is left alone. -> (text, [changes])."""
    changed = []

    def fix(m):
        target = m.group(2)
        angle = target.startswith("<")
        inner = target[1:-1] if angle else target
        if inner.startswith(SKIP) or re.match(r"^[a-z][a-z0-9+.-]*:", inner):
            return m.group(0)
        path, _, frag = inner.partition("#")
        if not path:
            return m.group(0)
        old_abs = _key(old_dir / unquote(path))
        final = plan_map.get(old_abs)
        if final is None:
            if only_plan or not os.path.exists(old_abs):
                return m.group(0)
            final = old_abs
        rel = os.path.relpath(final, new_dir)
        new = quote(rel, safe="/().-_~") if "%" in path or (not angle and re.search(r"\s", rel)) else rel
        new += ("#" + frag) if frag else ""
        new = f"<{new}>" if angle else new
        if new != target:
            changed.append(f"{target} -> {new}")
        return m.group(1) + new + m.group(3)

    return LINK.sub(fix, text), changed


def _case_clash(src: Path) -> list:
    """Siblings whose name equals the note's or its folder's only up to letter case —
    one name on a case-insensitive disk (macOS), two that a sync tool can't merge."""
    want = {src.stem.casefold(), src.name.casefold()}
    return sorted(n for n in os.listdir(src.parent)
                  if n.casefold() in want and n not in (src.stem, src.name))


def _taken(folder: Path, name: str):
    """The name already in folder that equals name up to letter case, or None."""
    return next((n for n in os.listdir(folder) if n.casefold() == name.casefold()), None)


def _move(src: Path, dest: Path, vault: Path):
    """Move src to dest unless something already sits there (any letter case), e.g. a
    copy a sync tool delivered since the plan. A check, then a rename: a file landing
    in the instant between them is still replaced. Closing that needs a no-replace
    rename the standard library doesn't offer; a hard link + unlink would instead risk
    losing an edit saved to src in its own gap."""
    there = _taken(dest.parent, dest.name)
    if there:
        raise FileExistsError(0, f"{(dest.parent / there).relative_to(vault)} appeared meanwhile")
    os.rename(src, dest)  # same filesystem: atomic, keeps the file's identity


def _vault_notes(vault: Path, warns: list):
    """Every .md file of the vault a link could live in (no symlinks, no tool folders).
    A folder that can't be listed is skipped with a WARN in warns."""
    def unreadable(e):
        rel = Path(e.filename).relative_to(vault) if Path(e.filename).is_relative_to(vault) else e.filename
        warns.append(f"skipped {rel}/: can't read the folder ({e.strerror}) — check the links in it by hand")
    for root, dirs, files in os.walk(vault, onerror=unreadable):  # does not follow symlinked folders
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            p = Path(root) / name
            if name.endswith(".md") and not p.is_symlink():
                yield p


APPEND_ONLY = ("SYSTEM/log.md", "SYSTEM/decisions.md", "SYSTEM/Journal.md", "SYSTEM/skill-impact.md",
               "Agents/life-coach/journal-log.md")
APPEND_ONLY_DIRS = ("raw/", "SYSTEM/log/", "SYSTEM/log.d/")
# author_type: human inside the frontmatter only (stops at the closing ---)
HUMAN_FM_RE = re.compile(r"\A\ufeff?---[ \t]*\r?\n(?:(?!---[ \t]*\r?$)[^\n]*\n)*?"  # [^\n]: no CRLF backtracking
                         r"author_type[ \t]*:[ \t]*[\"'\[]?human[\"'\]]?[ \t]*(?:#.*)?\r?$", re.M | re.I)
# [!human] after any mix of blockquote and list markers: `> [!human]`, `> > [!human]`, `- > [!human]`, `> - > [!human]`
CALLOUT_START_RE = re.compile(r"^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+|>[ \t]*)*>[ \t]*\[!human\]", re.I)


def _protected_file(rel: Path, text: str) -> str:
    """Why SCHEMA forbids a machine rewrite of this file, or ''."""
    r = rel.as_posix()
    if r in APPEND_ONLY or r.startswith(APPEND_ONLY_DIRS) or "trails" in rel.parts[:-1]:
        return "append-only"
    if HUMAN_FM_RE.match(text):
        return "author_type: human"
    return ""


def _rewrite_outside_human(text: str, old_dir: Path, new_dir: Path, plan_map: dict, only_plan: bool):
    """rewrite() everywhere except the lines of `> [!human]` callouts (nested or in a
    list item too). A callout runs to the next blank line: `>` lines and lazy
    continuation lines both stay in it (when in doubt, protect).
    -> (new_text, changed, stale) — stale = changes it left in callout lines."""
    chunks, cur, in_callout = [], [], False   # [(is_callout, text)]
    for ln in text.splitlines(keepends=True):
        callout = CALLOUT_START_RE.match(ln) is not None or (in_callout and ln.strip() != "")
        if cur and callout != in_callout:
            chunks.append((in_callout, "".join(cur)))
            cur = []
        in_callout = callout
        cur.append(ln)
    if cur:
        chunks.append((in_callout, "".join(cur)))
    out, changed, stale = [], [], []
    for callout, chunk in chunks:
        new, ch = rewrite(chunk, old_dir, new_dir, plan_map, only_plan=only_plan)
        if callout:
            out.append(chunk)
            stale += ch
        else:
            out.append(new)
            changed += ch
    return "".join(out), changed, stale


def _incoming(vault: Path, pairs: list, plan_map: dict, appeared=frozenset()):
    """Edits that re-point links in other notes at the moved notes. Files in appeared
    (keys of files that turned up where a note was to move) are left alone with a WARN.
    -> ([(path, original_bytes, new_bytes, changes)], [warnings])"""
    moving = {_key(p) for pair in pairs for p in pair}  # dest too: a rescan runs after the moves
    needles = {s for src, _ in pairs for s in (src.stem.encode(), quote(src.stem).encode())}
    edits, warns = [], []
    for f in _vault_notes(vault, warns):
        if _key(f) in moving:
            continue
        rel = f.relative_to(vault)
        try:
            data = f.read_bytes()
        except OSError as e:
            warns.append(f"skipped {rel}: can't read it ({e.strerror}) — check its links by hand")
            continue
        if not any(n in data for n in needles):
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            warns.append(f"skipped {rel}: not valid UTF-8 — check its links by hand")
            continue
        new_text, changed, stale = _rewrite_outside_human(text, f.parent, f.parent, plan_map, only_plan=True)
        if not changed and not stale:
            continue
        top = rel.parts[0]
        if (top == "Skills" or (top == "Agents" and len(rel.parts) == 2)) and not f.name.endswith(" TEMPLATE.md"):
            continue  # generated mirror: regen-all.sh rebuilds it from .claude/ (templates are hand-kept)
        why = "it appeared during the run" if _key(f).casefold() in appeared else _protected_file(rel, text)
        if why:
            warns.append(f"left {rel} alone ({why}); now stale: " + ", ".join(changed + stale))
            continue
        if stale:
            warns.append(f"left the > [!human] lines of {rel} alone; now stale there: " + ", ".join(stale))
        if changed:
            edits.append((f, data, new_text.encode("utf-8"), changed))
    return edits, warns


def _blocked(moves: list, edits: list) -> list:
    """Every path a --write would fail on for lack of permission."""
    need = []
    for src, dest, data, new_data, _ in moves:
        need += [(src.parent, os.W_OK | os.X_OK)]
        if dest.parent.is_dir():
            need += [(dest.parent, os.W_OK | os.X_OK)]
        if new_data != data:
            need += [(src, os.W_OK)]
    for f, *_ in edits:  # the edit writes a temp file beside the note, then renames it over
        need += [(f, os.W_OK), (f.parent, os.W_OK | os.X_OK)]
    out = []
    for p, mode in need:
        if not os.access(p, mode) and p not in out:
            out.append(p)
    return out


def plan(vault: Path, args: list, all_flat: bool):
    """Every check, read, decode and permission test happens here, before anything moves.
    -> ([(src, dest, original_bytes, new_bytes, changes)],
        [(path, original_bytes, new_bytes, changes)], [warnings], [errors])"""
    projects = vault / PROJECTS
    homes = (projects, projects / "archive")
    if all_flat:
        sources = flat_project_notes(projects)
    else:
        sources = []
        for a in args:
            p = Path(a)
            if not p.suffix and len(p.parts) == 1:  # a bare slug: live first, then archive
                hits = [h / f"{a}.md" for h in homes if (h / f"{a}.md").is_file()]
                p = hits[0] if hits else projects / f"{a}.md"
            p = p if p.is_absolute() else vault / p
            if _key(p) not in {_key(s) for s in sources}:  # named twice (slug and path): one move
                sources.append(p)
    flat = flat_project_notes(projects)
    pairs, texts, errors = [], {}, []
    for src in sources:
        shown = src.relative_to(vault) if src.is_relative_to(vault) else src
        if src.is_symlink():
            errors.append(f"refusing {shown}: symlink — move it by hand")
            continue
        if src.parent not in homes or not src.is_file() or src not in flat:
            errors.append(f"not a flat project note: {shown}")
            continue
        if src.stem.casefold() in NOT_DIRS:
            errors.append(f"refusing {shown}: '{src.stem}' is a reserved folder name under {PROJECTS}/ "
                          f"— rename the note (e.g. {src.stem}-project.md), then rerun")
            continue
        clash = _case_clash(src)
        if clash:
            errors.append(f"refusing {shown}: name differs only by letter case from "
                          + ", ".join(str((src.parent / n).relative_to(vault)) for n in clash)
                          + " (one name on macOS) — rename one, then rerun")
            continue
        folder = src.parent / src.stem
        dest = folder / src.name
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            errors.append(f"refusing: {folder.relative_to(vault)} exists and is not a plain folder")
            continue
        try:
            inside = _taken(folder, src.name) if folder.is_dir() else None
        except OSError as e:
            errors.append(f"refusing {shown}: can't read {folder.relative_to(vault)}/ ({e.strerror})")
            continue
        if dest.exists() or inside:
            errors.append(f"refusing to overwrite {(folder / (inside or src.name)).relative_to(vault)}")
            continue
        try:
            data = src.read_bytes()
        except OSError as e:
            errors.append(f"refusing {shown}: can't read it ({e.strerror})")
            continue
        try:
            texts[src] = (data, data.decode("utf-8"))
        except UnicodeDecodeError as e:
            errors.append(f"refusing {shown}: not valid UTF-8 ({e.reason} at byte {e.start}) — fix the encoding first")
            continue
        if HUMAN_FM_RE.match(texts[src][1]):
            errors.append(f"refusing {shown}: author_type: human — its links would need rewriting, "
                          "which SCHEMA leaves to you; move it by hand")
            continue
        pairs.append((src, dest))
    plan_map = {_key(src): _key(dest) for src, dest in pairs}
    moves, own_warns = [], []
    for src, dest in pairs:
        data, text = texts[src]
        new_text, changed, stale = _rewrite_outside_human(text, src.parent, dest.parent, plan_map, only_plan=False)
        if stale:
            own_warns.append(f"left the > [!human] lines of {src.relative_to(vault)} alone; "
                             "they break when it moves: " + ", ".join(stale))
        moves.append((src, dest, data, new_text.encode("utf-8"), changed))  # bytes: CRLF stays CRLF
    edits, warns = _incoming(vault, pairs, plan_map) if pairs else ([], [])
    warns = own_warns + warns
    blocked = _blocked(moves, edits)
    if blocked:
        errors.append("refusing: no write permission on "
                      + ", ".join(str(p.relative_to(vault)) for p in blocked) + " — fix permissions, then rerun")
    return moves, edits, warns, errors


def _repoint(vault: Path, planned: list, done: list):
    """The moves, edits and warnings again, for only the notes in done (the ones that
    really moved): links to a note left where it was keep working, and every other note
    is rescanned like at planning, a note left behind included.
    -> (moves, edits, warnings)"""
    real = {_key(src): _key(dest) for src, dest, *_ in done}
    moves, warns = [], []
    for src, dest, data, *_ in done:
        new, changed, stale = _rewrite_outside_human(data.decode("utf-8"), src.parent, dest.parent, real, False)
        moves.append((src, dest, data, new.encode("utf-8"), changed))
        if stale:
            warns.append(f"left the > [!human] lines of {dest.relative_to(vault)} alone; now stale there: "
                         + ", ".join(stale))
    appeared = set()  # what turned up where a skipped note was to move, in any letter case
    # (folder too: Beta/beta.md is beta/beta.md on macOS) — casefolded keys; not ours to edit
    for _, dest, *_ in planned:
        if _key(dest) not in real.values() and dest.parent.is_dir() and not dest.parent.is_symlink():
            with contextlib.suppress(OSError):
                there = _taken(dest.parent, dest.name)
                if there:
                    appeared.add(_key(dest.parent / there).casefold())
    edits, incoming_warns = (_incoming(vault, [(src, dest) for src, dest, *_ in done], real, appeared)
                             if done else ([], []))
    return moves, edits, warns + incoming_warns


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    vault = Path(__file__).resolve().parents[2]
    if "--vault" in argv:
        i = argv.index("--vault")
        if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
            print("--vault needs a path", file=sys.stderr)
            return 2
        vault = Path(argv[i + 1]).resolve()
        del argv[i:i + 2]
    write = "--write" in argv
    unknown = [a for a in argv if a.startswith("--") and a not in ("--write", "--all")]
    if unknown:
        print(f"unknown option {unknown[0]}", file=sys.stderr)
        return 2
    args = [a for a in argv if not a.startswith("--")]
    if "--all" not in argv and not args:
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    if "--all" in argv and args:
        print(f"--all takes no slug or path (got {args[0]}) — use one or the other", file=sys.stderr)
        return 2
    moves, edits, warns, errors = plan(vault, args, "--all" in argv)
    for e in errors:
        print(f"ERROR {e}", file=sys.stderr)
    if errors:
        print("nothing moved", file=sys.stderr)
        return 1
    for w in warns:
        print(f"WARN {w}", file=sys.stderr)
    if write:  # compare-and-swap for the moved notes: an edit since the plan read them stops the run
        moved_on = [src for src, _, data, *_ in moves if not src.is_file() or src.read_bytes() != data]
        if moved_on:
            print("ERROR changed while planning: " + ", ".join(str(s.relative_to(vault)) for s in moved_on)
                  + "\nnothing moved — rerun", file=sys.stderr)
            return 1
    stale = 0
    existing = {dest.parent for _, dest, *_ in moves if dest.parent.is_dir()}
    if write:  # 1. every rename first, so the links below can follow only the moves that happened
        done = []
        for src, dest, data, new_data, changed in moves:
            made = not dest.parent.exists()
            try:
                if dest.parent.is_symlink():  # checked at planning, re-checked here (check-then-act, like _move)
                    raise FileExistsError(0, f"{dest.parent.relative_to(vault)} is now a symlink")
                dest.parent.mkdir(exist_ok=True)
                _move(src, dest, vault)
            except OSError as e:
                why = "vanished" if isinstance(e, FileNotFoundError) and not src.exists() else e.strerror
                print(f"WARN {src.relative_to(vault)} not moved ({why}) — left where it was; "
                      "links to it are left alone", file=sys.stderr)
                stale += 1
                if made:
                    with contextlib.suppress(OSError):
                        dest.parent.rmdir()
                continue
            done.append((src, dest, data, new_data, changed))
        if len(done) < len(moves):  # links follow only the moves that happened, not the planned ones
            print("WARN some notes didn't move — rescanning; the WARN lines below replace the ones above",
                  file=sys.stderr)
            moves, edits, warns = _repoint(vault, moves, done)
            for w in warns:
                print(f"WARN {w}", file=sys.stderr)
    for src, dest, data, new_data, changed in moves:  # 2. rewrite the moved notes' own links
        kept = " (into existing folder)" if dest.parent in existing else ""
        print(f"{'MOVE' if write else 'would move'} {src.relative_to(vault)} -> "
              f"{dest.relative_to(vault)}{kept}" + "".join(f"\n    link {c}" for c in changed))
        if not write or new_data == data:
            continue
        tmp = dest.with_name(f".{dest.name}.p2f-{secrets.token_hex(4)}.tmp")
        try:
            if dest.read_bytes() != data:  # compare-and-swap: an edit landed since the plan read it
                raise _Changed()
            st = dest.stat()
            tmp.write_bytes(new_data)
            os.chmod(tmp, st.st_mode & 0o7777)
            os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
            os.replace(tmp, dest)  # atomic: the note is whole, old links or new
        except _Changed:
            print(f"WARN {dest.relative_to(vault)} was edited during the run — moved with your edit, "
                  "its own links not rewritten; fix them by hand", file=sys.stderr)
            stale += 1
        except OSError as e:
            print(f"WARN {dest.relative_to(vault)} moved but its links couldn't be rewritten "
                  f"({e.strerror}) — fix them by hand", file=sys.stderr)
            stale += 1
        finally:
            if tmp.exists():
                tmp.unlink()
    bad_edits = 0
    for f, data, new_data, changed in edits:
        links = "".join(f"\n    link {c}" for c in changed)
        if not write:
            print(f"would edit {f.relative_to(vault)}{links}")
            continue
        tmp = f.with_name(f".{f.name}.p2f-{secrets.token_hex(4)}.tmp")
        try:
            if f.read_bytes() != data:  # compare-and-swap: never clobber a note edited meanwhile
                raise _Changed("changed while running")
            st = f.stat()
            tmp.write_bytes(new_data)
            os.chmod(tmp, st.st_mode & 0o7777)
            # the note's own mtime + 1 ms (SCHEMA): a sync tool that sees a concurrent
            # human edit elsewhere keeps the human's newer copy, not this one
            os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
            os.replace(tmp, f)  # atomic: a crash leaves the old note or the new one, never half
        except (OSError, _Changed) as e:
            why = "vanished while running" if isinstance(e, FileNotFoundError) else (
                str(e) if isinstance(e, _Changed) else f"couldn't be written ({e.strerror})")
            print(f"WARN {f.relative_to(vault)} {why} — not edited; fix its links by hand", file=sys.stderr)
            stale += 1
            bad_edits += 1
            continue
        finally:
            if tmp.exists():
                tmp.unlink()
        print(f"EDIT {f.relative_to(vault)}{links}")
    n = len(edits) - bad_edits
    verb = (f"moved, {n} linking note(s) edited — now run SYSTEM/bin/regen-all.sh" if write
            else f"to move, {n} linking note(s) to edit (dry run; add --write)")
    print(f"{len(moves)} note(s) {verb}")
    return 3 if write and stale else 0


if __name__ == "__main__":
    sys.exit(main())
