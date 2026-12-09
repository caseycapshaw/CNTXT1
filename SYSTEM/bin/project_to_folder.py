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

Links to another project in the same batch point at where that project ends up.
Safe by default: dry run unless --write (the dry run prints exactly the rewrites
--write makes); line endings and bytes outside the rewritten links are kept. Every
note is read and decoded before anything moves; it refuses to overwrite an existing
<slug>/<slug>.md, a file in the folder's place, a symlinked note, a note that isn't
valid UTF-8, or anything that isn't a flat project note (nothing moves if any one
is refused). --vault PATH points at another vault
(tests). Afterwards run SYSTEM/bin/regen-all.sh (link map + indexes).
"""
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kb_projects import PROJECTS, flat_project_notes  # noqa: E402

LINK = re.compile(r"(!?\[[^\]\n]*\]\()([^)\s]+)(\))")
SKIP = ("http:", "https:", "mailto:", "obsidian:", "#", "/")


def _key(p) -> str:
    return os.path.normpath(os.path.abspath(p))


def rewrite(text: str, old_dir: Path, new_dir: Path, plan_map: dict):
    """Re-point relative Markdown links of a note moving old_dir -> new_dir. A link to
    any note in the move plan points at that note's final path. -> (text, [changes])."""
    changed = []

    def fix(m):
        target = m.group(2)
        if target.startswith(SKIP) or re.match(r"^[a-z][a-z0-9+.-]*:", target):
            return m.group(0)
        path, _, frag = target.partition("#")
        if not path:
            return m.group(0)
        old_abs = _key(old_dir / unquote(path))
        final = plan_map.get(old_abs)
        if final is None:
            if not os.path.exists(old_abs):
                return m.group(0)
            final = old_abs
        rel = os.path.relpath(final, new_dir)
        new = quote(rel, safe="/().-_~") if "%" in path else rel
        new += ("#" + frag) if frag else ""
        if new != target:
            changed.append(f"{target} -> {new}")
        return m.group(1) + new + m.group(3)

    return LINK.sub(fix, text), changed


def plan(vault: Path, args: list, all_flat: bool):
    """Every check, read and decode happens here, before anything moves.
    -> ([(src, dest, original_bytes, new_bytes, changes)], [errors])"""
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
            sources.append(p if p.is_absolute() else vault / p)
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
        folder = src.parent / src.stem
        dest = folder / src.name
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            errors.append(f"refusing: {folder.relative_to(vault)} exists and is not a plain folder")
            continue
        if dest.exists():
            errors.append(f"refusing to overwrite {dest.relative_to(vault)}")
            continue
        data = src.read_bytes()
        try:
            texts[src] = (data, data.decode("utf-8"))
        except UnicodeDecodeError as e:
            errors.append(f"refusing {shown}: not valid UTF-8 ({e.reason} at byte {e.start}) — fix the encoding first")
            continue
        pairs.append((src, dest))
    plan_map = {_key(src): _key(dest) for src, dest in pairs}
    moves = []
    for src, dest in pairs:
        data, text = texts[src]
        new_text, changed = rewrite(text, src.parent, dest.parent, plan_map)
        moves.append((src, dest, data, new_text.encode("utf-8"), changed))  # bytes: CRLF stays CRLF
    return moves, errors


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    vault = Path(__file__).resolve().parents[2]
    if "--vault" in argv:
        i = argv.index("--vault")
        vault = Path(argv[i + 1]).resolve()
        del argv[i:i + 2]
    write = "--write" in argv
    args = [a for a in argv if not a.startswith("--")]
    if "--all" not in argv and not args:
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    moves, errors = plan(vault, args, "--all" in argv)
    for e in errors:
        print(f"ERROR {e}", file=sys.stderr)
    if errors:
        print("nothing moved", file=sys.stderr)
        return 1
    for src, dest, data, new_data, changed in moves:
        kept = " (into existing folder)" if dest.parent.is_dir() else ""
        print(f"{'MOVE' if write else 'would move'} {src.relative_to(vault)} -> "
              f"{dest.relative_to(vault)}{kept}" + "".join(f"\n    link {c}" for c in changed))
        if write:
            dest.parent.mkdir(exist_ok=True)
            st = src.stat()
            os.rename(src, dest)  # same filesystem: atomic, keeps the file's identity
            if new_data != data:
                dest.write_bytes(new_data)
                os.utime(dest, (st.st_atime, st.st_mtime))
    verb = "moved — now run SYSTEM/bin/regen-all.sh" if write else "to move (dry run; add --write)"
    print(f"{len(moves)} note(s) {verb}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
