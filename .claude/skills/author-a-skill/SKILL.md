---
name: author-a-skill
description: The required route for creating or editing any skill in .claude/skills/ — template, judgment-rule review, mechanical checks, ledger, mirrors, and a fresh-agent dry run. Use when a new skill is about to be written, an existing skill's steps or gotchas are being changed, a session distills a repeated procedure into a skill, or a skill is being reviewed for compliance.
metadata:
  title: Author a Skill
  type: do
  domain: kb-meta
  trigger: "a skill is about to be created or edited"
  frequency: ad-hoc
  tools: ["Skills/Skill TEMPLATE.md", "SYSTEM/bin/check_skills.py", "build_claude_mirrors.py", "build_skills_indexes.py", "build-link-map.sh", "a fresh subagent (dry run)"]
  owner: "{{NAME}}"
  status: active
  version: "1.1"
  updated: 2026-12-08
  tags: [do, kb-meta]
  aliases: ["Author a Skill", "Write a skill", "Create a skill", "Edit a skill", "author-a-skill"]
  summary: The one route for creating or editing a skill so it meets the authoring rules, mechanically and by judgment.
---

# Skill — Author a Skill

> **When:** any new skill, or any edit to an existing skill's steps, gotchas, or description · **Frequency:** ad-hoc · **Tools:** the template, `check_skills.py`, the mirror generators, a dry-run subagent
> **Outcome:** a canonical `.claude/skills/<slug>/SKILL.md` that passes lint check 21 **and** the judgment review below, with a ledger line, a version bump, and rebuilt mirrors.

The rules themselves live in [[skill-authoring-best-practices]] and SCHEMA § Skills — this skill is the route that applies them. Lint only enforces the mechanical half; the judgment half is enforced here, by step 4.

## Dependencies
- `python3 SYSTEM/bin/check_skills.py` runs (exit 0 = mechanical rules pass).
- `Skills/Skill TEMPLATE.md` exists (the hand-maintained template; the comment block at its end is the house conventions).
- `uv run python SYSTEM/bin/build_claude_mirrors.py --check` runs (the mirror generator; needs `uv`, see `setup.md`).

## Steps
```
- [ ] 1 Decide: new skill, or edit an existing one?
- [ ] 2 Draft from the template
- [ ] 3 Mechanical check
- [ ] 4 Judgment review (the gate lint can't run)
- [ ] 5 Dry run with a fresh agent
- [ ] 6 Ledger + version + mirrors + log
```

1. **New or edit?** `ls .claude/skills/` and `rg --hidden -i "<keyword>" .claude/skills` first. Prefer extending a sibling skill over a near-duplicate; a new skill earns its place only if it has a distinct trigger. Pick the type (do/check/format/rule) and an imperative, verb-first title; slug = kebab of the title.
2. **Draft from `Skills/Skill TEMPLATE.md`** into `.claude/skills/<slug>/SKILL.md` — top-level `name:` + `description:`, the org keys under `metadata:`. Never write the `Skills/` mirror. Reference bulk (long recipes, examples, setup guides) goes in a sibling file linked directly from SKILL.md.
3. **Run `python3 SYSTEM/bin/check_skills.py`.** If it fails, fix and re-run until exit 0.
4. **Judgment review.** Open any note the draft points to, then read the draft against each line; fix and re-read until every line holds. (Review-only run, e.g. a compliance audit: report PASS/FAIL per line with the failing lines quoted, and edit nothing.)
   - [ ] **Description** says what it does + "Use when …" with the words {{NAME}} would actually say. Third person, a verb-first or a noun phrase all pass; never "I"/"you" ([[skill-authoring-best-practices]] § Voice).
   - [ ] **Timeless body.** Steps and Gotchas state standing rules. Dated incidents, measured one-off numbers, "once X happened" stories, status claims about the present, and version notes live in `## History`. Test for a number: if every run applies it (a default, a limit, a preset), it stays; if it records what happened once, it moves. Add `## History` the first time anything moves there. Check 21 WARNs on dated detail in Steps/Gotchas.
   - [ ] **Freedom matches risk.** Judgment steps state the goal; fragile or irreversible steps (send, pay, delete, publish, push, restart) give the exact command plus "show {{NAME}} X and wait for a yes".
   - [ ] **Loops.** Any output {{NAME}} or a system consumes without re-checking (a file, an email, a calendar write) has validate → fix → re-check ("if it fails, return to step N").
   - [ ] **Dependencies** list every CLI, runtime, app, config entry, host and credential, each with a one-line verify (a pointer to a setup file is fine for installs, not for the verify); search is `rg`.
   - [ ] **Concise.** Nothing a strong model already knows; nothing restated from another note — point to it instead (SCHEMA pointer-over-restatement).
   - [ ] **Done when** checks are observable (a file exists, a command exits 0), not "it looks good".
   - [ ] **Privacy.** No secrets or credential values; secret-manager references only.
5. **Dry run.** Dispatch a fresh subagent (e.g. Claude Code's Agent tool, `general-purpose`) with only the SKILL.md path and a realistic task, told to *plan* — list the exact actions it would take and every point where it had to guess — without writing anything. Each guess or wrong action is a gap: fix the skill and return to step 3. Skip only for a typo-level edit.
6. **Record.**
   - Version: new skill `1.0`; an edit bumps `metadata.version` (major = steps change meaning, minor = steps added/clarified) and `metadata.updated`.
   - Ledger: one line in `SYSTEM/skill-impact.md` — `- YYYY-MM-DD — [[Title]] — ADOPTED — vX.Y: what changed — why — pointer` ({{NAME}}'s explicit OK = ADOPTED; a proposal awaiting {{NAME}} = PARKED).
   - Mirrors: `uv run python SYSTEM/bin/build_claude_mirrors.py && uv run python SYSTEM/bin/build_skills_indexes.py && SYSTEM/bin/build-link-map.sh`; a new skill also gets a row in `05 concepts/skills.md`.
   - `SYSTEM/bin/log-line "<what changed>"`; then `SYSTEM/bin/lint.sh` — if it fails on the skill, fix and return to step 3.

## Gotchas / rules
- Passing lint is not compliance — check 21 can't see a dated incident in Gotchas or a missing confirm gate. Step 4 is the part that keeps getting skipped.
- Third-party skill guidance (e.g. a plugin's "writing-skills") may say descriptions should be triggers-only; this KB's rule is what-it-does + "Use when …". The KB rule wins here.
- Generic improvements to a skill made in your own instance are framework, not personal — candidates for [[Sync an improvement to CNTXT1]].

## Done when
- [ ] `check_skills.py` exits 0 and every step-4 line holds
- [ ] Dry run returned no unresolved guesses (or was legitimately skipped)
- [ ] Ledger line written, version bumped, mirror present in `Skills/<TYPE>/`, link map resolves the title, lint shows no new FAIL

## Related
[[skill-authoring-best-practices]] (the rules) · [[skills]] (the index) · `Skills/Skill TEMPLATE.md` · [[Close a Session]] (proposes skill changes) · `SYSTEM/skill-impact.md` (the ledger)
