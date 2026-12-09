---
name: run-a-project
description: 'Opens, updates, or closes a 03 Projects/ note that carries a multi-action workstream from start to done. Use when an outcome needs multiple actions over time (rule of thumb: 3+ actions or more than a week).'
metadata:
  title: Run a Project
  type: do
  domain: kb-meta
  trigger: "an outcome needs multiple actions over time (rule of thumb: 3+ actions or more than a week)"
  frequency: ad-hoc
  tools: ["Write", "Edit", "Read"]
  owner: "{{NAME}}"
  status: active
  version: "1.3"
  tags: [do, kb-meta]
  aliases: ["Run a project", "Run an initiative", "Run an Initiative", "Start an initiative", "Start a project", "Close a project", "Open a project", "run-a-project"]
  summary: Opens, updates, or closes a 03 Projects/ note that carries a multi-action workstream from start to done.
  updated: 2026-12-09
---


# Skill — Run a project

> **When:** a goal is bigger than a single `#action` — multiple actions over
> time, accreting decisions and state · **Outcome:** one project folder
> `03 Projects/<slug>/` whose note `<slug>.md` carries the whole workstream from open to done
> **Design note:** projects keep concept mechanics (`type: project`
> frontmatter, evergreen Now & next) but live in their own top-level folder
> for Obsidian-view prominence. Conventions in [[SCHEMA]].

## Start

1. Create the folder `03 Projects/<kebab-slug>/` and copy `03 Projects/Project TEMPLATE.md`
   into it as `<kebab-slug>.md` (the note keeps the slug, so `[[<kebab-slug>]]` resolves).
   Every supporting file (drafts, working notes, exports) goes in the same folder; a
   supporting `.md` there is `type: note` + `of: "[[<kebab-slug>]]"`.
2. Fill frontmatter (`status: active`, `started:` today, required `area:`)
   and the **Outcome** line — if you can't state "done" in two lines, it
   isn't a project yet. Optional `serves:` → a `type: goal` note when the
   project clearly advances one H3 outcome (does not replace `area:`).
3. Create the first concrete task in your task source (`SYSTEM/task-source.conf`).
   Notes (the default): seed **Actions** with a `- [ ] … #action` line (add
   `#priority` if it's a focus item). External: create it in your task app,
   homed on this note (no app access: `python3 SYSTEM/bin/task_outbox.py add`).
4. Index it: add the project to `index.md`'s **Projects (live)** Quick-map
   line *and* its Projects section (one-line summary).
5. Regenerate the link map (`SYSTEM/bin/build-link-map.sh`). If `serves:`
   was set, also `uv run python SYSTEM/bin/build_horizon_serves.py --write`.
   Log it with `SYSTEM/bin/log-line "<text>"`.

## Keep it current (whenever the workstream moves)

- Rewrite **Now & next** in place — it's the return-point summary, not a log.
- Append dated one-liners to **Decisions** and **Milestones** as they happen.
- Add/complete tasks in your task source (notes: `#action`s inline). Bump `updated:`.
- New durable *general* knowledge discovered along the way still compiles into
  regular concepts — the project links to them, it doesn't hoard them.

## Close

1. Complete or explicitly drop every open task (notes: check off the
   `#action`s; dropped ones get a one-line reason — don't delete silently).
2. Final **Milestones** entry stating the outcome; set `status: done`
   (or `paused` with a why, if shelved).
3. Distill any durable knowledge into the relevant concept(s) if it isn't
   already there. The project note is the permanent record — never
   delete it.
4. **Archive it:** `git mv` the project's whole folder to
   `03 Projects/archive/<slug>/` (note and files together; done projects
   live there, live + paused ones stay at the `03 Projects/` top level), then
   regenerate the link map (`SYSTEM/bin/build-link-map.sh` — wikilinks keep
   resolving, only the path changes).
5. Move its `index.md` entry from the live line/list to the section's Done
   line. Log the close with `SYSTEM/bin/log-line`.

## Gotchas / rules

- **Not everything is a project** — a single action stays an `#action`
  in its home note; a recurring procedure is a [[skills|Skill]], not a project.
- **Tasks live in the task source, homed on the project note** — notes mode:
  inline `#action`s that aggregate to `Actions.md` under the project's
  filename; external: the app, mirrored into the note's `## Tasks` block.
  Never keep a separate task list for the project.
- **Don't let Now & next become a diary** — it's rewritten state; history
  belongs in Decisions/Milestones.
- A concept that turns out to be goal-shaped converts by `git mv` into
  `03 Projects/<slug>/<slug>.md` (its own folder) + frontmatter swap to `type: project` + the missing
  sections + link-map regen (wikilinks are basename-based, so existing links
  keep resolving).

## Done when

- [ ] Project note exists at `03 Projects/<slug>/<slug>.md` with `type: project` frontmatter and a two-line Outcome; lint check 6a passes.
- [ ] Listed in `index.md` (Quick map live line + Projects section).
- [ ] At least one open task seeded in the task source (notes: an inline `#action`).
- [ ] Link map regenerated; logged with `SYSTEM/bin/log-line`.

## Related
[[skills]] (skill index) · [[SCHEMA]] (conventions) · [[Optimize the knowledge base]] (projects are part of the index-budget review)
