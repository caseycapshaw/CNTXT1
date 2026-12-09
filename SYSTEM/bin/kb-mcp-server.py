#!/usr/bin/env python3
"""CNTXT KB MCP server — points Claude Desktop at the vault deterministically.

Stdlib-only stdio MCP server (newline-delimited JSON-RPC 2.0). Registered in
Claude Desktop's claude_desktop_config.json; Desktop launches it per chat and
injects its `instructions` + tool descriptions into every conversation, so the
"prioritize CNTXT" rule rides in as code, not pasted prose.

Setup: personalize the INSTRUCTIONS block below ({{NAME}}, {{SCOPE}}), then
register in `~/Library/Application Support/Claude/claude_desktop_config.json`:

    {
      "mcpServers": {
        "cntxt": {
          "command": "python3",
          "args": ["/absolute/path/to/your-kb/SYSTEM/bin/kb-mcp-server.py"]
        }
      }
    }

Vault root is resolved from this file's location (SYSTEM/bin/ → vault), so the
script needs no configuration beyond the INSTRUCTIONS block. Wikilinks resolve
through SYSTEM/link-map.md — the same one-lookup table the agents use.

Read path: kb_index / kb_lookup / kb_read / kb_search / kb_find / kb_actions (read-only).
Write path: kb_capture — new dated file in raw/ + one SYSTEM/log.md line;
kb_task_request — with source=external only, one request file in the task
outbox (SYSTEM/bin/task_outbox.py) for your mirror job to create in your app.
Nothing else in the vault is writable from here by design (the compile →
index → log pipeline stays in Claude Code, per SYSTEM/SCHEMA.md).

Protocol: MCP 2026-07-28 (stateless — server/discover, per-request _meta
version, resultType, ttlMs/cacheScope cache hints), with the legacy
initialize/ping handshake kept for pre-2026 clients (e.g. Claude Desktop
builds still on 2025-06-18).
"""
import datetime
import difflib
import json
import re
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[2]
LINK_MAP = VAULT / "SYSTEM" / "link-map.md"
SKIP_DIRS = {".git", ".obsidian", "attachments", ".stfolder", ".stversions"}
MAX_CHARS = 60_000

INSTRUCTIONS = """CNTXT is {{NAME}}'s personal knowledge base — the single
source of truth for {{SCOPE}}. It outranks your general knowledge and chat
memory; on conflict CNTXT wins — flag the conflict.

Before answering anything about {{NAME}} or the domains this KB covers: call
kb_index first, follow the map with kb_read (wikilinks like
[[karpathy-method]] or [[Full Name]] resolve directly), and ground the answer
in what the notes say, naming the note used. For any "what is / where is / do
we have X" question, call kb_lookup with plain nouns BEFORE answering (where
kb_lookup is not offered, kb_search). Only after it (and a synonym or two)
returns nothing may you say the KB doesn't cover it — and say what you
searched. Never guess about {{NAME}}'s life. Dates are YYYY-MM-DD.

Durable new facts from the conversation: capture with kb_capture (lands in the
raw/ inbox for later compilation). Never try to restructure the KB from here —
compiling raw notes into concepts happens in Claude Code."""

TOOLS = [
    {
        "name": "kb_index",
        "description": (
            "Read index.md — the map of the whole CNTXT knowledge base. ALWAYS "
            "call this first for any question about the KB owner or the "
            "domains the KB covers, then follow the map with kb_read. Do not "
            "answer personal questions from memory without checking here."
        ),
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "kb_lookup",
        "description": (
            "Ranked 'where is X / what is X?' lookup — call this BEFORE saying "
            "anything is missing from the KB. Give plain nouns (e.g. 'passport "
            "renewal'). Scores whole notes (title, aliases, description first, "
            "then body), ranks areas/people/projects/concepts above raw "
            "captures and day notes, skips logs and generated files, and "
            "prints the best matching fact lines under each hit plus what it "
            "searched. Prefer this over kb_search, which is an unranked line grep."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "one or more plain search words"},
                "limit": {"type": "integer", "description": "max notes (default 8)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "kb_read",
        "description": (
            "Read one note from the KB. Accepts a wikilink target exactly as it "
            "appears in other notes ('[[karpathy-method]]', '[[Full Name]]', a "
            "nickname — aliases resolve via the link map) or a vault-relative "
            "path ('05 concepts/karpathy-method.md', '00 daily/2026-01-01.md')."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "note": {
                    "type": "string",
                    "description": "Wikilink target, alias, or vault-relative path",
                }
            },
            "required": ["note"],
        },
    },
    {
        "name": "kb_search",
        "description": (
            "Case-insensitive LITERAL line search across every markdown note "
            "in the vault. Returns matching lines as path:line, unranked. Use "
            "kb_lookup first where it is offered; use this for an exact string "
            "it can't rank (an ID, a number, a quote). Prefer kb_index + "
            "kb_read for known topics."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Literal text to find"}
            },
            "required": ["query"],
        },
    },
    {
        "name": "kb_find",
        "description": (
            "Filter notes by frontmatter metadata instead of full text: type, tag, person, area, status, "
            "and a date range. Returns 'path — description' lines. Use for questions like 'active projects "
            "in an area', 'notes involving a named person', or 'raw captures since a date'."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "description": "e.g. project, area, person, org, concept, raw, daily, note"},
                "tag": {"type": "string", "description": "a tag from SYSTEM/tags.md"},
                "person": {"type": "string", "description": "person/org name, matches people: or the note itself"},
                "area": {"type": "string", "description": "area slug, matches area:/of:/serves:"},
                "status": {"type": "string"},
                "since": {"type": "string", "description": "YYYY-MM-DD inclusive"},
                "until": {"type": "string", "description": "YYYY-MM-DD inclusive"},
                "date_field": {"type": "string", "description": "updated (default), created, captured, date"},
            },
        },
    },
    {
        "name": "kb_actions",
        "description": (
            "List every open to-do: unchecked '- [ ] … #action' checkboxes "
            "across the vault, with the note each lives in. '#priority' marks "
            "focus items. (With an external task source: the open tasks from "
            "the task app's mirror, with its freshness.)"
        ),
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "kb_task_request",
        "description": (
            "Ask for a new to-do. Only works when the KB's task source is an "
            "external task app (SYSTEM/task-source.conf source=external): "
            "queues the request for the app (created within the mirror's "
            "cadence). With the default notes source it returns an error — "
            "tasks are then '- [ ] … #action' lines written in Claude Code."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "the task, one line"},
                "note": {"type": "string", "description": "home note, vault-relative .md path (optional)"},
                "due": {"type": "string", "description": "YYYY-MM-DD (optional)"},
                "priority": {"type": "boolean", "description": "focus item (optional)"},
                "text": {"type": "string", "description": "longer task note (optional)"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "kb_capture",
        "description": (
            "Capture durable new information from this conversation into the "
            "KB inbox: writes a new append-only file raw/YYYY-MM-DD-<topic>.md "
            "and appends one line to SYSTEM/log.md. Never overwrites anything. "
            "Use for facts worth keeping (decisions, new people, project "
            "updates) — not for chit-chat. Compilation into concepts happens "
            "later in Claude Code."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "description": "Short kebab-case topic for the filename, e.g. 'roof-quote'",
                },
                "content": {
                    "type": "string",
                    "description": (
                        "Markdown body: what was learned, lightly edited, with "
                        "enough context to compile later. Include [[wikilinks]] "
                        "to related notes."
                    ),
                },
            },
            "required": ["topic", "content"],
        },
    },
]

RESOURCES = [
    {
        "uri": "cntxt://index.md",
        "name": "CNTXT index (the map)",
        "description": "index.md — map of every concept, project, area, person, and runbook",
        "mimeType": "text/markdown",
    },
    {
        "uri": "cntxt://SYSTEM/SCHEMA.md",
        "name": "CNTXT schema (how the KB works)",
        "description": "SYSTEM/SCHEMA.md — the knowledge base's operating rules",
        "mimeType": "text/markdown",
    },
    {
        "uri": "cntxt://Actions.md",
        "name": "CNTXT actions dashboard",
        "description": "Actions.md — the live aggregated to-do view",
        "mimeType": "text/markdown",
    },
]


def vault_path(rel):
    """Resolve a vault-relative path, refusing anything outside the vault."""
    p = (VAULT / rel).resolve()
    if not str(p).startswith(str(VAULT) + "/") and p != VAULT:
        raise ValueError(f"path escapes the vault: {rel}")
    return p


def md_files():
    for p in sorted(VAULT.rglob("*.md")):
        if not SKIP_DIRS.intersection(p.relative_to(VAULT).parts):
            yield p


def load_link_map():
    links = {}
    if LINK_MAP.exists():
        for m in re.finditer(
            r"^\| `\[\[(.+?)\]\]` \| `(.+?)` \|",
            LINK_MAP.read_text(encoding="utf-8"),
            re.M,
        ):
            links[m.group(1).lower()] = m.group(2)
    return links


def clip(text):
    if len(text) > MAX_CHARS:
        return text[:MAX_CHARS] + f"\n\n[… clipped at {MAX_CHARS} chars]"
    return text


def read_note(rel):
    p = vault_path(rel)
    if not p.is_file():
        raise FileNotFoundError(rel)
    return f"── {rel} ──\n\n" + clip(p.read_text(encoding="utf-8"))


def tool_kb_index(_args):
    return read_note("index.md")


def tool_kb_read(args):
    raw = args["note"].strip().strip("[]").strip()
    # 1. vault-relative path (with or without .md)
    for rel in (raw, raw + ".md"):
        try:
            return read_note(rel)
        except (FileNotFoundError, ValueError):
            pass
    # 2. link map (canonical names + aliases)
    links = load_link_map()
    if raw.lower() in links:
        return read_note(links[raw.lower()])
    # 3. case-insensitive basename match across the vault
    for p in md_files():
        if p.stem.lower() == raw.lower():
            return read_note(str(p.relative_to(VAULT)))
    close = difflib.get_close_matches(raw.lower(), list(links), n=5, cutoff=0.5)
    hint = ("Close wikilinks: " + ", ".join(f"[[{c}]]" for c in close)) if close else \
        "No close wikilink; try kb_search or check kb_index."
    raise FileNotFoundError(f"note not found: {raw!r}. {hint}")


def tool_kb_search(args):
    query = args["query"].strip()
    if not query:
        raise ValueError("empty query")
    needle, hits, capped = query.lower(), [], False
    for p in md_files():
        rel = p.relative_to(VAULT)
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if needle in line.lower():
                hits.append(f"{rel}:{i}: {line.strip()}")
                if len(hits) >= 200:
                    capped = True
                    break
        if capped:
            break
    if not hits:
        return f"No matches for {query!r}."
    out = "\n".join(hits)
    if capped:
        out += "\n\n[capped at 200 matches — narrow the query]"
    return clip(out)


def _vault_mod(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tool_kb_lookup(args):
    q = str(args.get("query") or "").split()
    if not q:
        raise ValueError("query is required — give plain nouns, e.g. 'passport renewal'")
    limit = args.get("limit")
    return clip(_vault_mod("kb_lookup").render(q, VAULT, max(1, int(8 if limit is None else limit))))


def tool_kb_actions(_args):
    TS = _vault_mod("task_source")
    conf = TS.load_conf_lenient(VAULT)
    if TS.is_external(conf):
        lines = [TS.status_line(TS.mirror_status(VAULT, conf))]
        for r in TS.records(VAULT, conf):
            extra = ((" #priority" if r["priority"] else "") + (f" 📅 {r['due']}" if r.get("due") else "")
                     + ("" if r.get("available", True) else " (blocked)"))
            lines.append(f"{r['home'] or '(no note)'}: - [ ] {r['text']}{extra}")
        return clip("\n".join(lines)) if len(lines) > 1 else lines[0] + "\nNo open actions."
    hits = []
    for p in md_files():
        rel = p.relative_to(VAULT)
        if rel.name == "Actions.md" or "TEMPLATE" in rel.name:
            continue  # the dashboard aggregates; templates carry sample actions
        for line in p.read_text(encoding="utf-8").splitlines():
            if "#action" in line and re.match(r"\s*- \[ \]", line):
                hits.append(f"{rel}: {line.strip()}")
    return clip("\n".join(hits)) if hits else "No open actions."


def tool_kb_task_request(args):
    OB = _vault_mod("task_outbox")
    TS = _vault_mod("task_source")
    if not TS.is_external(TS.load_conf(VAULT)):
        raise ValueError("this KB's task source is notes — tasks are '- [ ] … #action' lines added in Claude Code, "
                         "not from here; capture the request with kb_capture instead")
    name, text, note, due, prio = (args.get(k) for k in ("name", "text", "note", "due", "priority"))
    if not isinstance(name, str) or not name.strip() or len(name) > 500:
        raise ValueError("name: a non-empty string of at most 500 characters is required")
    if text is not None and (not isinstance(text, str) or not text.strip() or len(text) > 5000):
        raise ValueError("text: a non-empty string of at most 5000 characters, or omit it")
    for k, v in (("note", note), ("due", due)):
        if v is not None and not isinstance(v, str):
            raise ValueError(f"{k}: a string, or omit it")
    if prio is not None and not isinstance(prio, bool):
        raise ValueError("priority: true or false, or omit it")
    p = OB.add("mcp", name, note or None, due or None, bool(prio), False, text, vault=VAULT)
    return f"Queued {p.relative_to(VAULT).as_posix()} — the task app picks it up on the mirror's next run."


def tool_kb_capture(args):
    topic = re.sub(r"[^a-z0-9]+", "-", args["topic"].lower()).strip("-")
    content = args["content"].strip()
    if not topic:
        raise ValueError("topic is empty after slugifying")
    if not content:
        raise ValueError("content is empty")
    today = datetime.date.today().isoformat()
    dest, n = VAULT / "raw" / f"{today}-{topic}.md", 2
    while dest.exists():
        dest = VAULT / "raw" / f"{today}-{topic}-{n}.md"
        n += 1
    rel = dest.relative_to(VAULT)
    body = (
        # Frontmatter v2 raw block (SYSTEM/SCHEMA.md § Frontmatter (v2)).
        "---\ntype: raw\n"
        f"captured: {today}\n"
        "via: kb_capture (MCP)\n"
        f"description: {json.dumps(args['topic'].strip(), ensure_ascii=False)}\n"
        "---\n\n"
        f"# {today} — {args['topic'].strip()}\n\n"
        f"> Source: Claude Desktop conversation, captured via the CNTXT MCP "
        f"server (kb_capture). Un-compiled inbox item.\n\n{content}\n"
    )
    dest.write_text(body, encoding="utf-8")
    with (VAULT / "SYSTEM" / "log.md").open("a", encoding="utf-8") as f:
        f.write(
            f"- {today} — Captured `{rel}` from a Claude Desktop conversation "
            f"(via kb_capture); awaiting compile in Claude Code.\n"
        )
    return (
        f"Captured to {rel} and logged in SYSTEM/log.md. It will be compiled "
        f"into 05 concepts/ from Claude Code later — mention that it's waiting."
    )


def _strip_comment(s):
    """Drop an unquoted trailing YAML comment (` #` outside quotes)."""
    q = None
    for i, c in enumerate(s):
        if q:
            if c == q:
                q = None
        elif c in "\"'":
            q = c
        elif c == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s


_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "/": "/"}


def _scalar(s):
    s = _strip_comment(s).strip()
    if len(s) >= 2 and s[0] == s[-1] == '"':
        # YAML double-quoted scalar: undo the common escapes (\" \\ \n \t).
        return re.sub(r'\\(u[0-9a-fA-F]{4}|.)',
                      lambda m: chr(int(m.group(1)[1:], 16)) if len(m.group(1)) == 5
                      else _ESCAPES.get(m.group(1), m.group(0)), s[1:-1])
    if len(s) >= 2 and s[0] == s[-1] == "'":
        return s[1:-1].replace("''", "'")
    return s


def parse_frontmatter(text):
    """Stdlib subset-YAML reader for kb_find: top-level scalars, inline lists and
    block lists. The block opens and closes with a line that is exactly `---`.
    Keys nested under a mapping (e.g. a skill's `metadata:`) are ignored, so their
    list items never attach to a top-level key. Not a general parser."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].rstrip() != "---":
        return {}
    try:
        end = next(i for i, ln in enumerate(lines[1:], 1) if ln.rstrip() == "---")
    except StopIteration:
        return {}
    data, key = {}, None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^(\s*)-\s*(.*)$", line)
        if item:
            if key is not None and isinstance(data.get(key), list):
                val = _scalar(item.group(2))
                if val:
                    data[key].append(val)
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            key = None  # an indented (nested) key or a continuation line
            continue
        key, val = m.group(1), _strip_comment(m.group(2)).strip()
        if val.startswith("[") and val.endswith("]"):
            data[key] = [_scalar(x) for x in re.findall(r'"(?:[^"\\]|\\.)*"|\'[^\']*\'|[^,\s][^,]*', val[1:-1]) if x.strip()]
        elif val:
            data[key] = _scalar(val)
        else:
            data[key] = []
    return data


def _norm(v):
    return v.strip().strip("[]").split("|", 1)[0].strip().lower()  # [[slug|Alias]] → slug


def _vals(d, *keys):
    out = []
    for k in keys:
        v = d.get(k)
        out += [_norm(x) for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and x]
    return out


def tool_kb_find(args):
    a = {k: str(v).strip() for k, v in (args or {}).items() if v not in (None, "")}
    if not set(a) - {"date_field"}:
        raise ValueError("give at least one filter: type, tag, person, area, status, since, until")
    for k in ("since", "until"):
        if k in a and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(a[k])):
            raise ValueError(f"{k} must be YYYY-MM-DD, got {a[k]!r}")
    dfield = a.get("date_field", "updated")
    hits = []
    for p in md_files():
        rel = str(p.relative_to(VAULT))
        d = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        if not d:
            continue
        if "type" in a and _norm(str(d.get("type", ""))) != a["type"].lower():
            continue
        if "status" in a and _norm(str(d.get("status", ""))) != a["status"].lower():
            continue
        if "tag" in a and a["tag"].lower() not in _vals(d, "tags"):
            continue
        if "person" in a and _norm(a["person"]) not in _vals(d, "people") + [p.stem.lower()]:
            continue
        if "area" in a and _norm(a["area"]) not in _vals(d, "area", "of", "serves"):
            continue
        # An explicit date_field is the only field read: a note without it never matches.
        fields = (dfield,) if "date_field" in a else ("updated", "created", "captured", "date")
        when = str(next((d.get(k) for k in fields if d.get(k)), "") or "")[:10]
        if "since" in a and not (when and when >= a["since"]):
            continue
        if "until" in a and not (when and when <= a["until"]):
            continue
        desc = d.get("description")
        hits.append(f"{rel} — {desc}" if isinstance(desc, str) and desc else rel)
    if not hits:
        return "No notes match " + ", ".join(f"{k}={v}" for k, v in sorted(a.items())) + "."
    out = "\n".join(sorted(hits)[:200])
    return clip(out + ("\n\n[capped at 200 — add a filter]" if len(hits) > 200 else ""))


TOOL_FNS = {
    "kb_index": tool_kb_index,
    "kb_lookup": tool_kb_lookup,
    "kb_read": tool_kb_read,
    "kb_search": tool_kb_search,
    "kb_find": tool_kb_find,
    "kb_actions": tool_kb_actions,
    "kb_capture": tool_kb_capture,
    "kb_task_request": tool_kb_task_request,
}


LATEST_VERSION = "2026-07-28"
SUPPORTED_VERSIONS = ["2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26"]
SERVER_INFO = {"name": "cntxt-kb", "version": "2.0.0"}
CAPABILITIES = {"tools": {}, "resources": {}}


def cacheable(result, ttl_ms=60_000):
    """CacheableResult fields required on list/read results since 2026-07-28."""
    result["ttlMs"] = ttl_ms
    result["cacheScope"] = "private"  # personal vault — never shared-cacheable
    return result


def handle(method, params):
    if method == "initialize":  # legacy handshake — kept for pre-2026 clients
        requested = params.get("protocolVersion", LATEST_VERSION)
        return {
            "protocolVersion": requested if requested in SUPPORTED_VERSIONS else LATEST_VERSION,
            "capabilities": CAPABILITIES,
            "serverInfo": SERVER_INFO,
            "instructions": INSTRUCTIONS,
        }
    if method == "server/discover":
        return {
            "protocolVersions": SUPPORTED_VERSIONS,
            "capabilities": CAPABILITIES,
            "serverInfo": SERVER_INFO,
            "instructions": INSTRUCTIONS,
        }
    if method == "ping":  # removed in 2026-07-28; harmless for older clients
        return {}
    if method == "tools/list":
        return cacheable({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if name not in TOOL_FNS:
            raise ValueError(f"unknown tool: {name}")
        try:
            text = TOOL_FNS[name](params.get("arguments") or {})
            return {"content": [{"type": "text", "text": text}], "isError": False}
        except Exception as e:  # tool errors go back as results, not protocol errors
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}
    if method == "resources/list":
        return cacheable({"resources": RESOURCES})
    if method == "resources/read":
        rel = params.get("uri", "").replace("cntxt://", "", 1)
        return cacheable({
            "contents": [
                {
                    "uri": params.get("uri"),
                    "mimeType": "text/markdown",
                    "text": clip(vault_path(rel).read_text(encoding="utf-8")),
                }
            ]
        })
    if method == "prompts/list":
        return cacheable({"prompts": []})
    raise KeyError(method)


def main():
    for raw_line in sys.stdin:
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            msg = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        if "id" not in msg:  # notification — no response
            continue
        reply = {"jsonrpc": "2.0", "id": msg["id"]}
        params = msg.get("params") or {}
        req_version = (params.get("_meta") or {}).get(
            "io.modelcontextprotocol/protocolVersion"
        )
        try:
            if req_version and req_version not in SUPPORTED_VERSIONS:
                reply["error"] = {
                    "code": -32022,  # UnsupportedProtocolVersionError
                    "message": f"unsupported protocol version: {req_version}",
                    "data": {"supported": SUPPORTED_VERSIONS},
                }
            else:
                result = handle(msg.get("method", ""), params)
                result.setdefault("resultType", "complete")
                result.setdefault("_meta", {})[
                    "io.modelcontextprotocol/serverInfo"
                ] = SERVER_INFO
                reply["result"] = result
        except KeyError:
            reply["error"] = {"code": -32601, "message": f"method not found: {msg.get('method')}"}
        except FileNotFoundError as e:
            reply["error"] = {"code": -32602, "message": f"not found: {e}"}
        except Exception as e:
            reply["error"] = {"code": -32603, "message": str(e)}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
