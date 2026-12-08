#!/usr/bin/env python3
"""Run SYSTEM/lookup-benchmark.tsv against kb_lookup — each query must put its expected
note in the top 3 (and, when given, show the expected fact text). Exit 1 on any miss.
A row whose expected note is no longer in the vault (you deleted or renamed it) is a
WARN naming the row to drop or repoint, not a miss: it does not change the exit code.
A row whose note exists but sits outside what kb_lookup searches is a FAIL.
A `{key}` in the expected path expands to that content folder from kb-folders.json
(e.g. `{concepts}/some-note.md`), so the cases survive a folder rename.
Lint check 20. Add a line to the TSV for every real recall failure."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kb_lookup  # noqa: E402

VAULT = HERE.parent.parent
TSV = VAULT / "SYSTEM/lookup-benchmark.tsv"


def on_disk(want):
    """True when some file in the vault (outside .git) matches the expected path."""
    w = want.lower()
    return any(w in p.relative_to(VAULT).as_posix().lower()
               for p in VAULT.rglob("*") if p.is_file() and ".git" not in p.relative_to(VAULT).parts)


def main():
    if not TSV.is_file():
        print("lookup benchmark: 0/0 (no SYSTEM/lookup-benchmark.tsv)")
        return 0
    rows = [ln.rstrip("\n").split("\t") for ln in TSV.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]
    notes = [rel.lower() for _, rel, _ in kb_lookup.iter_notes(VAULT)]
    failed = skipped = 0
    for row in rows:
        if len(row) < 2:
            failed += 1
            print(f"FAIL  malformed line (need query<TAB>expected path): {row[0]!r}")
            continue
        q = row[0]
        want = re.sub(r"\{(\w+)\}", lambda m: str(kb_lookup.FOLDERS.get(m.group(1), m.group(0))), row[1])
        fact = row[2] if len(row) > 2 else ""
        if "{" in want:
            failed += 1
            print(f"FAIL  \"{q}\" → {want}   (unknown folder key — use one from SYSTEM/bin/kb-folders.json)")
            continue
        if not any(want.lower() in rel for rel in notes):
            if on_disk(want):
                failed += 1
                print(f"FAIL  \"{q}\" → {want}   (the note exists but is outside what kb_lookup "
                      f"searches — point the row at a searched note)")
                continue
            skipped += 1
            print(f"WARN  \"{q}\" → {want}   (no such note in the vault — drop or repoint the "
                  f"\"{q}\" row in SYSTEM/lookup-benchmark.tsv)")
            continue
        hits, *_ = kb_lookup.lookup(q.split(), VAULT, limit=3)
        found = [h for h in hits if want.lower() in h[1].lower()]
        ok = bool(found) and (not fact or any(fact.lower() in f.lower() for f in found[0][4]))
        failed += not ok
        top = ", ".join(h[1] for h in hits) or "no hits"
        print(f"{'PASS' if ok else 'FAIL'}  \"{q}\" → {want}" + ("" if ok else f"   (top 3: {top})"))
    ran = len(rows) - skipped
    print(f"lookup benchmark: {ran - failed}/{ran}" + (f", {skipped} skipped (target note missing)" if skipped else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
