# SYSTEM/bin — KB tooling

One script, one job. Everything runs from any cwd (each script `cd`s to the
vault root itself). The two you'll touch most: `lint.sh` (run it after any
structural change) and `build-link-map.sh` (run it after adding/renaming any
concept, project, person, or skill).

| Script | Job |
| :-- | :-- |
| `regen-all.sh` | Run every generator the kit ships, in order, fail-loud (link map, `.claude` mirrors, index sections, contacts + horizon views, directory + skills indexes, action census if opted in). **Run it before `lint.sh`** — most red is a stale generated view. On a multi-machine vault, off the writer host it runs on the writer over ssh (SCHEMA § One writer per file). |
| `lint.sh` | Deterministic KB health check (mechanical checks, numbered in its header; exit 0 = green). Its check-1 variables are the **authoritative** root-exception + structural-folder lists. Stale generated views and word-cap overruns are **WARN** (fix: `regen-all.sh`); `LINT_STRICT=1` FAILs them (CI). Interactive runs use this; scheduled runs use `lint-delta.sh`. |
| `lint-delta.sh` | Scheduled-run wrapper for `lint.sh` — alarms on the finding-count **delta**, not the total (a permanently-red check is an invisible check). State in `SYSTEM/.cache/` (gitignored). |
| `kb-folders.json` / `kb-folders.sh` | **Single source of the numbered content-folder names** (`00 daily` … `05 concepts`) — scripts read the JSON (Python) or source the `.sh` (shell, also carries `extract_aliases` and `kb_is_project_note`). Rename a folder here first, then in the prose that mirrors it. |
| `kb_projects.py` | Where project notes live: `03 Projects/<slug>/<slug>.md` (and `archive/<slug>/`), a legacy flat `<slug>.md` still read. Every script that lists projects goes through it (`project_notes`, `is_project_rel`); `kb_is_project_note` in `kb-folders.sh` is its shell twin. Tests: `tests/test_project_folders.py`. |
| `project_to_folder.py` | Move flat project notes into their folders (`<slug>.md` → `<slug>/<slug>.md`, into an existing sibling folder if there is one). Rewrites relative Markdown links in the moved notes and links into them across the vault — except append-only files (`raw/`, the log, `decisions.md`, the journals, `skill-impact.md`, trails), `author_type: human` notes and `> [!human]` callouts, which it leaves alone with a WARN. `--all` or one slug/path; dry run unless `--write`. Refuses the whole batch on an overwrite, a case-only name clash, a reserved name (`archive`, `trails`) or a missing write permission. Lint check 6a names what's left. |
| `audit-project-next-actions.sh` | GTD next-action audit: every `status: active` project must carry ≥1 open `#action` — or, with an external task source, ≥1 open task homed on it (lint check 10). |
| `audit-area-reviews.sh` | GTD review-cadence audit: every area/horizon's `reviewed:` is within its `review:` window (lint check 12, WARN-only). |
| `cap_check.py` | Script-measured word caps (`cap_config.json`; never by model estimate): registered role digests + `## Now & next` / `## Milestones` sections of projects and areas. Lint check 11. |
| `cap_overflow.py` | Mechanical remedy for an over-cap `## Milestones`: moves the oldest bullets verbatim into `03 Projects/trails/<slug>-trail.md` (areas: `02 Areas/trails/`) and leaves a pointer. Dry-run by default; `--write` applies. |
| `task_source.py` | The task-source switch (`SYSTEM/task-source.conf`): `source=notes` (default — `#action` lines in notes) or `source=external` (your task app, via a JSON mirror your own job writes; the contract is in its docstring). Every task reader goes through it; `status` / `list` / `priority` / `next` / `next-all` / `lint` (lint check 22). Tests: `tests/test_task_source.py`. |
| `task_outbox.py` | External source only: queue a task request (`add --origin … --name … [--note …]`) for your mirror job to create in the app, from a machine or agent that can't reach it. MCP: `kb_task_request`. |
| `actions.py` | Action census (from the live task source) — counts, `#priority` list, per-home totals, **stale** (`➕` stamp > 30d) and **unknown-age** (no stamp) lists. Opt in by adding `<!-- actions:auto:start -->` / `<!-- actions:auto:end -->` to `Actions.md`, then `--write`. |
| `kb_stats.py` | The KB's own telemetry: boot cost, section-cap overruns, action counts, log growth, orphan raw captures, lint time. Stdout report; `--write` appends a trend line to `SYSTEM/stats/` and writes `SYSTEM/kb-stats.md` (generated). |
| `rotate_log.sh` | Keep `SYSTEM/log.md` to the current month; older months move verbatim to `SYSTEM/log/YYYY-MM.md`. Idempotent; `--dry-run` previews. |
| `log-line` | Append one entry to the log the one-writer way: `SYSTEM/log.md` on the writer host (or everywhere, with no `SYSTEM/writer-host.conf`), else this host's own `SYSTEM/log.d/<YYYY-MM>.<host>.md` sidecar. Adds the `- YYYY-MM-DD — ` prefix. `log-line --is-writer` exits 0 when this host is the writer (shell scripts use it for the one-writer rules). SCHEMA § One log writer. |
| `fold_log.py` | Writer host only: fold new sidecar lines into `SYSTEM/log.md` (content-matched, idempotent, never edits a sidecar; retires a past month's sidecar once archived). Call it from the writer host's commit job. Tests: `tests/test_log_line.py`. |
| `build-link-map.sh` | Regenerate `SYSTEM/link-map.md` — every `[[target]]` (slugs + `aliases:`, inline or block-list form) → file path; fails on duplicate keys. |
| `validate_frontmatter.py` | Pydantic validation of every concept / project / area / horizon / goal / person+org / skill / agent note against `SYSTEM/schemas` (run via `uv run`; lint check 9). `--coverage` checks every `.md` in the content roots, plus `tags:` against the registry `SYSTEM/tags.md` (frontmatter v2). |
| `add_missing_frontmatter.py` | One-shot frontmatter v2 backfill: prepends a minimal valid block to `00 daily/` notes (`type: daily` + `date:` from the file name) and `raw/` captures (`type: raw` + `captured:` when the name has a date) that have none. Bodies never change (checked byte for byte). Dry run unless `--write`. Tests: `tests/test_add_missing_frontmatter.py`. |
| `build_boot_bundle.sh` | The session **boot bundle** — one generated, ≤6k-token orientation payload (host + jobs, Quick map, inbox, `#priority` actions, plan + calendar, log tail) emitted by the SessionStart hook. `--size` checks the byte budget. Env knobs: `KB_LAUNCHD_PREFIX`, `KB_TIMER_PREFIX`, `KB_PEERS`, `CAL_CACHE`, `BUDGET_BYTES`. |
| `build_index_projects.py` | Generate `index.md`'s `## Projects` section (Pending / Live / Done) between `<!-- projects:auto -->` markers from each project's frontmatter + first Now & next paragraph. `--check` = drift (lint check 15). |
| `build_index_lists.py` | Generate `index.md`'s `## Concepts` and `## Areas` sections from each note's `description:` (lint check 15a). |
| `build_contacts_directory.py` | Generate the vendor/service directory below the `<!-- generated -->` marker of `05 concepts/contacts.md` from `04 People/` frontmatter (`type: org` + operational `relation:` classes; lint check 15b). |
| `build_horizon_serves.py` | Rewrite the "Serving" lists below `<!-- generated -->` on `01 Horizons/` notes from the `serves:` up-links of areas and projects; fails on an unknown `serves:` target (lint check 14). |
| `build_directory_indexes.py` | Regenerate the per-folder `index.md` tables from note frontmatter, with a `_Generated:` freshness stamp. `--write` applies; default/`--check` reports drift (stamp-insensitive). |
| `build_skills_indexes.py` | Regenerate the per-TYPE `Skills/<TYPE>/<TYPE> Index.md` tables from skill frontmatter. |
| `active-projects.sh` | List every active project + its next open action. |
| `stale-projects.sh` | List active projects overdue for a check-in. |
| `migrate-to-numbered-layout.sh` | One-shot helper for the `Knowledge/…` → numbered-layout move (dry run by default; `--apply` moves, rewrites paths, flips `initiative` → `project`). See `MIGRATING.md`. |
| `aging-actions.sh` | List open `#action` checkboxes older than a threshold — exact age from the `➕` stamp, `~` git-log estimates for unstamped ones (tallied apart as *unknown age*). |
| `rollup-daily-weeks.sh` | Archive past daily notes into weekly folders. |
| `sync-from-upstream.sh` | Preview-first puller of framework files from a fetch-only upstream kit remote. `--reconcile` drains the pending-updates queue: commits you authored (by `git config user.email` or patch-id) are marked applied. |
| `kb-mcp-server.py` | MCP server pointing Claude Desktop at the vault. |
| `kb-lookup.sh` / `kb_lookup.py` | Ranked "where is X?" note search — run it before saying anything is missing from the KB (SCHEMA § Lookup rule). Scores title/aliases/description above body, compiled notes above raw captures and day notes, skips logs and generated files, prints the matching fact lines and the scope searched. Stdlib only; also the `kb_lookup` MCP tool. Tests: `tests/test_kb_lookup.py`. |
| `lookup_benchmark.py` | Run `SYSTEM/lookup-benchmark.tsv` against `kb_lookup`: each query's expected note must rank in the top 3 (lint check 20; a line whose note is gone from the vault only warns). |
| `check_skills.py` | Mechanical skill-authoring rules on every `.claude/skills/*/SKILL.md` (name/description limits + a sentence starting "Use …" that says when, `metadata.version` under `metadata:`, body < 500 lines, reference files one level deep); WARNs on dated detail in Steps/Gotchas (lint check 21). The judgment half is the Author a Skill route. Stdlib only. Tests: `tests/test_check_skills.py`. |
| `excalidraw.py` | Excalidraw diagram helper (see the Create an Excalidraw skill). |
| `backfill-action-dates.sh` | One-time backfill of `#action` created (`➕`) dates from git history; dry-run by default, aborts on squashed history. |

Scripts that touch content folders read the folder names from `kb-folders.json` / `kb-folders.sh` — never hard-code them.

Generated-output conventions for anything these scripts write:
`Skills/RULE/Maintain Generated Sections.md`.
