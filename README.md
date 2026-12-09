> <picture>
>   <source media="(prefers-color-scheme: dark)" srcset="brand/lockup-horizontal-on-dark.svg">
>   <img src="brand/lockup-horizontal.svg" alt="CNTXT1" width="320">
> </picture>
>
> **CNTXT1 is a starter kit for a personal knowledge base that an AI agent keeps for you.**
> You drop in notes, transcripts and files; Claude Code files them, compiles them into linked,
> evergreen pages and checks its own work, all as plain markdown you read in Obsidian. Your
> content stays on your machine and out of this public repo. MIT licensed.
>
> **Start:** read [What it uses](#what-it-uses), clone the repo, open it in Claude Code and say
> `follow setup.md` (about 15 minutes).
>
> *This page is the kit's template for your own hub: setup fills the `{{placeholders}}` below and
> removes this banner.*

# {{NAME}}'s Knowledge Base — Project Hub

A **memory-first** knowledge base for {{DOMAIN}}. Durable facts compiled into
`05 concepts/` (relationships inline via `[[wikilinks]]`), sources in `raw/`, mapped by
`index.md`. Built on the Karpathy "knowledge-base-as-compiler" method.

> ### 📌 Start here
> - **[[SCHEMA]]** — how this KB works (the method). **Read first.**
> - **[[index]]** — the map (start point after AGENTS).
> - **[[Actions]]** — the single live to-do dashboard (every open `#action`).

---

## What it uses

Everything this KB can use, and why. Setup explains each one and asks before it installs
anything; say no to any optional one and the rest still works. When something needs a tool
you skipped, the agent tells you and stops instead of installing it.

**Required**, for the core loop (capture, compile, lint):

- **[Claude Code](https://claude.com/claude-code)**: the agent that maintains the KB. Needs a
  Claude plan or an API key. You install it yourself.
- **git**: version history for the KB. Usually already installed (on macOS it comes with the
  Xcode command-line tools).
- **Python 3.11 or newer, as `python3`**: most of the kit's scripts (parts of lint, the log and task
  tools, the session hooks) run on it directly. macOS ships 3.9, which is too old; on macOS
  install a newer one (`brew install python`).
- **[uv](https://docs.astral.sh/uv/)**: runs the scripts that need libraries (frontmatter checks,
  the index builders, the skill mirrors). It installs those three libraries (`pydantic`, `pydantic-yaml`, `pyyaml`)
  into a local `.venv`, never system-wide.
- **[jq](https://jqlang.org)**: a small JSON tool. The session loader hook, which is switched on
  by default, needs it to hand each session its map of the KB.

**Recommended**: setup offers each one.

- **[Obsidian](https://obsidian.md)** (free): how you read the KB: links, backlinks, graph. Any
  editor works, but the views below need Obsidian.
  - **Tasks** plugin: turns `Actions.md` into a live to-do list. Not needed if your tasks live
    in a task app (below).
  - **Dataview** plugin: lists each area's projects on the area page.
- **[ripgrep](https://github.com/BurntSushi/ripgrep)** (`rg`): fast text search. The agent
  prefers it over `grep`, and the optional nightly gardener uses it.
- **[Homebrew](https://brew.sh)** (macOS): how setup installs the command-line tools above. Setup
  offers it first; without it, you install each tool from its own link.

**Optional**: each one is offered only when you turn on the feature that needs it.

- **Excalidraw** Obsidian plugin: to view and edit the diagrams the Excalidraw skill makes.
- **A task app** (for example OmniFocus): keep tasks there instead of as `#action` lines
  (`SYSTEM/task-source.conf`).
- **[yt-dlp](https://github.com/yt-dlp/yt-dlp)**: fetches a video's details and transcript for
  the YouTube capture skill.
- **[cmux](https://cmux.dev)**: a terminal with workspaces and panes, for the skills that hand a
  project to its own agent workspace.
- **[gws](https://github.com/googleworkspace/cli)** (Google Workspace CLI) and **gcloud**: your
  calendar, and optionally a Gmail digest, in the daily plan. Read-only.
- **Claude Desktop**: chat with your KB through the local MCP server (`SYSTEM/bin/kb-mcp-server.py`).
- **Scheduled jobs** (macOS): the daily plan and evening summary run on launchd, which is built
  in (the kit ships the plists), and need headless `claude -p` working. On Linux the scripts
  port, but you write your own cron or systemd entries.
- **Cloud core** (advanced, `SYSTEM/optional/`): keeps the KB running while your laptop sleeps.
  It needs an always-on Linux VM; depending on the add-ons you choose, it also uses [restic](https://restic.net) and an S3-compatible bucket for
  backups, [healthchecks.io](https://healthchecks.io) and [ntfy](https://ntfy.sh) for missed-job
  and failure alerts, [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
  for phone capture and remote MCP, a private network for SSH (Tailscale, WireGuard…),
  and a private git remote where your laptop and the VM meet (or a file sync you already use,
  such as Syncthing). Each add-on's README says what it needs.

**Only for changing the kit itself:** the [GitHub CLI](https://cli.github.com) (`gh`) for pull
requests, and [shellcheck](https://www.shellcheck.net) if you edit the shell scripts (CI doesn't
run it).

---

## Setup flow (first time)

This KB is **two tools working together**:

- **Claude Code** — the agent that *maintains* the base: it captures, compiles, links, and lints, reading `AGENTS.md` (via `CLAUDE.md`) + `SYSTEM/SCHEMA.md` every session and doing the bookkeeping for you.
- **Obsidian** — how *you* read and navigate it. The vault is plain markdown (any editor works), but Obsidian is the intended "IDE": it renders `[[wikilinks]]`, gives you a backlinks panel and graph view, and — with one plugin — turns `Actions.md` into a live to-do dashboard.

> Karpathy's framing: *"Obsidian is the IDE; the LLM is the programmer; the wiki is the codebase."*

**Steps:**

1. **Install Claude Code** and read [What it uses](#what-it-uses). Setup checks for the other required tools (git, Python 3.11+, uv, jq) and asks before installing any.
2. **Get the repo — two modes:**
   - **Clone mode (simplest):** `git clone` this design repo and use it directly. Your
     personal content lives in the numbered content folders (`00 daily/` … `05 concepts/`,
     plus `raw/`, `attachments/`), which
     git **ignores by default** — nothing personal can be committed by accident, and
     `git pull` brings framework updates. Setup and the generators do edit tracked files
     (`AGENTS.md`, `index.md`, this README, the skills and their mirrors, the log and the
     generated indexes), so a pull can ask you to merge those.
   - **Instance-repo mode (own history):** copy the folder into your own private repo
     and add this repo as a **fetch-only** `upstream` (push URL disabled) — pull
     framework updates inward with the shipped skill `Pull Framework Updates from
     CNTXT1`. This is how the maintainer's own instance runs.
3. **Bootstrap with Claude Code.** `cd` into the folder, run `claude`, and say **`follow setup.md`**. It interviews you (~10 min), fills the templated `{{placeholders}}`, and runs one full capture→compile loop so you see the method work once. *(Prefer to do it by hand? `setup.md` has a manual path.)*
4. **Open it as an Obsidian vault.** Obsidian → *Open folder as vault* → pick your renamed folder. Then enable the **Tasks** and **Dataview** community plugins (Settings → Community plugins → Browse → search → Install → Enable). Tasks makes `Actions.md` aggregate every `#action` into one live view; Dataview lists each area's projects. Without them, their query blocks just render as code.
5. **Start the daily habit** (below): drop notes at the root, and periodically ask Claude to *"file the inbox"* and *"run the knowledge health check."*

Full walkthrough — including the no-agent manual path and what you'll have when it's done — is in [`setup.md`](setup.md).

---

## Layout (numbered GTD folders)

The vault uses a numbered [GTD](https://gettingthingsdone.com)-shaped layout so the
Obsidian file explorer sorts it by altitude — one folder per level of focus,
chained by frontmatter up-links (`area:` / `serves:` / `horizon:`):

| Folder | What lives there |
| :-- | :-- |
| `00 daily/` | Day notes (not compiled truth) |
| `01 Horizons/` | Goals (H3) · vision (H4) · purpose & principles (H5) |
| `02 Areas/` | Ongoing responsibilities, reviewed on a cadence (H2) — physical things in `Assets/` |
| `03 Projects/` | Finite workstreams with an endpoint (H1), one folder each (`<slug>/<slug>.md` + its files) — done ones move to `archive/` |
| `04 People/` | One note per person or vendor (`type: org`) |
| `05 concepts/` | Compiled, evergreen knowledge |
| `raw/` | Append-only source captures |

Plus `Skills/` + `Agents/` (generated mirrors of the canonical `.claude/` skills and
roles), `attachments/` (created the first time you add a file), `excalidraw/`, and `SYSTEM/` (schema, scripts, ledgers).
Folder names live in one place, `SYSTEM/bin/kb-folders.json`. Coming from the older
`Knowledge/` layout? See [`MIGRATING.md`](MIGRATING.md).

---

## Capture → inbox

The **vault root is the inbox**. Drop new notes/files anywhere at the root; they
get triaged into `raw/` and compiled into `05 concepts/`. The only permanent root
residents are `README.md`, `index.md`, `Actions.md`, `CLAUDE.md`, and `AGENTS.md` — **if you
see anything else loose at the root, it's waiting to be filed** (ask Claude to
"file the inbox" or "run the knowledge health check"). Full method in
[SCHEMA.md](SYSTEM/SCHEMA.md).

## Project memory

| Doc | Use it for |
| :-- | :-- |
| [SCHEMA.md](SYSTEM/SCHEMA.md) · [index.md](index.md) | The knowledge base, structured with the Karpathy compiler method. Read SCHEMA.md (how it works) then index.md (the map). Concepts in `05 concepts/`, sources in `raw/`. |
| [Actions.md](Actions.md) | The single live to-do view — every open `#action` across the KB (needs the Obsidian **Tasks** plugin). |

---

## Agent machinery (`.claude/`)

`.claude/` is the **project-level** agent surface — auto-discovered by Claude Code, Grok Build, and other SKILL.md-standard agents. Skills, agents, and commands are files in this folder. **Hooks are not:** `/hooks` is a slash-command UI over a `"hooks"` block in settings JSON, not a `.claude/hooks/` markdown folder.

| Path | What |
| :-- | :-- |
| `skills/` | Canonical runbooks. Visible `Skills/` notes are generated mirrors — edit here, never the mirror. |
| `agents/` | Named roles (`research`, `compile`, `lint`, `project-worker`). Visible `Agents/*.md` notes are generated mirrors. |
| `commands/` | Project slash commands (e.g. `spawn`). |
| `settings.json` | **Project hooks** (committed, shared with the repo). |
| `settings.local.json` | Local permissions / personal hooks — gitignored, not shared. |

### Project hooks (`/hooks`)

Where you put a `"hooks"` block decides its scope:

| File | Scope |
| :-- | :-- |
| `.claude/settings.json` | This vault only — **this is what the kit ships** |
| `.claude/settings.local.json` | This vault, you only |
| `~/.claude/settings.json` | Every project on your machine |

Claude Code and Grok both read the project file. **First session:** trust the folder when prompted (Grok: `/hooks-trust`). Until then, project hooks are skipped. Inspect what's loaded with `/hooks`.

Shipped registrations (scripts live in `SYSTEM/optional/automation/`; this file only *points at* them):

| Event | Script | What it does |
| :-- | :-- | :-- |
| `SessionStart` | `sessionstart-hook.sh` | Emits the generated **boot bundle** (`SYSTEM/bin/build_boot_bundle.sh`): host + jobs, the `index.md` Quick map, the live inbox, `#priority` actions, today's calendar/plan, log tail. Falls back to an older inline loader if the script is absent. |
| `Stop` | `close-ritual-stop-hook.sh` | Once per dirty-tree session, reminds you to say `"close"`. Never blocks. |
| `PostToolUse` + `Stop` | `catch-porting-candidates.sh` | Nudges when generic/team files look like they belong downstream. **No-op** until you set `CNTXT1_CLONE` / `TEAMS_REPO` in the script. |

These are **accelerants**. `AGENTS.md` + `index.md` still orient a session without the loader; the Close a Session skill + the 6pm job still close one without the Stop reminder. Disable a single hook from `/hooks`, or set `"disableAllHooks": true` in a settings file.

The SessionStart script needs `jq`. Calendar in that payload is read-only from a cache — it stays empty until you install the optional `gws` job.

**Not project hooks** (still opt-in, still user-global / launchd): the 8am daily plan, 6pm summary, calendar fetch, Claude Desktop MCP. Those stay in [`SYSTEM/optional/automation/README.md`](SYSTEM/optional/automation/README.md). Copy the SessionStart script to `~/.claude/hooks/` only if you want the loader when you're *not* in this repo.

---

## Staying in sync with the kit (your instance is *not* a fork)

Your KB is a **private instance generated from this kit**, with its own
independent git history — deliberately not a GitHub fork. Forks of a public
repo can't be made private, and shared history would put your personal
content one mistyped `git push` (or one PR from the wrong branch) away from
being published. With independent histories, **no single command can leak**.

The two sync directions have opposite risk profiles, so they use opposite
tooling:

**Kit → instance (safe — automate it).** Everything in this repo is already
public, so pulling it into your private vault can't leak anything. One-time
setup, from your vault root:

```
git remote add upstream https://github.com/caseycapshaw/CNTXT1.git
git remote set-url --push upstream DISABLED   # git physically cannot push
```

Then adopt any kit improvement with `git fetch upstream` +
`git cherry-pick <sha>`. Files that stay byte-identical across instances
(`SYSTEM/SCHEMA.md`, `SYSTEM/bin/*`, most `Skills/`, templates) apply cleanly;
files your instance has populated (`index.md`, `AGENTS.md`, the concept
indexes) occasionally need a small manual merge. Step-by-step skill:
[`Skills/DO/Pull Framework Updates from CNTXT1.md`](Skills/DO/Pull%20Framework%20Updates%20from%20CNTXT1.md).

**Instance → kit (dangerous — stays manual).** Personal content never leaves
your vault, so this direction is a deliberate, hand-operated path:
re-template to `{{placeholders}}`, run the identifier grep gate, have a
fresh agent review the diff against the checklist in
[`.github/CONTRIBUTING.md`](.github/CONTRIBUTING.md) before you push, then go
through this repo's CI (privacy gate). Skill:
[`Skills/DO/Sync an Improvement to CNTXT1.md`](Skills/DO/Sync%20an%20Improvement%20to%20CNTXT1.md).

**Rule of thumb: author upstream-first.** When you're about to build
something generic — a lint check, a runbook, a template improvement — build
it *here* (PRs welcome, see Contributing) and pull it into your vault via
the safe direction. That keeps every framework enhancement maintained in
exactly one place; the manual outward sync is only for improvements you
discover after they're already implemented privately.

---

_Last updated: {{DATE}}._

## License

The CNTXT1 starter kit (templates, schema, scripts) is [MIT-licensed](LICENSE) —
free to use, copy, and adapt. Your own knowledge base built from it is yours;
delete this section when you personalize the repo.

## Contributing

Generic improvements to the framework are welcome — see
[.github/CONTRIBUTING.md](.github/CONTRIBUTING.md). One rule dominates: this
repo ships a framework, never personal content.
