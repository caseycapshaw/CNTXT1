#!/usr/bin/env python3
"""add_missing_frontmatter.py — one-shot backfill of frontmatter v2 on day notes and
raw captures that have none.

    python3 SYSTEM/bin/add_missing_frontmatter.py            # dry run: list what would change
    python3 SYSTEM/bin/add_missing_frontmatter.py --write    # prepend the blocks

For every .md under `00 daily/` (the "daily" folder in kb-folders.json) and `raw/`,
subfolders included, that does not open with a frontmatter block, prepend the
smallest block that validates (SYSTEM/SCHEMA.md § Frontmatter (v2)):

    00 daily/2026-01-01.md      ->  type: daily + date: 2026-01-01   (date from the file name)
    raw/2026-01-01-topic.md     ->  type: raw + captured: 2026-01-01 (when the name has a date)
    raw/notes-without-date.md   ->  type: raw

A day note whose name carries no YYYY-MM-DD date is listed and left alone (its date
can't be guessed). Files that already open with `---` are never touched, nor are
generated `index.md` / `* Index.md` files, TEMPLATE files or symlinks (never written
through). A leading BOM stays first, ahead of the new block. Bodies are never
changed: the new file is the block followed by the original bytes, checked byte for
byte before each write (raw/ stays append-only). Stdlib only. --vault PATH points at
another vault (tests). Afterwards fill in `via:` / `source:` / `description:` by hand
where you know them.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAILY = json.loads((HERE / "kb-folders.json").read_text())["daily"]
DATE_RE = re.compile(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)")
# Same "has a frontmatter block" test as validate_frontmatter.py (FM_RE there).
BOM = b"\xef\xbb\xbf"
FM_RE = re.compile(rb"\A(?:\xef\xbb\xbf)?---[ \t]*\r?\n(?:.*?\r?\n)?---[ \t]*(?:\r?\n|\Z)", re.S)


def skipped(rel: str) -> bool:
    parts = rel.split("/")
    name = parts[-1]
    return (any(p.startswith(".") for p in parts) or name == "index.md"
            or name.endswith(" Index.md") or name.endswith(" TEMPLATE.md"))


def block_for(rel: str, newline: str):
    """The frontmatter block for a vault-relative path, or None if one can't be made."""
    m = DATE_RE.search(rel.rsplit("/", 1)[-1])
    if rel.startswith(DAILY + "/"):
        if not m:
            return None
        keys = ["type: daily", f"date: {m.group(1)}"]
    else:
        keys = ["type: raw"] + ([f"captured: {m.group(1)}"] if m else [])
    return newline.join(["---", *keys, "---", ""]).encode("utf-8")


def plan(vault: Path):
    """-> ([(path, rel, block)], [rel that need a hand fix])"""
    todo, manual = [], []
    for root in (DAILY, "raw"):
        for p in sorted((vault / root).rglob("*.md")):
            rel = p.relative_to(vault).as_posix()
            if p.is_symlink() or not p.is_file() or skipped(rel):
                continue  # never write through a symlink
            data = p.read_bytes()
            if FM_RE.match(data):
                continue
            newline = "\r\n" if b"\r\n" in data.split(b"\n", 1)[0] + b"\n" else "\n"
            block = block_for(rel, newline)
            if block is None:
                manual.append(rel)
            else:
                todo.append((p, rel, block))
    return todo, manual


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    vault = HERE.parents[1]
    if "--vault" in argv:
        vault = Path(argv[argv.index("--vault") + 1]).resolve()
    write = "--write" in argv
    todo, manual = plan(vault)
    for p, rel, block in todo:
        print(f"{'ADD' if write else 'would add'} {rel}: {block.decode().strip().replace(chr(10), ' ').replace(chr(13), '')}")
        if write:
            body = p.read_bytes()
            bom = BOM if body.startswith(BOM) else b""  # a BOM stays first, before the block
            p.write_bytes(bom + block + body[len(bom):])
            after = p.read_bytes()
            if after != bom + block + body[len(bom):]:  # re-read: body byte for byte
                p.write_bytes(body)
                print(f"ERROR body changed on write, restored: {rel}", file=sys.stderr)
                return 1
    for rel in manual:
        print(f"SKIP {rel}: no YYYY-MM-DD in the file name — add `type: daily` + `date:` by hand")
    print(f"{len(todo)} file(s) {'updated' if write else 'to update (dry run; add --write)'}"
          + (f"; {len(manual)} need a hand fix" if manual else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
