---
name: delegate-a-project-to-a-cmux-workspace
description: Hands a whole task/project to its own CMUX workspace (own repo/worktree, own agent) kicked off against the shared 03 Projects/ note. Use when a project/task is ready to run in its own repo context, delegated from the main workspace.
metadata:
  title: Delegate a Project to a CMUX Workspace
  type: do
  domain: kb-meta
  trigger: a project/task is ready to run in its own repo context, delegated from the main workspace
  frequency: per-project
  tools: ["cmux", "Claude Code", "git"]
  owner: "{{NAME}}"
  status: active
  version: "1.2"
  tags: [do, kb-meta]
  aliases: ["Delegate a project to a CMUX workspace", "Delegate to a workspace", "Spin up a CMUX workspace", "Delegate a project", "delegate-a-project-to-a-cmux-workspace", "Delegate an Initiative to a CMUX Workspace", "Delegate an initiative to a CMUX workspace", "Delegate an initiative"]
  summary: Hands a whole task/project to its own CMUX workspace (own repo/worktree, own agent) kicked off against the shared 03 Projects/ note.
  updated: 2026-12-08
---


# Skill — Delegate a project to a CMUX workspace

> **When:** the main workspace needs to hand a whole task/project to its own
> CMUX workspace (own repo/worktree, own agent) · **Frequency:** per-project ·
> **Tools:** `cmux` CLI, Claude Code, git, the project note
> **Outcome:** a dedicated, colour-coded CMUX workspace running its own Claude
> Code on the right `--cwd`, kicked off against an `03 Projects/<slug>/<slug>.md` note
> that is the shared source of truth — with the dispatch recorded back in that note.
> **Model:** orchestrator — a capable model (Claude Code lead); delegated
> workspace agent — a capable or cheaper model by task weight.

## When to run this
The unit of work is a **whole workstream** that wants its own repo context and
lifecycle — not a fan-out of sub-tasks within one session (that's
[[Spawn subagent panes in a CMUX workspace]]). You're operating from the **main
workspace** (Claude Code orchestrator, cwd = your vault root). This is an
**optional extension** — see `SYSTEM/SCHEMA.md` § Optional extensions for the
two-interface model behind it (vault = memory/durable, CMUX = runtime/ephemeral;
state round-trips through the vault). **Precondition:** the project has a note
in `03 Projects/` (if not, run [[Run a project]] first) — that note is the
delegated workspace's `backlog.md`.

## Steps
1. **Confirm CMUX is up (routine — no setup).** The in-pane control socket works by
   default; `cmux identify --json` is just a sanity-check. If CMUX isn't running,
   launch it and poll:
   ```bash
   cmux identify --json >/dev/null 2>&1 || { open -a cmux; \
     for i in $(seq 1 30); do cmux identify --json >/dev/null 2>&1 && break; sleep 0.5; done; }
   ```
   (`cmux` = `/Applications/cmux.app/Contents/Resources/bin/cmux` — symlink it onto PATH once.)
2. **Pick the window.** Reuse the current one: `WIN=$(cmux list-windows --json | jq -r '.[0].id')`.
3. **Create the workspace on the project's cwd** — a repo checkout or a
   worktree. Capture the refs:
   ```bash
   read WS LEAD < <(cmux workspace create --window "$WIN" --name "<slug>" \
     --cwd "$HOME/dev/<repo-or-worktree>" --focus true --json \
     | jq -r '[.workspace_ref,.surface_ref]|@tsv')
   ```
   Add `--env-file ./.env` when the workspace needs credentials injected.
4. **Make it legible** — colour + status so it's scannable in the sidebar:
   ```bash
   cmux rename-tab --workspace "$WS" --surface "$LEAD" "🎯 <slug>"
   cmux workspace-action --action set-color --workspace "$WS" --color <Colour>
   cmux set-status project "<slug>" --workspace "$WS"
   ```
5. **Launch the delegated Claude Code** into the lead surface (pick the model by
   task weight — a cheaper model for well-scoped execution, a more capable one
   for heavy reasoning). If your agent CLI supports a system-prompt flag,
   append `Agents/project-worker.md` (absolute path — the
   workspace's cwd is the target repo, not your vault) to give it that role
   — "the note is the record, not the pane" — instead of a blank agent:
   ```bash
   cmux send --surface "$LEAD" "claude --model <model-id> --strict-mcp-config --mcp-config '{\"mcpServers\":{}}' --append-system-prompt <vault>/Agents/project-worker.md"
   cmux send-key --surface "$LEAD" enter
   sleep 4
   ```
   **Launch lean** — `--strict-mcp-config --mcp-config '{"mcpServers":{}}'` (if your
   agent CLI supports it) gives the worker **few or no MCP servers**. A large MCP
   fleet injects enough tool schema to crowd out a worker's context after a handful
   of file reads. Add back only a server the task truly needs.
6. **Kick it off with a one-line brief** that points at the vault note as its
   source of truth and demands a sentinel on completion. **One line, no newlines:**
   ```bash
   cmux send --surface "$LEAD" "Read <vault>/03 Projects/<slug>/<slug>.md; execute its Now-and-next; write decisions/actions back to that note; end with: DONE: <slug> | <summary>"
   cmux send-key --surface "$LEAD" enter
   ```
7. **Record the dispatch in the vault** *(this is the round-trip — do not skip)* —
   in `03 Projects/<slug>/<slug>.md` add a dated Milestone ("delegated to CMUX workspace
   `<slug>` on `<cwd>`, <date>") and any tasks you're now waiting on, in your task source (notes, the default:
   `#action`s in the note; external: the task app or `task_outbox.py add`).
8. **Coordinate to completion** (event-driven, not busy-poll, but bounded by a
   timeout — the notification can fire before the listener attaches, a real race
   observed in testing):
   ```bash
   timeout 30 cmux events --category notification --reconnect | grep -m1 "$WS" >/dev/null
   cmux read-screen --surface "$LEAD" --scrollback --lines 60 | tail -30
   ```
   **Confirm the `DONE:` sentinel actually printed** before trusting it — a wake
   can mean "needs input", not "finished". If it's asking for input, `send` the
   answer + `send-key enter`. If the `grep` times out with no match, don't treat
   that as a failure — it usually just means the notification already fired
   before this listener connected; check `read-screen` regardless, and poll it
   every few seconds if no sentinel has printed yet.
9. **Close out.** When the project note reflects the outcome (results, decisions,
   next actions written back), tear the workspace down: `cmux workspace close
   --workspace "$WS"` (or keep it if work continues). The vault, not CMUX, is the record.

## Gotchas / rules
- **State lives in the vault, not the workspace.** A CMUX workspace is disposable;
  if the plan/result isn't written into `03 Projects/<slug>/<slug>.md`, it's lost on
  teardown. Step 7 + step 9 are the whole point.
- **`send` types; `send-key enter` submits.** A `send` with no follow-up `enter`
  leaves the prompt unsent. **Never put a `\n` inside a `send`** — each newline
  fires a half-finished turn; keep briefs to one line and split if long.
- **Thread the refs.** Always capture `workspace_ref`/`surface_ref` from `--json`
  and reuse them — never guess a surface address.
- **Notify ≠ done.** Always `read-screen` and confirm the sentinel; agents notify
  when they need input too.
- **No socket setup needed.** The default `socketControlMode: cmuxOnly` already lets
  an in-pane orchestrator drive CMUX — that's this case, out of the box. You'd only
  touch config (`allowAll`) to drive CMUX from *outside* a pane (a cron/scheduled
  job, a plain terminal).
- **The notification stream can race the listener** — a worker can finish (and
  fire its notification) before `cmux events` attaches, so a `grep -m1` miss is
  not a failure signal. Wrap the event wait in a `timeout` and always fall back
  to `read-screen` for the actual sentinel.
- **One workspace = one repo context.** If the "delegation" is really N concurrent
  sub-tasks sharing one context, use panes instead → [[Spawn subagent panes in a CMUX workspace]].

## Done when
- [ ] A dedicated CMUX workspace is running its own Claude Code on the right `--cwd`, kicked off against the project note.
- [ ] The dispatch (and, at close, the outcome) is written back into `03 Projects/<slug>/<slug>.md`.
- [ ] The `DONE:` sentinel was confirmed via `read-screen` (not assumed from a notification).

## Related
- `SYSTEM/SCHEMA.md` § Optional extensions — the model + why (the two-interface split, the round-trip rule, `Agents/`).
- [[Spawn subagent panes in a CMUX workspace]] — sibling runbook for pane-level fan-out.
- [[Run a project]] — creates/maintains the `03 Projects/` note this delegates against.
- `Agents/` — the role-prompt files this runbook launches.
- [[SCHEMA]]
