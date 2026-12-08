---
type: do                  # do | check | format | rule — must match the folder (DO/CHECK/FORMAT/RULE)
domain:                   # dev | kb-meta | ops-comms | (your domain)
trigger:                  # the cue that fires this skill, in one clause
frequency:                # ad-hoc | daily | weekly | monthly | once | …
tools: []                 # CLIs / files / services used, as a list
owner: "{{NAME}}"
status: active            # active | draft | superseded
version: "1.0"            # contract version — bump on every ADOPTED line in SYSTEM/skill-impact.md
tags: [do]                # first tag = the type; add the domain
aliases: ["{Imperative Title}"]   # short forms so [[alias]] resolves
summary:                  # one sentence: what it does — feeds the generated <TYPE> Index.md row
updated: {YYYY-MM-DD}
---

# Skill — {Imperative Title}

> **When:** {the trigger cue} · **Frequency:** {…} · **Tools:** {…}
> **Outcome:** {what "done" looks like — and where the output lands}

## Dependencies
{Every CLI / package / credential / host / MCP server the steps use, each with a one-line verify or install,
e.g. `which yt-dlp || brew install yt-dlp` · `ssh -o ConnectTimeout=5 <host> true` · MCP tools fully qualified
(`mcp__<server>__<tool>`). Search = `rg`.}

## Steps
{Match the degree of freedom to the risk of each step:
 · judgment steps → state the goal, not micro-steps (high freedom);
 · fragile / irreversible steps (send, upload, publish, push, pay, delete, restart a live service, sudo, write a
   ledger) → the exact command + "show {{NAME}} X and wait for a yes" (low freedom).
For long, order-dependent workflows give a copyable checklist. For quality-critical output add a loop:
"run <check>; if it fails, fix and return to step N". Keep steps timeless — no dates or "currently X".}
1. …
2. …

## Gotchas / rules
{The non-obvious constraints that make this job fail if missed — the reason this runbook exists.}
- …

## Done when
- [ ] {acceptance checks — what proves the job is actually complete}

## History
{Optional. Dated notes, incidents, and "why it changed" — kept out of the steps.}

## Related
{[[concept]] for the why/context · [[Person]]s involved · sibling [[Skill]]s.}

<!--
CONVENTIONS (delete in real skills)
• Filename = Skills/<TYPE>/<Imperative Title>.md, Title Case With Spaces —
  e.g. "Skills/DO/Create a Pull Request.md". Wikilink as [[Create a Pull Request]].
  Skill H1 starts "# Skill — ".
• TYPE taxonomy: DO = performs a recurring task · CHECK = verifies/audits something ·
  FORMAT = produces/structures an artifact · RULE = a standing convention/policy.
  The frontmatter `type:` (lowercase) must match the folder.
• A Skill is the SINGLE SOURCE OF TRUTH for the *steps* of a recurring task; the matching
  concept note keeps the *why/context/principles* and links here.
• Voice = agent-executable: imperative, tool-specific, no fluff. Assume a smart model — explain only what it
  can't know; no ALL-CAPS shouting except on genuinely fragile steps.
• AUTHORING RULES — follow [[skill-authoring-best-practices]] via the [[Author a Skill]] route. Lint check 21
  (SYSTEM/bin/check_skills.py) FAILs on: name ≠ folder / not [a-z0-9-] / >64 chars / contains claude|anthropic;
  description empty, >1024 chars, has a <tag>, or no sentence starting "Use …" (e.g. "Use when …"); missing metadata.version;
  SKILL.md body ≥ 500 lines; a reference .md not linked from SKILL.md, linking a further .md, or >100 lines
  without a "## Contents" list. Reference bulk (long recipes, examples, style guides) goes in a reference
  file in the skill folder, linked directly from SKILL.md (one level deep).
• New skills: no "When to run this" section — the cue goes in the When banner and the description,
  preconditions in Dependencies, when-NOT-to-run cases in Gotchas. Older skills may keep theirs.
• `summary:` is what index tables show — one stable sentence, no trailing "use when …".
• CANONICAL HOME (standard Claude/Grok configuration, 2026-08-27): author the skill
  at .claude/skills/<kebab-slug>/SKILL.md — top-level `name:` + `description:` (the
  "Use when…" trigger text), then this template's org-schema keys indented under
  `metadata:` plus `metadata.title:` (the Imperative Title). Claude Code, Grok
  Build, and other SKILL.md-standard agents auto-discover it there.
• The visible Skills/<TYPE>/<Imperative Title>.md note is a GENERATED
  MIRROR — never write it by hand. After adding/renaming a skill run:
  uv run python SYSTEM/bin/build_claude_mirrors.py && uv run python
  SYSTEM/bin/build_skills_indexes.py && SYSTEM/bin/build-link-map.sh
• Index every skill in 05 concepts/skills.md.
• Skills/ is a STRUCTURAL folder, not the inbox (like 04 People/, daily/).
-->
