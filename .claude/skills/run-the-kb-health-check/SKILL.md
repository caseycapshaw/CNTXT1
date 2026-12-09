---
name: run-the-kb-health-check
description: Produces a green/issues verdict on KB mechanical health (broken links, stale actions, inbox pile-up). Use when on request, or automatically at end of day if automated.
metadata:
  title: Run the KB Health Check
  type: check
  domain: kb-meta
  trigger: on request, or automatically at end of day if automated
  frequency: weekly manual / daily automated
  tools: ["Grep", "Glob", "Read"]
  owner: "{{NAME}}"
  version: "1.2"
  status: active
  tags: [check, kb-meta]
  aliases: ["Run the KB health check", "run-the-kb-health-check"]
  summary: Produces a green/issues verdict on KB mechanical health (broken links, stale actions, inbox pile-up).
  updated: 2026-12-08
---


# Skill — Run the KB health check

> **When:** on request ("run the knowledge health check") or on a schedule
> **Outcome:** a verdict (green / issues) + a list of any real problems to fix

## When to run this
- Weekly as a manual habit.
- Automatically at 6pm if you've installed the `SYSTEM/optional/automation/daily-summary.sh` job.
- Any time you suspect the KB has drifted (broken links, stale actions, inbox pile-up).

## Steps
1. **Regenerate first — `SYSTEM/bin/regen-all.sh`.** Most red is a stale
   generated view (mirrors, indexes, link map, caps), not a decision; regen
   clears it mechanically. Under plain `lint.sh` those checks print **WARN**,
   not FAIL; `LINT_STRICT=1` FAILs them again (the post-regen gate).
2. **Mechanical half — run `SYSTEM/bin/lint.sh`.** Do NOT hand-re-derive its
   checks; the script is the single source of truth for what "mechanically
   sound" means (inbox clean incl. registered exceptions, wikilinks + aliases
   resolve, index complete, frontmatter present + Pydantic-valid,
   descriptions present, no stray non-`.md` files, Quick map within the
   SessionStart injection budget). Exit 0 = mechanical green; on failure the
   script names each offender.
3. **Judgment half — the checks a script can't run:**
   - **Stale facts:** any always-loaded claim (index one-liners, `CLAUDE.md`)
     contradicted by a fresher note? (Deep version: [[Audit State Freshness]].)
   - **Resolved open questions:** any note's Open questions actually answered
     elsewhere?
   - **Actions real:** spot-check open tasks — genuinely still open?
     Notes source (the default): open `#action`s, completed ones checked,
     not deleted (`SYSTEM/bin/aging-actions.sh` lists the old ones).
     External source: the Stale list in `Actions.md` and
     `python3 SYSTEM/bin/task_source.py status` (mirror fresh?); the review
     itself happens in the task app.
   - **Projects current:** `SYSTEM/bin/stale-projects.sh` — any active
     note weeks-stale, or done-in-substance but not archived?
   - **Raw provenance (spot-check):** a concept with zero `[[raw/…]]`
     cites is a soft warning, not a hard failure.
   - **Generated sections alive:** stamps within cadence AND the generating
     jobs' logs clean — a fresh stamp can hide a failing generator.
4. **Report.** State: `green — <one clause>` or `issues — <sub-bullet per real
   problem>`. Log a one-line entry in `SYSTEM/log.md`.

## Gotchas / rules
- **Never hand-copy lint's rule lists into this note** — copied rules drift
  stale the moment the script evolves. Reference the script; let it carry the
  details.
- `daily/` notes are ephemeral working notes; judgment checks skip them.
- A missing `raw/` citation is a soft warning, not a hard failure.
- If a *judgment* finding recurs, consider promoting it to a mechanical
  `lint.sh` check — that's the [[Audit the KB System]] feedback rule.

## Done when
- [ ] `lint.sh` run and its verdict recorded.
- [ ] Judgment layer done: stale facts, open questions, actions, projects,
      generated-section logs.
- [ ] Verdict reported: `green` or `issues — <list>`.
- [ ] One-line entry appended to `SYSTEM/log.md` with the verdict.

## Related
[[karpathy-method]] · [[SCHEMA]] · [[Capture a meeting or conversation into the KB]]
