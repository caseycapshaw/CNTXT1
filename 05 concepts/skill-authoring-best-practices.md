---
type: concept
description: The checkable rules for writing Agent Skills (SKILL.md + reference files), from Anthropic's skill-authoring best practices — the compliance standard for this KB's `.claude/skills/`.
updated: 2026-12-08
status: current
tags: [concept, method, skills]
---

# Concept — Skill authoring best practices

**Method note.** How to write a skill that an agent finds, follows, and runs the same way across models. This is the
standard the KB's own skills ([[skills]], canonical in `.claude/skills/<slug>/SKILL.md`) are audited against.
Primary source: Anthropic's [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices).

## Hard rules (frontmatter — validated)
- `name`: ≤64 chars, lowercase letters/numbers/hyphens only, no XML tags, must not contain "anthropic" or "claude".
- `description`: non-empty, ≤1,024 chars, no XML tags, says **what it does + when to use it** with the trigger terms
  the agent will match on — here, a sentence starting "Use …" (e.g. "Use when …"). (It's injected into the system
  prompt and drives skill selection.)
- **Voice:** Anthropic's guide asks for third person ("Creates …"). This KB also accepts a verb-first or noun phrase
  ("Run the …", "The single-door …") — several shipped skills open that way — but never "I" or "you". This is the
  rule [[Author a Skill]] step 4 reviews against.

## Structure
- **SKILL.md body under 500 lines** — an overview that points to detail files (progressive disclosure).
- **References one level deep** from SKILL.md. Nested chains get partially read (an agent may preview with `head -100`).
- **Reference files >100 lines start with a contents list** so partial reads still show the full scope.
- Split by domain (one file per area/client/dataset); descriptive file names; forward-slash paths only.
- Scripts are **executed, not loaded** — say "run X" vs "see X" explicitly; prefer scripts for deterministic steps.

## Content
- **Concise:** assume the model is smart; every paragraph must justify its tokens. Don't over-explain for strong models.
- **Degrees of freedom per step:** high (goals/heuristics) · medium (template + parameters) · low (exact script, no
  flags) for fragile/irreversible steps — money, deletion, migrations. Ask "what if the agent did this differently?"
- **Workflows:** clear steps; for complex order-dependent work a copyable checklist with "if this fails, return to step N".
- **Feedback loops:** validate → fix → repeat before finalising (a script or a guide doc as the validator).
- No time-sensitive instructions (put legacy behaviour under `## History`); one term per concept; a default tool
  rather than a menu of options; concrete examples; MCP tools fully qualified (`mcp__<server>__<tool>`, the form Claude Code shows).
- **Dependencies explicit:** list required packages / the install line next to the script that needs it.

## Testing
- At least three evaluations; test with every model you'll run it on (small model: enough guidance? mid model: clear
  and efficient? large model: not over-explained?). Iterate by watching a fresh agent use the skill on real tasks.

## How it's enforced here
- **Mechanical rules → lint check 21** (`SYSTEM/bin/check_skills.py`, hard FAIL) on every `.claude/skills/*/SKILL.md`.
- **Judgment rules → the template** (`Skills/Skill TEMPLATE.md`: Dependencies, freedom-per-step, confirm gates, loops,
  History) and the [[Author a Skill]] route (step-4 review + fresh-agent dry run); check 21 WARNs on dated detail in
  Steps/Gotchas.
- Every change is ledgered in `SYSTEM/skill-impact.md` (SCHEMA § Skills).

## Where this KB aligns / differs
- Canonical skills live in `.claude/skills/`, with generated `Skills/` mirrors ([[skills]]); RULE-type skills
  (e.g. [[Keep Machinery Vendor-Portable]]) are standing rules rather than procedures — the degrees-of-freedom and
  checklist rules apply to procedural (DO) skills first.
- Descriptions here say what the skill does **and** "Use when …" — not triggers-only, as some third-party guidance
  suggests.

## Related
[[skills]] · [[Author a Skill]] · [[karpathy-method]]
