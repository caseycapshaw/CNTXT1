#!/usr/bin/env python3
"""task_outbox.py — queue a task request for an external task app.

Only meaningful with source=external (SYSTEM/task-source.conf). An agent or job
that cannot reach your task app (a server, a phone connector, another model)
writes one JSON file per request into the outbox (default
SYSTEM/.cache/task-outbox/); your own mirror job, on a machine that can reach
the app, drains it. The kit ships the queue, not the drain.

Request file (`<YYYYmmddTHHMMSS>-<origin>-<hex>.json`; dotfiles are in-flight):
  {"version": 1, "origin": "gardener",          # who asked, [a-z0-9-]{1,32}
   "created": "2026-01-15T09:30:00",
   "note": "03 Projects/shed/shed.md",          # home note (vault-relative .md) or null
   "name": "Buy lumber",                        # the task, one line
   "text": null,                                # optional task note/body
   "due": null,                                 # optional YYYY-MM-DD
   "priority": false, "auto": false,            # flag / machine-made
   "dedupe": "<key>"}                           # same key = same task: create it once

Drain contract: create the task (skip it if `dedupe` was already done), then
delete the file or move it to done/. On failure, leave it and add
"error": "<why>" — lint WARNs on it and on any request older than max_age_min.

  python3 SYSTEM/bin/task_outbox.py add --origin agent --note "03 Projects/x/x.md" --name "Do X" \
      [--due 2026-01-20] [--priority] [--auto] [--text "…"] [--dedupe key]
  python3 SYSTEM/bin/task_outbox.py list
Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parent.parent
KEYS = {"version", "origin", "created", "note", "name", "text", "due", "priority", "auto", "dedupe", "error"}
ORIGIN_RE = re.compile(r"^[a-z0-9-]{1,32}$")


def _ts():
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import task_source
    return task_source


def outbox_dir(vault: Path = VAULT, conf: dict | None = None) -> Path:
    conf = conf or _ts().load_conf_lenient(vault)
    return Path(vault) / conf["outbox"]


def validate(req) -> list:
    if not isinstance(req, dict):
        return ["request: not an object"]
    errs = []
    if set(req) - KEYS:
        errs.append(f"unknown keys {sorted(set(req) - KEYS)}")
    if req.get("version") != 1:
        errs.append("version: must be 1")
    if not isinstance(req.get("origin"), str) or not ORIGIN_RE.match(req["origin"]):
        errs.append("origin: must match [a-z0-9-]{1,32}")
    name = req.get("name")
    if not isinstance(name, str) or not name.strip() or "\n" in name or len(name) > 500:
        errs.append("name: one non-empty line (≤500 chars)")
    note = req.get("note")
    if note is not None and (not isinstance(note, str) or not note.endswith(".md")
                             or note.startswith("/") or ".." in note.split("/")):
        errs.append("note: vault-relative .md path or null")
    due = req.get("due")
    if due is not None and not _ts().is_date(due):
        errs.append("due: a real YYYY-MM-DD date or null")
    for k in ("priority", "auto"):
        if not isinstance(req.get(k, False), bool):
            errs.append(f"{k}: true/false")
    return errs


def add(origin: str, name: str, note: str | None = None, due: str | None = None, priority: bool = False,
        auto: bool = False, text: str | None = None, dedupe: str | None = None,
        vault: Path = VAULT, now: dt.datetime | None = None) -> Path:
    """Validate and write one request atomically; returns its path. Raises ValueError."""
    now = now or dt.datetime.now()
    stamp = now.strftime("%Y%m%dT%H%M%S")
    stem = f"{stamp}-{origin}-{secrets.token_hex(3)}"
    req = {"version": 1, "origin": origin, "created": now.isoformat(timespec="seconds"),
           "note": note, "name": name.strip() if isinstance(name, str) else name, "text": text,
           "due": due, "priority": priority, "auto": auto, "dedupe": dedupe or stem}
    errs = validate(req)
    if note and not errs and not (Path(vault) / note).is_file():
        errs.append(f"note: {note} does not exist")
    if errs:
        raise ValueError("; ".join(errs))
    d = outbox_dir(vault)
    if d.exists() and not d.is_dir():
        raise ValueError(f"outbox {d.relative_to(Path(vault)).as_posix()} is a file, not a folder — fix outbox= in SYSTEM/task-source.conf")
    d.mkdir(parents=True, exist_ok=True)
    tmp, out = d / f".{stem}.json", d / f"{stem}.json"
    tmp.write_text(json.dumps(req, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, out)
    return out


def pending(vault: Path = VAULT, conf: dict | None = None) -> list:
    d = outbox_dir(vault, conf)
    return sorted(p for p in d.glob("*.json") if not p.name.startswith(".")) if d.is_dir() else []


def lint_findings(vault: Path = VAULT, conf: dict | None = None, now: dt.datetime | None = None) -> list:
    """WARN lines: unparseable / invalid / errored / undrained requests."""
    conf = conf or _ts().load_conf_lenient(vault)
    now_ts = (now or dt.datetime.now()).timestamp()
    out = []
    d = outbox_dir(vault, conf)
    if d.exists() and not d.is_dir():
        return [f"WARN task outbox {conf['outbox']} is a file, not a folder — fix outbox= in SYSTEM/task-source.conf"]
    for p in pending(vault, conf):
        try:
            req = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out.append(f"WARN task outbox {p.name}: unparseable — fix or delete it")
            continue
        errs = validate(req)
        age = int((now_ts - p.stat().st_mtime) // 60)
        if errs:
            out.append(f"WARN task outbox {p.name}: invalid ({errs[0]}) — fix or delete it")
        elif isinstance(req, dict) and req.get("error"):
            out.append(f"WARN task outbox {p.name}: drain failed — {str(req['error'])[:80]}")
        elif age > conf["max_age_min"]:
            out.append(f"WARN task outbox {p.name}: undrained for {age} min — is your mirror job draining {conf['outbox']}?")
    return out


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description="Queue a task request for an external task app.")
    ap.add_argument("--vault", default=str(VAULT))
    sub = ap.add_subparsers(dest="cmd", required=True)
    a_add = sub.add_parser("add")
    a_add.add_argument("--origin", required=True)
    a_add.add_argument("--name", required=True)
    a_add.add_argument("--note")
    a_add.add_argument("--due")
    a_add.add_argument("--text")
    a_add.add_argument("--dedupe")
    a_add.add_argument("--priority", action="store_true")
    a_add.add_argument("--auto", action="store_true")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    vault = Path(a.vault).resolve()
    if a.cmd == "list":
        for p in pending(vault):
            print(p.relative_to(vault).as_posix())
        return 0
    try:
        conf = _ts().load_conf(vault)
    except ValueError as e:
        print(f"FAIL task-source.conf: {e}", file=sys.stderr)
        return 2
    if conf["source"] != "external":
        print("source=notes: write the task as a `- [ ] … #action` line in its home note instead", file=sys.stderr)
        return 2
    try:
        p = add(a.origin, a.name, a.note, a.due, a.priority, a.auto, a.text, a.dedupe, vault=vault)
    except ValueError as e:
        print(f"FAIL {e}", file=sys.stderr)
        return 2
    print(p.relative_to(vault).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
