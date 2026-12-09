# CHANGELOG

Notable framework changes to the CNTXT1 starter kit. Newest first. (Your instance's
own history lives in its `SYSTEM/log.md`.)

## 2026-12-09 — what it uses, and the logo on the README

- **README § What it uses** lists every tool the KB can use, in three groups: required,
  recommended and optional, plus what you need only to change the kit itself. Each entry
  says what the tool is and why the KB uses it. Three required tools were missing from the install list:
  git, `jq` (the session loader hook, on by default, needs it) and Python 3.11+ as `python3`
  (most scripts call it directly; macOS ships 3.9).
- **setup.md Phase 0** walks that list before anything else: it offers Homebrew on macOS,
  checks the required tools one by one and explains each missing one before asking to
  install it, and logs each tool the user turns down. Optional tools come up only
  in the phase that needs them. Phase 4 now offers the Dataview plugin, which the area
  template already used.
- **AGENTS.md** gains one rule: never install a tool without saying what it is and why and
  getting a yes. The YouTube capture skill now asks before installing `yt-dlp`.
- The README's kit banner shows the CNTXT1 logo (the dark version on GitHub's dark theme);
  setup removes the banner as before.

## 2026-12-09 — last robustness gaps in the project-folder mover

Three of the four low findings left open by the review of the robustness fixes below,
plus one Python 3.13 fix.

- **`project_to_folder.py`:**
  - If `<slug>/` has become a symlink since planning, that note isn't moved (WARN, exit 3).
    Like the destination check, this runs right before the move, not atomically with it.
  - A `<slug>/<slug>.md` copy that appeared mid-run is left alone by the link rescan, with a
    WARN naming any of its links that are now stale.
  - Not fixed: a file landing at the destination in the instant between the last check and
    the rename is still replaced. Closing that needs a no-replace rename the standard
    library doesn't offer; a hard link + unlink would instead risk losing an edit saved to
    the note in its own gap. The docstring now says so.
- **`kb_projects.py`:** a project folder without read permission no longer crashes the
  project scan on Python 3.13 and older (3.14 already skipped it), so
  `project_to_folder.py` reaches its own "can't read" refusal there too. As on 3.14, such a
  project is then left out of lint, the indexes and the stats without a warning: fix the
  folder's permissions.
- **`automation/daily-plan.sh`:** the task-source check is now a function,
  `read_task_source`, with its own tests (`SYSTEM/bin/tests/test_daily_plan_task_source.py`).
  They run it against the real `task_source.py`, a broken one, and none.

## 2026-12-09 — brand kit

CNTXT1 now has a logo and a small brand kit in `brand/`: the honeycomb mark and its small
cut, the wordmark (DM Sans 900, outlined), horizontal lockups for light and dark grounds,
PNG sizes, a GitHub social preview, colour tokens and a README. `brand/build.py`
generates every SVG and PNG.

- `lint.sh` check 1 lists `brand` with the other kit-only root items, so it isn't flagged
  as un-triaged; `SYSTEM/SCHEMA.md` and `AGENTS.md` list it too. Your own vault doesn't need the folder; delete it if you like.

## 2026-12-09 — robustness fixes for the project-folder mover and the daily plan

Small fixes left over from the review of the cleanup below. None of them lost data.

- **`project_to_folder.py`:**
  - An unreadable `<slug>/` folder beside a note is refused with an error instead of a
    traceback.
  - A folder the link scan can't list is skipped with a WARN, so links in it no longer go
    stale silently.
  - A moved note that vanishes mid-run is skipped with a WARN; the rest of the batch still
    moves (exit 3).
  - A `<slug>/<slug>.md` that appears after planning (say, a sync tool delivers a copy) is
    no longer overwritten: the destination is re-checked right before each move, and that
    note stays where it was (WARN, exit 3).
  - Renames now all run before any link is rewritten, and links follow only the notes that
    really moved: links to a note left behind keep working, and its own links follow the
    notes that did move. A moved note edited between the rename and its link rewrite still
    keeps the edit (WARN, exit 3).
  - When a note is skipped this way, the vault is rescanned after the moves, so the WARNs
    about links left stale (in `> [!human]` lines or append-only files) describe what really
    moved, with the targets those links need now.
  - `--all` together with a slug is refused (exit 2) instead of ignoring the slug.
- **`automation/daily-plan.sh`:** the "task-source.conf has an error" warning shows only when
  the conf fails to parse; any other `task_source.py` failure says the script failed to run.
  A vault without `task_source.py` uses notes, as before, with no warning.
  The retry stub says "open tasks" instead of "#actions", which was wrong with
  `source=external`.

## 2026-12-09 — cleanup of the 2026-12-08/09 changes

Small fixes found while reviewing the last five kit changes. No new features.

- **Lint check 22** now reads a wrapped `- [ ] … #action` bullet as one task, so a tag on
  the continuation line counts (an indented child bullet stays its own
  item), and matches tags whole (`#actionable`, `#automation` are other tags; `#action/sub`
  still counts).
- **`task-source.conf`:** `outbox=` must be a folder under `SYSTEM/` (it could point at the
  vault root or a content folder); `.`/empty path parts are refused (a trailing `/` is
  fine). With `source=external`, check your `task-source.conf` after updating: an
  `outbox=` outside `SYSTEM/` or a `mirror=./…` path now stops the scripts with an error.
- **`automation/daily-plan.sh` / `daily-summary.sh`** with `source=external`: the plan lists
  the task app's priority tasks (the Tasks-plugin query only reads notes) and the summary
  counts open tasks through `task_source.py`; both say so when the mirror is stale. The plan
  (and its retry stub) also flags a broken `task-source.conf` instead of quietly falling back.
- **Logging:** every shipped skill that logs now says `SYSTEM/bin/log-line` instead of
  "append to `SYSTEM/log.md`" (the one-log-writer rule): Add a Person v1.1, Capture a
  Meeting v1.3, Capture a YouTube Video v1.2, Close a Session v1.2, Create a Directory
  Dashboard v1.1, Run a DARE Pass v1.2, File a New Note v1.4, Optimize the Knowledge Base
  v1.3, Pull Framework Updates v1.3, Review an Area v1.2, Run a Project v1.3, Run the KB
  Health Check v1.3, Audit State Freshness v1.2, Audit the KB System v1.3, the `compile`
  agent v1.3 and the domain-advisor template (which also now files anomaly tasks in the
  task source).
- **`check_skills.py`** reads `[x](<name with spaces.md>)` links (a reference linked that
  way was reported as unlinked).
- **`regen-all.sh`:** a clearer hint when this vault's own path has a quote; a login
  profile that prints without a trailing newline no longer breaks the handshake; a 255
  mid-run says it may be the run's own exit code.
- **`project_to_folder.py` closes its known gaps.** Relative links *into* a moved note are
  re-pointed across the whole vault (`.claude/` included), so projects converted in separate
  runs still link to each other; the generated `Skills/`/`Agents/*.md` mirrors are left for
  `regen-all.sh`, and `raw/` captures (append-only) are left with a warning. Links written as
  `[t](<name with spaces.md>)` or with a title are rewritten too, keeping brackets, title and
  `#anchor`. Every planned write is checked for permission first, and the whole batch is
  refused, naming the paths, rather than stopping halfway. Also refused with a clear message:
  names that clash only by letter case (`Shed.md` beside `shed/`, one folder on macOS) and
  notes named `archive` or `trails` (reserved folders under `03 Projects/`; rename the slug
  first). The dry run lists every linking note it would edit. It never rewrites text SCHEMA
  keeps from machines — `raw/`, the log, `decisions.md`, the journals, `skill-impact.md`,
  trails, `author_type: human`
  notes (frontmatter) and `> [!human]` callouts, nested or in list items, up to the next
  blank line — it warns with the links left stale instead (a moved note with `author_type:
  human` is refused: move it by hand); the hand-kept `* TEMPLATE.md`
  files beside the mirrors are edited like any note. Linking-note edits are atomic and
  compare-and-swap, stamped with the note's own mtime + 1 ms so a sync tool prefers a
  concurrent human edit (their folders are permission-checked too), and a note that changes,
  vanishes or can't be written mid-run is a WARN, not a crash, and the run exits 3. The
  moved note itself is rewritten atomically, keeping its mode and mtime; if it changed
  after the plan read it, nothing moves (an edit landing mid-run is kept, unrewritten, with a
  WARN), and a note named twice moves once; unknown options are refused; reference-style link definitions and
  case-only matches are not rewritten (its docstring lists the limits).
- The two legacy alias skills carry `owner:` like every other skill.
- The 2026-12-08 task-source entry below now lists every skill it changed.

## 2026-12-09 — writer rules for multi-machine vaults

Three rules that complete *one log writer* for a vault synced across machines. **Nothing
changes on a single-machine vault** (no `SYSTEM/writer-host.conf`).

- **One writer per file** — `regen-all.sh` run off the writer host hands the run to the
  writer over ssh (a per-host token handshake through the file sync, then the writer's done
  token syncing back); an unreachable writer is a declared FAIL at once (`REGEN_LOCAL=1`
  overrides). New optional `writer-host.conf` keys: `ssh=` (default the host name), `path=`
  (the vault's path on the writer, default the same as here) and `user=` (needs passwordless
  `sudo -u` to that account when ssh lands as another). The tokens live in the new
  gitignored `SYSTEM/.sync/`, which must be synced.
- **Never clobber a note being edited** — new `task_source.write_block()`: compare-and-swap
  write of a note's `## Tasks` mirror block that skips a note edited meanwhile and stamps
  the note's own mtime + 1 ms, so a sync conflict keeps the human edit. Use it from your
  mirror job instead of `upsert_block()` + a plain write.
- **One git writer** — only the writer host commits or pushes. `core-jobs/bin/git-checkpoint`
  and the gardener now refuse to run off the writer; `daily-summary.sh` skips its git
  snapshot there. `AGENTS.md` gains the session rule.
- `SYSTEM/bin/log-line --is-writer` (new flag) answers "is this the writer host?" for scripts.
- *Pull framework updates from CNTXT1* (v1.2): run its git steps on the writer host.

## 2026-12-08 — pluggable task source

Tasks can now live in an outside task app instead of `#action` lines in notes, behind
one switch. **Nothing changes unless you flip it:** the default is the kit's old
behaviour, byte for byte.

- **`SYSTEM/task-source.conf`** (new) — `source=notes` (default; a missing file means the
  same) or `source=external`, plus `mirror=`, `outbox=` and `max_age_min=` (default 60).
- **`SYSTEM/bin/task_source.py`** (new) — every script that reads tasks asks it: the
  census (`actions.py`), the next-action audit (lint check 10), `active-projects.sh`, the
  boot bundle's PRIORITY block, `kb_stats.py`, the MCP `kb_actions` tool,
  `aging-actions.sh`. Its docstring is the **external-mirror contract**: your own job (the
  kit ships none; any app with an API or export works) writes the open tasks to
  `SYSTEM/.cache/task-mirror.json` (`version`, `generated` — no offset means UTC, `records[]` with `text`,
  `home`, `priority`, `auto`, `due`, `date`, `available`, `url`, `id`), optionally a
  generated `## Tasks` block per note between `<!-- tasks:mirror:start/end -->`, and
  should never overwrite a note someone is editing.
- **`SYSTEM/bin/task_outbox.py`** (new) + MCP **`kb_task_request`** — external mode only:
  an agent that can't reach the app queues a task request for your mirror job to drain.
- **Lint check 22** (new) — a malformed conf FAILs. With `source=external`: a
  hand-written open `#action` line in a compiled note, broken mirror markers, or a mirror
  that breaks the contract FAIL; a missing or stale mirror and stuck outbox requests WARN.
  With `source=notes` it only checks the conf.
- **Machine writers tag `#auto`:** the gardener's inbox fall-through line and the
  upstream-review reminder in `daily-summary.sh` / `nightly-rollup` now carry `#auto`
  (they omitted it), so check 22 never FAILs them.
- **SCHEMA § Conventions, *Task source*** (new bullet) describes both modes; Run a Project v1.2, File a New Note v1.3,
  Run the KB Health Check v1.2, Capture a Meeting v1.2, Review an Area v1.1, Optimize the
  Knowledge Base v1.2, Audit State Freshness v1.1, Audit the KB System v1.2, Run a DARE
  Pass v1.1, Delegate a Project to a CMUX Workspace v1.2 and `project-worker` v1.3 say
  "create a task in your task source" with the notes default spelled out.

**Switching to an external app:** write a mirror job for your app that meets the contract
and schedule it (more often than `max_age_min`); move your open `#action` lines into the
app; set `source=external`; add the `<!-- actions:auto:start -->` /
`<!-- actions:auto:end -->` markers to `Actions.md` (the Tasks-plugin queries only see
notes) and run `SYSTEM/bin/regen-all.sh`, then `SYSTEM/bin/lint.sh` — check 22 lists any
`#action` lines still in notes. **Rolling back:** run
`python3 SYSTEM/bin/task_source.py list` (the open tasks as `#action` lines, each with its
home note), paste them back, and set `source=notes`.

## 2026-12-08 — every project is a folder

A project now lives in its own folder with everything that belongs to it, so its drafts,
working notes and files stop scattering.

- **SCHEMA § Projects** — every project = one folder `03 Projects/<slug>/` holding its
  note `<slug>.md` plus its supporting files. The note keeps the slug, so `[[wikilinks]]`
  resolve unchanged. `03 Projects/` holds only project folders plus `index.md`,
  `Project TEMPLATE.md`, `archive/` and `trails/`. Closing moves the whole folder to
  `03 Projects/archive/<slug>/`. A supporting `.md` in the folder is `type: note` +
  `of: "[[<slug>]]"`. A project may keep its binaries in its folder instead of
  `attachments/<slug>/`.
- **`SYSTEM/bin/kb_projects.py`** (new) — the one rule for "which file is a project note",
  used by every script that lists projects; `kb_is_project_note` in `kb-folders.sh` is its
  shell twin. A legacy flat `<slug>.md` is still read, so nothing goes missing mid-move.
- **`SYSTEM/bin/project_to_folder.py`** (new) — moves flat notes into their folders
  (`--all` or one slug/path; dry run unless `--write`; refuses to overwrite; moves into an
  existing `<slug>/` folder; rewrites relative Markdown links).
- **Lint check 6a** (new, FAIL) — a project note still flat at `03 Projects/<slug>.md` or
  `03 Projects/archive/<slug>.md`. Checks 2–6 read project notes from their folders.
- **Scripts follow the layout:** link map, index Projects section, directory index,
  horizon serves, word caps (`cap_check.py`, `cap_overflow.py`; the `03 Projects/*.md` glob
  in `cap_config.json` now means "every project note"), the next-action audit,
  `active-projects.sh`, `stale-projects.sh`.
- **`validate_frontmatter.py`** — `03 Projects/<slug>/<slug>.md` (and under `archive/`) is
  validated as the project; every other `.md` in a project folder as `type: note` + `of:`.
- **`SYSTEM/bin/add_missing_frontmatter.py`** (new) — one-shot frontmatter v2 backfill for
  day notes and raw captures with no block (see the frontmatter v2 upgrade note below).
- **Gardener** — its lint stage no longer spends LLM calls on frontmatter-coverage findings
  that are all on `raw/` files (append-only to it); the digest lists them for you.
- **Run a Project** v1.1, **File a New Note** v1.2, Delegate a Project v1.1, Optimize the
  Knowledge Base v1.1, `project-worker` v1.2, the Project TEMPLATE, `setup.md`,
  `MIGRATING.md`, `AGENTS.md` and `README.md` use the folder paths.

**Upgrading an existing vault:** lint check 6a FAILs until every project is a folder.
After pulling:

1. `python3 SYSTEM/bin/project_to_folder.py --all` — dry run: lists each move and each
   relative link it will rewrite. One project: `project_to_folder.py <slug>`.
2. `python3 SYSTEM/bin/project_to_folder.py --all --write`, then `SYSTEM/bin/regen-all.sh`
   (link map, index, directory index) and `SYSTEM/bin/lint.sh`.
3. If a project kept working files elsewhere, move them into its folder and give each
   supporting `.md` `type: note` + `of: "[[<slug>]]"` (coverage, lint check 9, names any
   you missed). `attachments/<slug>/` folders still pass check 6; moving them is optional.
4. Your own scripts that glob `03 Projects/*.md` should import `kb_projects.project_notes`
   (Python) or loop with `kb_is_project_note` (shell; usage in `kb-folders.sh`).

## 2026-12-08 — frontmatter v2

Every note in the content roots now carries frontmatter, so an agent can filter by type,
tag, person, area, status or date without a full-text search.

- **SCHEMA § Frontmatter (v2)** — core keys (`type description created updated status
  tags aliases`), relations (`area serves people related source compiled_into of`),
  per-type keys (project `started due completed`, area `review reviewed`, raw `captured
  via`, daily `date`, trail and owner-folder notes `of:`), the raw frontmatter block, and
  coverage. Concept and area lines drop `status: current` and `tags: [<type>, …]`.
- **Tag registry `SYSTEM/tags.md`** — a short starter vocabulary. Tags come only from
  it, and never repeat the note's type.
- **Models** (`SYSTEM/schemas/base_models.py`) — `RelationsMixin` (`created`, `people`,
  `related`) on every compiled type; `description:` now required on people and orgs;
  project `due`/`completed`; new `RawFrontmatter`, `DailyFrontmatter`, `NoteFrontmatter`,
  `TrailFrontmatter`. Dates must be plain `YYYY-MM-DD` (no datetimes, no `20260101`).
- **`validate_frontmatter.py --coverage`** (`--summary`, `--strict`, `--vault`) checks
  every `.md` in `00 daily/`, `01 Horizons/`, `02 Areas/`, `03 Projects/`, `04 People/`,
  `05 concepts/`, `raw/` and `Agents/`, subfolders included, plus every tag (registry slugs only). **Lint
  check 9** runs it and FAILs on any issue. Tests: `SYSTEM/bin/tests/test_validate_frontmatter.py`.
- **`kb_find`** (MCP) — filter notes by frontmatter: type, tag, person, area, status,
  date range. Also exposed by `mcp-remote`.
- **Writers emit v2:** `kb_capture`, capture-api, `daily-plan.sh`, `daily-summary.sh`,
  the gardener's digest note, `cap_overflow.py` trails. Templates, the shipped notes,
  the agent definitions and the raw-capture skills (File a New Note, the meeting and
  YouTube capture skills) follow it.

**Upgrading an existing vault:** lint check 9 is a hard FAIL until your notes comply.
After pulling, run `uv run python SYSTEM/bin/validate_frontmatter.py --coverage` and fix
what it names:

- **`no frontmatter`** — add a block. Raw captures get the raw block from SCHEMA (adding
  frontmatter to a raw file is allowed; never touch its body). Day notes get `type: daily`
  + `date:`. For those two, `python3 SYSTEM/bin/add_missing_frontmatter.py` (dry run, then
  `--write`) prepends a minimal valid block to every file that has none — `type: daily` +
  `date:` / `type: raw` + `captured:`, dates from the file name — and never changes a body.
  Do raw files that way or by hand: the optional gardener can't, since its guardrails keep
  `raw/` read-only to it (its lint stage now reports raw-only coverage findings instead of
  spending LLM calls on them). Files inside an owner's folder (an area's working folder, a
  project's folder, `Agents/<role>/`) get `type: note` + `of: "[[owner]]"`.
- **`type: Input should be 'note'` / `of: Field required`** — a supporting file inside an
  owner's folder (`02 Areas/<slug>/`, `03 Projects/<slug>/`, `05 concepts/<slug>/`,
  `Agents/<role>/`) that already carries another type: change it to `type: note` and add
  `of: "[[owner]]"`. Only the owner note itself keeps its own type — for a project that is
  `03 Projects/<slug>/<slug>.md` (or `archive/<slug>/<slug>.md`); every other `.md` in the
  folder, subfolders included, is a supporting note.
- **`description: Field required`** — add one stable sentence. New for person and org
  notes; already required on concepts, projects, areas, goals and horizons.
- **`tag 'concept' repeats the note's type`** — drop type words (`concept`, `project`,
  `area`, `person`, `org`, `goal`, `horizon`, `trail`, `raw`, `daily`, `note`) from `tags:`.
- **`unknown tag 'x'`** — use a registry tag, or add a row `| \`x\` | meaning |` to
  `SYSTEM/tags.md`. On a generated `Agents/<role>.md` mirror (the kit's own roles moved
  from `agent` to `agents`), fix the tag in `.claude/agents/<role>.md` and regenerate —
  never edit the mirror.
- **`… entries must be wikilinks ("[[slug]]")`** on `people:`, `related:`,
  `compiled_into:` — wrap each value: `related: other-note` →
  `related: ["[[other-note]]"]`, `people: Jane Roe` → `people: ["[[Jane Roe]]"]`.
- **`source: Input should be a valid string`** — on raw notes `source:` is one string (the
  URL, thread or call); move any extra sources into the body or `related:`.
- **`date: Field required`** — a day note needs `date: YYYY-MM-DD` (its file name).
- **`tags: Input should be a valid list`** — write `tags: [home]`, not `tags: home`.
- **`frontmatter is not a valid YAML mapping`** — the block between the `---` lines must
  parse as `key: value` YAML; fix the quoting or indentation it names.
- **`tag 'X' is not a slug`** — tags are lowercase letters, digits and hyphens only:
  rename `Home` → `home`, `home/garden` → `home-garden`, `snake_case` → `snake-case`
  (in the note and the registry). A registry row that doesn't parse is its own error.
- **`type: missing`** — every note needs a `type:` matching its folder (`raw`, `daily`,
  `note`, `concept` …); an empty `---`/`---` block no longer passes.
- **Date errors** — rewrite datetimes and compact dates as `YYYY-MM-DD`.
- `status: current` still validates; you can delete it (it is the default).
- If you keep your own `SYSTEM/schemas/models.py` subclasses, they inherit the v2 keys
  from `base_models.py`; nothing to change unless they redefine `tags` defaults.

## 2026-12-08 — skill-authoring gate fixes

- **Check 21** shows the checker's full output if it crashes, and shows dated-detail
  WARNs when the check fails too.
- **`check_skills.py`:** a non-UTF-8 file is a FAIL naming it, not a crash. The "Use …"
  sentence may start a line (literal block scalars), a period after e.g. / i.e. / etc.
  doesn't start a sentence, and "Explicit invocation" must start one. `version:` counts
  only directly under `metadata:`. Block-scalar headers with an indent digit or a comment
  (`>2-`, `> # …`) are read. A reference file counts as linked only through a markdown
  link or `[[wikilink]]` from SKILL.md (anchors ignored), not a bare filename; a
  reference that links another file in the skill, by either form, fails. Links out of
  the skill folder are fine.
- **Description voice:** third person, verb-first or noun phrase all pass, never "I" or
  "you" (`05 concepts/skill-authoring-best-practices.md` § Voice). Shipped skills keep
  their *When to run this* sections; the template asks new skills to skip it.

## 2026-12-08 — skill-authoring gate

Every new or edited skill now goes through one route, so a skill that passes lint but
carries incident notes in its steps, or no confirm gate on an irreversible step, gets
caught before it ships.

- **[[Author a Skill]]** (`.claude/skills/author-a-skill/`) — the required route:
  draft from the template → mechanical check → judgment review (description, timeless
  body, freedom matches risk, loops, dependencies, concise, observable done-when,
  privacy) → fresh-agent dry run → ledger line + version bump + mirrors + log.
- **Lint check 21** — `SYSTEM/bin/check_skills.py` (stdlib only) FAILs on the
  mechanical rules: `name` = folder, ≤64 chars of `a-z0-9-`, no "claude"/"anthropic";
  `description` ≤1,024 chars, no XML tag, a sentence starting "Use …" that says when (e.g. "Use when …"); `metadata.version`;
  body < 500 lines; reference `.md` files linked one level deep from SKILL.md, with a
  `## Contents` list past 100 lines. Dated detail in `## Steps` / `## Gotchas` is a WARN
  (move it to `## History`). Tests in `SYSTEM/bin/tests/test_check_skills.py`.
- **`05 concepts/skill-authoring-best-practices.md`** — the rules, from Anthropic's
  skill-authoring best practices.
- **SCHEMA § Skills** gains the authoring rules; `AGENTS.md`'s Mirrors line points at
  the route; `SYSTEM/skill-impact.md` names Author a Skill as a writer.
- **`Skills/Skill TEMPLATE.md`** — adds `version:` / `updated:`, a `## Dependencies`
  section (replacing *When to run this*, which the banner already covers), freedom-per-step
  guidance in `## Steps`, and an optional `## History`.
- Shipped skills that lacked `metadata.version` now carry `"1.0"`. **Existing vaults:**
  check 21 is a hard FAIL, so lint stays red until your own skills comply. After pulling,
  run `python3 SYSTEM/bin/check_skills.py` and fix everything it names — each FAIL line
  says what to change. The commonest is a missing version: add `version: "1.0"` under
  `metadata:`. Next most likely: a description with no sentence starting "Use …" — add
  one ("Use when …", "Use monthly, …"). Dated-detail WARNs never fail lint.

## 2026-12-08 — lookup rule

An agent that greps the vault, truncates the output and reports "not in the KB" is
guessing. The lookup rule makes absence a claim about a named scope.

- **`SYSTEM/bin/kb-lookup.sh <plain nouns>`** (`kb_lookup.py`, stdlib only) — ranked
  note search: title, aliases and description above body; areas, people, projects and
  concepts above raw captures and day notes; logs, generated stats, rolled-up daily
  weeks and the `Skills/` mirror skipped. Prints the best fact lines under each hit and
  always says what it searched. Folder names come from `kb-folders.json`.
- **`kb_lookup` MCP tool** in `kb-mcp-server.py`; the server instructions and the
  `kb_search` description point at it first. **Local only:** the optional `mcp-remote`
  add-on leaves it out and still serves its five tools.
- **SCHEMA § Lookup rule** and an AGENTS convention line: Quick map, then lookup, then
  read the top hit; never truncate a vault search; name what was searched before
  claiming absence.
- **Lint check 20** — `lookup_benchmark.py` runs `SYSTEM/lookup-benchmark.tsv`; each
  query's expected note must rank in the top 3 (a miss is a FAIL). A line whose note is
  no longer in the vault is a WARN that names the line to drop, so deleting the shipped
  sample concept does not fail check 20. Ships with one starter line; add one for every
  real recall miss.
- Tests in `SYSTEM/bin/tests/test_kb_lookup.py` (run by the PR gate's existing discover).

## 2026-11-13 — secret-bearing CI on main only

- The maintainer identifier sweep moves out of the PR gate into its own workflow,
  `.github/workflows/identifier-sweep.yml`, which runs `.github/scripts/identifier-sweep.sh`
  (grep/sed only) on push to `main` and on dispatch, never on a pull request. It fails
  closed (unset, empty or invalid pattern, no grep with `-P`, or a grep error), skips
  only the root's `.git`, `.github`, `.venv`, `LICENSE` and `uv.lock`, and in Actions
  prints only the number of matching files. `pr-gate.sh` calls the same script for
  local runs (GNU `grep`, or `ggrep` on macOS).
- The `gate` job self-tests the sweep with synthetic patterns on every pull request
  (`.github/scripts/identifier-sweep-selftest.sh`).
- The Claude review workflow is removed. Its prompt is now the *Review checklist* in
  `.github/CONTRIBUTING.md`; the sync skill has a fresh subagent apply it to the staged
  diff before anything is pushed.
- New `.github/CODEOWNERS` (`/.github/`, `/.gitattributes`); Dependabot version updates go monthly.
- The repo settings this assumes (environment limited to `main`, code-owner review on
  `main`, pinned bypass merges) are in `.github/CONTRIBUTING.md` § For maintainers.

## 2026-11-04 — one log writer, applied to the kit's own jobs

- `core-jobs/bin/nightly-rollup`, `automation/daily-plan.sh`, `automation/daily-summary.sh`
  and `remote-access/capture-api` now log through `SYSTEM/bin/log-line` (direct append
  only for vaults older than it). capture-api has a test for the sidecar path.
- `core-jobs/bin/git-checkpoint` and `daily-summary.sh` run `fold_log.py` before they
  commit; off the writer host it refuses and the commit goes ahead.
- `daily-summary.sh` reads today's lines from `log.md` plus unfolded sidecars.

## 2026-11-03 — one log writer

For vaults replicated across machines by a file-sync tool: concurrent appends to
`SYSTEM/log.md` from two hosts become conflict copies that silently drop lines.

- **`SYSTEM/bin/log-line`** — the one way to log. Appends to `SYSTEM/log.md` on the
  writer host named in the new optional `SYSTEM/writer-host.conf` (`host=`); anywhere
  else to a per-host sidecar `SYSTEM/log.d/<YYYY-MM>.<host>.md`. No conf = single-machine
  vault, unchanged behaviour (every host writes `log.md`).
- **`SYSTEM/bin/fold_log.py`** — writer host only: folds sidecar lines into `log.md`
  (content-matched, idempotent, never edits a sidecar, retires archived past-month
  sidecars). Call it from your writer host's commit job.
- **Lint check 19** — FAILs on any `*.sync-conflict-*` copy in the vault.
- Tests in `SYSTEM/bin/tests/test_log_line.py`, now run in the PR gate. SCHEMA § One log
  writer; compile step 4 and the AGENTS log convention point at `log-line`.

## 2026-09-28 — optional cloud-core add-ons

New opt-in tree under `SYSTEM/optional/` (index: `SYSTEM/optional/README.md`); nothing
in the core method depends on it.

- **`core-jobs/`** — always-on Linux host running scheduled jobs: `jobwrap`
  (single-instance lock, healthchecks.io dead-man's-switch ping, hard timeout,
  ntfy on failure), `git-checkpoint` (opt-in push), `nightly-rollup`, restic
  `backup` to any S3-compatible store, shared `lib/env.{sh,py}` (required
  `VAULT`, `secret_load`), rendered systemd units + `install.sh`, `set-secret`
  (systemd `LoadCredential` / `/etc/credstore`), Makefile. Tests run in CI.
- **`gardener/`** — nightly autonomous maintainer: isolated worktree + checkpoint +
  merge-back, drives the kit's own `regen-all.sh` / `lint.sh`, `claude -p` compile of
  orphan `raw/` captures (30-min settle), inbox filing, capped action date-stamping,
  daily-note digest. Guardrails in code: `raw/` append-only (+ `raw/index.md`), `> [!human]`,
  decisions ledger, journals, AGENTS/SCHEMA/`.claude`/`.obsidian`, no deletions, checked-off
  actions. Ships in propose-mode. Tests (fake `claude`) run in CI.
- **`remote-access/`** — `capture-api` (iOS Shortcut / script → `raw/`, Cloudflare Access service
  token + JWT re-verification) and `mcp-remote` (the kit's `kb-mcp-server.py` over Streamable
  HTTP with an embedded single-user OAuth server, Access on `/authorize` only; fails closed —
  no default `ALLOWED_EMAIL` or vault). Tunnel + Access setup docs, iOS Shortcut build guide,
  systemd units. Tests need `cryptography` (skip with a message otherwise; CI installs it).
- **`cloud-core/`** — the "cloud core, home edge" architecture README tying the add-ons together
  (design rules, the full-disk-encryption lesson, SSH-behind-a-private-network guidance) and
  `vm-bootstrap.sh`: idempotent Ubuntu LTS bootstrap (required `--user` / `--vault-repo` /
  `--services-repo`, codename-agnostic apt repos, `ufw` deny-inbound + optional `--allow-rule`,
  unattended upgrades, swap, journald cap, `/etc/credstore`, optional `--path-parity-link`).

## 2026-09-28 — numbered GTD layout

**Breaking (layout).** The kit adopts a numbered GTD folder layout; `Knowledge/` is
gone. Existing users: see [`MIGRATING.md`](MIGRATING.md) and the helper
`SYSTEM/bin/migrate-to-numbered-layout.sh`.

- New folders `00 daily/`, `01 Horizons/` (Goals · vision · purpose & principles),
  `02 Areas/` (+ `Assets/`), `03 Projects/`, `04 People/`, `05 concepts/`; `raw/`,
  `Skills/`, `Agents/`, `excalidraw/`, `Actions.md` move to the root. Folder names
  single-source in `SYSTEM/bin/kb-folders.json`.
- **Initiative → Project** (`type: project`, `status: pending|active|paused|done`,
  required `area:` up-link). New templates: Area, Goal; People template gains
  `relation:` and a `type: org` variant.
- SCHEMA gains the GTD conventions: Projects/Areas/Horizons, the endpoint test,
  up-links only, relations frontmatter (`owner:` / `serviced-by:` / `relation:`),
  orientation caps + trails for projects and areas, attachments-by-ownership.
- Pydantic models for Project/Area/Goal/Horizon/Org; `.gitignore` rewritten with
  per-folder negation patterns; `pr-gate.sh` (`check_only`) updated to match.
- Scripts renamed: `*-initiatives.sh` → `active-projects.sh`, `stale-projects.sh`,
  `audit-project-next-actions.sh`; new `audit-area-reviews.sh`.

- **Boot bundle**: `SYSTEM/bin/build_boot_bundle.sh` — one generated orientation payload
  emitted by the SessionStart hook (with the old inline loader kept as a fallback);
  agents no longer re-read `index.md` at session start. New skills `file-a-new-note`
  and `review-an-area`; `initiative-worker` role → `project-worker`.

Earlier 2026-09-28 changes (rules, skills, layout-independent scripts) are listed in
`SYSTEM/log.md`.
