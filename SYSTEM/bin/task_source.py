#!/usr/bin/env python3
"""task_source.py — the task-source switch: which system owns your tasks.

Every script that reads tasks (actions.py, audit-project-next-actions.sh,
active-projects.sh, build_boot_bundle.sh, kb_stats.py, kb-mcp-server.py,
lint.sh) asks this module instead of grepping notes itself.

SYSTEM/task-source.conf  (key=value, '#' comments; a missing file = all defaults)
  source=notes|external   notes (default): open `- [ ] … #action` checkboxes in
                          notes ARE the tasks — the kit's original behaviour.
                          external: an outside task app owns them; your own
                          mirror job copies them into the vault (contract below).
  mirror=<vault-rel path> the mirror file (default SYSTEM/.cache/task-mirror.json)
  outbox=<dir under SYSTEM/>  the request queue (default SYSTEM/.cache/task-outbox),
                          see task_outbox.py
  max_age_min=60          a mirror older than this is stale (lint WARNs, the
                          boot bundle and Actions.md say so)

Rollback: run `task_source.py list` while still external (it prints the open
tasks as `#action` lines to paste back into their notes), then set
source=notes (or delete the file). Nothing else changes.

External-mirror contract (the kit ships no mirror job — you write one for
your app; any app with an API or export works):
  1. Write the mirror file atomically (temp file + rename), as JSON:
       {"version": 1,
        "generated": "2026-01-15T09:30:00Z",  # ISO-8601, when the app was last
                                              # read successfully; no offset = UTC;
                                              # more than 5 min in the future = stale
        "app": "Example Tasks",               # optional, shown in status lines
        "records": [                          # OPEN tasks only
          {"text": "Buy lumber",              # required, one line
           "home": "03 Projects/shed/shed.md",# vault-relative .md, or null (no note)
           "priority": false,                 # flagged / focus item
           "auto": false,                     # machine-made
           "due": "2026-01-20",               # optional YYYY-MM-DD
           "date": "2026-01-02",              # optional created date (task age)
           "available": true,                 # optional; false = blocked/deferred,
                                              # not a next action
           "url": "app://task/123",           # optional deep link
           "id": "123"}]}                     # optional app id
     Rewrite it on every run, at least every max_age_min minutes; a run that
     cannot reach the app leaves the old file (it goes stale — that is the alarm).
  2. Optionally keep a generated `## Tasks` block in each home note, between
     <!-- tasks:mirror:start --> and <!-- tasks:mirror:end --> (exactly one pair
     per note; upsert_block() below does the insert/replace). Render the tasks as
     plain bullets (`- Buy lumber 📅 2026-01-20`), never `#action` checkboxes.
  3. Recommended: never clobber a note being edited — write blocks with
     write_block() below, which re-reads the note right before writing and
     skips it if it changed (compare-and-swap), leaves a note whose markers are
     broken alone (lint FAILs it), and stamps the note's own mtime + 1 ms so a
     file-sync conflict keeps the human edit (SCHEMA § One writer per file).
  4. Optionally drain the outbox (task_outbox.py documents the request format).

Records: actions.py's row shape (home, line, text, priority, auto, date,
age_days) plus due, available, url, source. In external mode, `#auto`
lines still in notes (machine queues written by jobs that cannot reach the
app) are kept alongside the mirror records (source "notes-auto").

CLI (vault root):  python3 SYSTEM/bin/task_source.py [--vault V] CMD
  status            one-line state; exit 0 ok, 1 external + mirror stale/missing, 2 bad conf
  source            print notes|external
  list              rollback aid: the open tasks from the live source (not the
                    #auto queues already in notes) as paste-ready `- [ ] … #action`
                    lines, grouped under a `## <home note>` header per note
  priority [--limit N]   priority tasks, `- text  ← home`
  next <rel>        print the note's first open, available task (empty if none)
  next-all          `<home>\t<first open, available task>` per note that has one
  lint              lint check 22's findings (FAIL/WARN lines); exit 1 on a FAIL
Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import posixpath
import re
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parent.parent
CONF_REL = "SYSTEM/task-source.conf"
DEFAULTS = {"source": "notes", "mirror": "SYSTEM/.cache/task-mirror.json",
            "outbox": "SYSTEM/.cache/task-outbox", "max_age_min": 60}
SOURCES = ("notes", "external")
BLOCK_START, BLOCK_END = "<!-- tasks:mirror:start -->", "<!-- tasks:mirror:end -->"
_BLOCK_RE = re.escape(BLOCK_START) + r".*?" + re.escape(BLOCK_END)
_ANCHORS = ("## Related", "<!-- generated -->")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
OPEN_ACTION_RE = re.compile(r"^\s*- \[ \] ")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
CONTINUATION_RE = re.compile(r"^\s+\S")  # indented, non-blank: a wrapped continuation line
ACTION_TAG_RE = re.compile(r"(?<![\w#])#action(?![\w-])")  # not #actionable; #action/sub counts
AUTO_TAG_RE = re.compile(r"(?<![\w#])#auto(?![\w-])")      # not #automation
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")      # a bullet of its own, not a wrapped line
FENCE_RE = re.compile(r"^\s*(```|~~~).*?^\s*\1", re.S | re.M)


# ---------- the switch ----------
def _rel_ok(v: str) -> bool:
    parts = v.split("/")
    return bool(v) and not v.startswith("/") and ".." not in parts and "." not in parts and "" not in parts


def _outbox_ok(v: str) -> bool:
    """The request queue is a folder of its own under SYSTEM/ — never the vault
    root or a content folder, where request files would land as inbox items."""
    return _rel_ok(v) and v.startswith("SYSTEM/") and v != "SYSTEM/"


def load_conf(vault: Path = VAULT) -> dict:
    """Parse SYSTEM/task-source.conf. A malformed file raises ValueError —
    never a silent default (lint FAILs it; consumers use load_conf_lenient)."""
    conf = dict(DEFAULTS)
    p = Path(vault) / CONF_REL
    if not p.is_file():
        return conf
    for n, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        line = re.sub(r"(^|\s)#.*$", "", raw).strip()   # '#' starts a comment only at line start or after whitespace
        if not line:
            continue
        k, sep, v = line.partition("=")
        k, v = k.strip(), v.strip()
        if not sep or k not in DEFAULTS:
            raise ValueError(f"{CONF_REL}:{n}: unknown line {line!r}")
        if k == "source" and v not in SOURCES:
            raise ValueError(f"{CONF_REL}:{n}: source={v!r} not in {list(SOURCES)}")
        if k in ("mirror", "outbox"):
            v = v.rstrip("/") or v  # SYSTEM/x/ means SYSTEM/x
        if k in ("mirror", "outbox") and not _rel_ok(v):
            raise ValueError(f"{CONF_REL}:{n}: {k}= needs a plain vault-relative path (no leading /, no . or .. or empty parts)")
        if k == "outbox" and not _outbox_ok(v):
            raise ValueError(f"{CONF_REL}:{n}: outbox= must be a folder under SYSTEM/ (default SYSTEM/.cache/task-outbox)")
        if k == "max_age_min":
            if not v.isdigit() or int(v) < 1:
                raise ValueError(f"{CONF_REL}:{n}: max_age_min needs a positive whole number of minutes")
            v = int(v)
        conf[k] = v
    return conf


def load_conf_lenient(vault: Path = VAULT) -> dict:
    """load_conf for consumers that must keep working: a malformed conf falls
    back to the defaults (source=notes) with a stderr warning; lint FAILs it."""
    try:
        return load_conf(vault)
    except ValueError as e:
        print(f"WARN task-source.conf malformed — using source=notes: {e}", file=sys.stderr)
        return dict(DEFAULTS)


def is_external(conf: dict) -> bool:
    return conf["source"] == "external"


# ---------- the mirror ----------
FUTURE_SKEW_MIN = 5


def _parse_time(s):
    """ISO-8601 → an aware datetime; a stamp with no offset means UTC."""
    if not isinstance(s, str):
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _norm_home(h):
    """'./03 Projects//x/x.md' → '03 Projects/x/x.md' (non-strings pass through for validation)."""
    if not isinstance(h, str) or not h:
        return h
    h = posixpath.normpath(h.replace("\\", "/"))
    while h.startswith("./"):
        h = h[2:]
    return h


def read_mirror(vault: Path = VAULT, conf: dict | None = None) -> dict:
    """{"exists", "error", "generated" (datetime|None), "app", "records" (validated, raw)}.
    A record that breaks the contract is dropped and named in error."""
    conf = conf or load_conf_lenient(vault)
    p = Path(vault) / conf["mirror"]
    out = {"exists": p.is_file(), "error": None, "generated": None, "app": None, "records": []}
    if not out["exists"]:
        return out
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001 — OSError, bad JSON, RecursionError on deep nesting…
        out["error"] = f"unreadable JSON ({type(e).__name__}: {str(e)[:80]})"
        return out
    if not isinstance(d, dict) or d.get("version") != 1 or not isinstance(d.get("records"), list):
        out["error"] = 'not a version-1 mirror (needs {"version": 1, "generated": …, "records": [...]})'
        return out
    out["generated"] = _parse_time(d.get("generated"))
    if out["generated"] is None:
        out["error"] = "generated: missing or not an ISO-8601 time"
    out["app"] = d.get("app") if isinstance(d.get("app"), str) else None
    bad = []
    for i, r in enumerate(d["records"]):
        if isinstance(r, dict) and "home" in r:
            r["home"] = _norm_home(r["home"])
        why = _record_problem(r)
        if why:
            bad.append(f"records[{i}]: {why}")
        else:
            out["records"].append(r)
    if bad:
        out["error"] = "; ".join(([out["error"]] if out["error"] else []) + bad[:3]
                                 + ([f"(+{len(bad) - 3} more)"] if len(bad) > 3 else []))
    return out


def is_date(v) -> bool:
    """A real calendar date as YYYY-MM-DD (2026-02-30 is not)."""
    if not (isinstance(v, str) and DATE_RE.match(v)):
        return False
    try:
        dt.date.fromisoformat(v)
        return True
    except ValueError:
        return False


def _record_problem(r) -> str | None:
    if not isinstance(r, dict):
        return "not an object"
    t = r.get("text")
    if not isinstance(t, str) or not t.strip() or "\n" in t:
        return "text: one non-empty line required"
    h = r.get("home")
    if h is not None and not (isinstance(h, str) and h.endswith(".md") and _rel_ok(h)):
        return "home: vault-relative .md path or null"
    for k in ("due", "date"):
        v = r.get(k)
        if v is not None and not is_date(v):
            return f"{k}: a real YYYY-MM-DD date or null (got {str(v)[:20]!r})"
    for k in ("priority", "auto", "available"):
        if k in r and not isinstance(r[k], bool):
            return f"{k}: true/false"
    return None


def mirror_status(vault: Path = VAULT, conf: dict | None = None, now: dt.datetime | None = None,
                  mirror: dict | None = None) -> dict:
    conf = conf or load_conf_lenient(vault)
    m = read_mirror(vault, conf) if mirror is None else mirror
    age, future = None, False
    if m["generated"] is not None:
        ref = now or dt.datetime.now(dt.timezone.utc)
        if ref.tzinfo is None:      # a naive `now` means UTC, like a naive stamp
            ref = ref.replace(tzinfo=dt.timezone.utc)
        mins = (ref - m["generated"]).total_seconds() / 60
        future = mins < -FUTURE_SKEW_MIN
        age = max(0, int(mins // 1))
    return {"in_use": is_external(conf), "exists": m["exists"], "age_min": age, "future": future,
            "stale": age is None or future or age > conf["max_age_min"], "error": m["error"],
            "app": m["app"], "max_age_min": conf["max_age_min"], "mirror": conf["mirror"]}


def status_line(st: dict) -> str:
    if not st["in_use"]:
        return "task source: notes (`- [ ] … #action` lines)"
    who = st["app"] or "external app"
    if not st["exists"]:
        return f"task source: {who} — ⚠ mirror missing ({st['mirror']}): tasks unknown"
    if st["age_min"] is None:
        return f"task source: {who} — ⚠ mirror unreadable: {st['error']}"
    if st.get("future"):
        return f"task source: {who} — ⚠ mirror stamped in the future (generated more than {FUTURE_SKEW_MIN} min ahead; a naive stamp means UTC) — treated as stale"
    s = f"task source: {who} — mirror {st['age_min']} min old"
    if st["stale"]:
        s += f" ⚠ stale (> {st['max_age_min']} min)"
    if st["error"]:
        s += f" ⚠ {st['error'][:100]}"
    return s


# ---------- records ----------
def _note_rows(vault: Path) -> list:
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import actions  # noqa: E402 — same directory; imported lazily (actions imports us too)
    return actions.scan(Path(vault))


def records(vault: Path = VAULT, conf: dict | None = None, today: dt.date | None = None,
            mirror: dict | None = None) -> list:
    """Every open task, from whichever source is live, in actions.py's row shape."""
    conf = conf or load_conf_lenient(vault)
    rows = _note_rows(vault)
    if not is_external(conf):
        return [dict(r, source="notes") for r in rows]
    today = today or dt.date.today()
    m = read_mirror(vault, conf) if mirror is None else mirror
    out = []
    for r in m.get("records") or []:
        if isinstance(r, dict) and "home" in r:
            r = dict(r, home=_norm_home(r["home"]))
        if _record_problem(r):   # never trust a caller-supplied mirror; lint names the bad record
            continue
        try:
            date = r.get("date")
            out.append({"home": r.get("home") or "", "line": None, "text": r["text"].strip(),
                        "priority": bool(r.get("priority")), "auto": bool(r.get("auto")),
                        "date": date, "age_days": (today - dt.date.fromisoformat(date)).days if date else None,
                        "due": r.get("due"), "available": r.get("available", True) is not False,
                        "url": r.get("url"), "id": r.get("id"), "source": "external"})
        except Exception:  # noqa: BLE001 — one odd record must never take every consumer down
            continue
    out += [dict(r, source="notes-auto") for r in rows if r["auto"]]   # machine queues stay readable
    return out


def open_for(vault: Path, rel: str, conf: dict | None = None, recs: list | None = None) -> list:
    recs = records(vault, conf) if recs is None else recs
    return [r for r in recs if r["home"] == rel and r.get("available", True)]


# ---------- the per-note block (for your mirror job) ----------
def block_state(text: str) -> str:
    """none (no markers) | ok (one start, then one end) | broken (anything else)."""
    ns, ne = text.count(BLOCK_START), text.count(BLOCK_END)
    if ns == 0 and ne == 0:
        return "none"
    if ns == 1 and ne == 1 and text.index(BLOCK_START) < text.index(BLOCK_END):
        return "ok"
    return "broken"


class BrokenBlock(ValueError):
    """The note's markers are not exactly one start followed by one end — never rewrite it."""


def upsert_block(text: str, body: str) -> str:
    """Replace the note's mirror block with `body` (the lines between the markers),
    or insert `## Tasks` + a new block before `## Related` / `<!-- generated -->`,
    else at the end. Raises BrokenBlock on unbalanced markers."""
    block = f"{BLOCK_START}\n{body.strip(chr(10))}\n{BLOCK_END}" if body.strip() else f"{BLOCK_START}\n{BLOCK_END}"
    st = block_state(text)
    if st == "broken":
        raise BrokenBlock("tasks:mirror markers unbalanced — fix the note by hand")
    if st == "ok":
        return re.sub(_BLOCK_RE, lambda _m: block, text, count=1, flags=re.S)
    lines = text.splitlines(keepends=True)
    for i, ln in enumerate(lines):
        if i > 0 and ln.startswith(_ANCHORS):
            return "".join(lines[:i]) + "## Tasks\n\n" + block + "\n\n" + "".join(lines[i:])
    return text.rstrip("\n") + "\n\n## Tasks\n\n" + block + "\n"


def write_block(path, body: str, expected: str | None = None) -> str:
    """Write the note's mirror block without clobbering an edit in progress.

    Compare-and-swap: `expected` is the note text the caller based its work on
    (default: what this call reads first). The note is re-read just before the
    atomic replace, and if its text or mtime moved, nothing is written. The new
    file gets the note's own mtime + 1 ms, so when a file-sync tool (Syncthing
    and kin) meets a concurrent edit, the edit (newer) wins and the mirror's
    copy becomes the conflict copy; the next mirror run rewrites the block.
    Side effects of that backdating: the note doesn't look "changed today" to
    mtime-based tools, and on file systems that round times to a second or
    more the +1 ms vanishes, so a sync tool that compares size + mtime may miss
    a same-size rewrite until the note's next real edit. A symlinked note is
    written through to its target; mode (and, where allowed, owner) is kept; a
    note in CRLF keeps CRLF.
    Returns "written", "unchanged", "changed" (someone edited it; retry next
    run), "broken" (unbalanced markers; left for lint and a human) or
    "unreadable" (not UTF-8; left alone). A missing note raises
    FileNotFoundError."""
    path = Path(path).resolve()
    st = path.stat()
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return "unreadable"
    if expected is not None and text != expected:
        return "changed"
    try:
        new = upsert_block(text, body)
    except BrokenBlock:
        return "broken"
    if "\r\n" in text and text.count("\n") == text.count("\r\n"):
        new = new.replace("\r\n", "\n").replace("\n", "\r\n")
    if new == text:
        return "unchanged"
    tmp = path.with_name(f".{path.name}.mirror-{os.getpid()}-{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_bytes(new.encode("utf-8"))
        os.chmod(tmp, st.st_mode & 0o7777)
        try:
            os.chown(tmp, st.st_uid, st.st_gid)
        except (OSError, AttributeError):
            pass  # only root may give a file away; keep going
        os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
        if path.stat().st_mtime_ns != st.st_mtime_ns or path.read_bytes() != text.encode("utf-8"):
            return "changed"
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return "written"


def is_handwritten_action(line: str) -> bool:
    """An open `- [ ] … #action` bullet (tag outside inline code; pass a wrapped
    bullet joined into one line) that is not a machine-made `#auto` queue line —
    what lint check 22 FAILs in external mode. Tags match whole: `#actionable`
    and `#automation` are other tags."""
    if not OPEN_ACTION_RE.match(line):
        return False
    bare = INLINE_CODE_RE.sub("", line)
    return bool(ACTION_TAG_RE.search(bare)) and not AUTO_TAG_RE.search(bare)


def open_bullets(text: str):
    """Yield each open checkbox bullet with its indented continuation lines
    joined on, so a tag that wraps onto the next line still counts. An
    indented child bullet is its own item, not a continuation (actions.py
    still joins it on; lint check 22 is the stricter reader). Limit: an
    unindented (lazy) continuation line isn't joined — indent wrapped lines."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if not OPEN_ACTION_RE.match(lines[i]):
            i += 1
            continue
        parts, j = [lines[i]], i + 1
        while j < len(lines) and CONTINUATION_RE.match(lines[j]) and not LIST_ITEM_RE.match(lines[j]):
            parts.append(lines[j].strip())
            j += 1
        yield " ".join(parts)
        i = j


# ---------- lint check 22 ----------
def _compiled_notes(vault: Path):
    folders = json.loads((HERE / "kb-folders.json").read_text(encoding="utf-8"))
    for key in ("concepts", "projects", "areas", "people", "horizons"):
        root = Path(vault) / folders[key]
        if not root.is_dir():
            continue
        for f in sorted(root.rglob("*.md")):
            parts = set(f.relative_to(vault).parts)
            if parts & {"archive", "trails"} or f.name.endswith("TEMPLATE.md"):
                continue
            yield f


def lint_findings(vault: Path = VAULT, conf: dict | None = None, now: dt.datetime | None = None) -> list:
    """FAIL/WARN lines for lint check 22. Notes mode: none."""
    conf = conf or load_conf(vault)
    if not is_external(conf):
        return []
    out = []
    st = mirror_status(vault, conf, now)
    m = read_mirror(vault, conf)
    st = mirror_status(vault, conf, now, mirror=m)
    if not st["exists"]:
        out.append(f"WARN {status_line(st)} — is your mirror job running?")
    else:
        if st["error"]:
            out.append(f"FAIL mirror {conf['mirror']} breaks the contract: {st['error']} (task_source.py docstring)")
        if st["future"]:
            out.append(f"WARN {status_line(st)} — fix the mirror job's clock or time zone")
        elif st["age_min"] is not None and st["stale"]:
            out.append(f"WARN {status_line(st)} — your mirror job has not written {conf['mirror']} lately")
        for h in sorted({r["home"] for r in m["records"] if r.get("home")}):
            if not (Path(vault) / h).is_file():
                out.append(f"WARN mirror record home {h} is not a note in the vault — moved or renamed? fix it in the task app")
    for f in _compiled_notes(Path(vault)):
        rel = f.relative_to(vault).as_posix()
        text = f.read_text(encoding="utf-8", errors="replace")
        state = block_state(text)
        if state == "broken":
            out.append(f"FAIL {rel}: tasks:mirror markers unbalanced — fix by hand (the mirror job must skip it)")
        body = FENCE_RE.sub("", re.sub(_BLOCK_RE, "", text, flags=re.S) if state == "ok" else text)
        for ln in open_bullets(body):
            if is_handwritten_action(ln):
                out.append(f"FAIL {rel}: hand-written #action — create it in your task app "
                           f"(or task_outbox.py) instead: {ln.strip()[:90]}")
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import task_outbox  # noqa: E402
    out += task_outbox.lint_findings(Path(vault), conf, now)
    return out


# ---------- CLI ----------
def _home(r: dict) -> str:
    return r["home"] or "(no note)"


def main(argv: list | None = None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    vault = VAULT
    if "--vault" in a:
        i = a.index("--vault")
        vault = Path(a[i + 1]).resolve()
        del a[i:i + 2]
    try:
        conf = load_conf(vault)
    except ValueError as e:
        print(f"FAIL task-source.conf: {e}", file=sys.stderr)
        return 2
    cmd = a[0] if a else "status"
    if cmd == "status":
        st = mirror_status(vault, conf)
        print(status_line(st))
        return 1 if st["in_use"] and (st["stale"] or not st["exists"]) else 0
    if cmd == "source":
        print(conf["source"])
        return 0
    if cmd == "list":
        groups: dict = {}
        for r in records(vault, conf):
            if r["source"] == "notes-auto":   # already a line in its note — nothing to paste back
                continue
            tags = " #action" + (" #priority" if r["priority"] else "") + (" #auto" if r["auto"] else "")
            due = f" 📅 {r['due']}" if r.get("due") else ""
            groups.setdefault(_home(r), []).append(f"- [ ] {r['text']}{tags}{due}")
        print("\n\n".join(f"## {h}\n" + "\n".join(lines) for h, lines in groups.items()))
        return 0
    if cmd == "priority":
        lim = int(a[a.index("--limit") + 1]) if "--limit" in a else 15
        for r in [r for r in records(vault, conf) if r["priority"]][:lim]:
            print(f"- {r['text']}  ← {_home(r)}")
        return 0
    if cmd == "next" and len(a) == 2:
        recs = open_for(vault, a[1], conf)
        print(recs[0]["text"] if recs else "")
        return 0
    if cmd == "next-all":
        seen = set()
        for r in records(vault, conf):
            if r["home"] and r.get("available", True) and r["home"] not in seen:
                seen.add(r["home"])
                print(f"{r['home']}\t{r['text']}")
        return 0
    if cmd == "lint":
        found = lint_findings(vault, conf)
        print("\n".join(found)) if found else None
        return 1 if any(x.startswith("FAIL") for x in found) else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
