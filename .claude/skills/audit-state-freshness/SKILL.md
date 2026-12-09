---
name: audit-state-freshness
description: Audits the always-loaded surfaces for stale state-shaped claims and fixes drift in place. Use when monthly with the optimize pass, when the index Quick map feels behind reality, or on request.
metadata:
  title: Audit State Freshness
  type: check
  domain: kb-meta
  trigger: monthly with the optimize pass, when the index Quick map feels behind reality, or on request
  frequency: monthly
  tools: ["Read", "Grep", "Edit"]
  owner: "{{NAME}}"
  version: "1.2"
  status: active
  tags: [check, kb-meta]
  aliases: ["Audit state freshness", "state freshness audit", "second brain audit", "audit-state-freshness"]
  summary: Audits the always-loaded surfaces for stale state-shaped claims and fixes drift in place.
  updated: 2026-12-09
---


# Skill — Audit state freshness

> **When:** monthly alongside [[Optimize the knowledge base]], or whenever the
> always-loaded surfaces "feel" behind reality
> **Outcome:** every state-shaped claim on the always-loaded surfaces is
> confirmed against its source or fixed in place; unresolvables become
> tasks in your task source, homed on their notes

## When to run this

This is the **judgment layer** of lint that `SYSTEM/bin/lint.sh` can't do —
adapted from Cole Medin's
[second-brain-audit](https://github.com/coleam00/skills/tree/main/.claude/skills/second-brain-audit)
skill. Core distinction: **state** (current values — replaced in place; here
`05 concepts/` and project "Now & next" sections) vs **events** (dated
occurrences — append-only; here `raw/`, logs, Decisions/Milestones). Stale
*state* on an always-loaded surface poisons every session that starts from it.

## Steps

1. **Enumerate the always-loaded surfaces** — what every session reads before
   any note: the `index.md` Quick map (if you run the SessionStart hook, it
   injects the head of this file), `CLAUDE.md`, any agent auto-memory index,
   and today's `daily/` note if you use daily notes.
2. **Extract every state-shaped claim** from those surfaces — balances,
   statuses (OPEN/DONE/ordered/pending), "next:" items, counts, dates that
   have since passed, "as of" figures. Events (dated milestones) are exempt.
3. **Verify each claim against its source**: the owning concept/project
   note first, then the freshest `raw/` capture or attachment. Sort into
   **confirmed / contradicted / unsupported**.
4. **Sweep frontmatter staleness**: any note whose body carries entries newer
   than its `updated:` stamp; any live project whose Quick-map one-liner
   predates its latest "Now & next".
5. **Fix contradictions in place**: rewrite the stale Quick-map line or claim
   (don't append a correction under it — state gets *replaced*), bump
   `updated:` on touched notes, refresh the index footer date.
6. **Escalate what can't be resolved from the vault** as a task in your task
   source, homed on the owning note (notes, the default: an inline `#action`
   there; `source=external` in `SYSTEM/task-source.conf`: the task app or
   `python3 SYSTEM/bin/task_outbox.py add`) (e.g. two credible sources disagree — that's a
   reconcile task for a human, not an edit).
7. **Report, leading with the single most damaging finding** — the one that
   would have misled the next session worst.
8. **Log** one line with `SYSTEM/bin/log-line`; run `SYSTEM/bin/lint.sh` to confirm the
   mechanical checks are still green.

## Gotchas / rules

- The Quick map duplicates state on purpose (injection budget) — duplication
  is fine, *drift* is the bug. Every one-liner must match its source note.
- Don't "fix" a surprising number by overwriting it; if evidence conflicts,
  it's step 6 (escalate), not step 5.
- "As of YYYY-MM-DD" qualifiers make a claim an event-shaped snapshot —
  acceptable, but check whether fresher data exists.

## Done when

- [ ] Every state claim on the always-loaded surfaces is confirmed or fixed
- [ ] Unresolvables are tasks in the task source, homed on their notes
- [ ] `SYSTEM/bin/lint.sh` green, one line logged with `SYSTEM/bin/log-line`

## Related

[[Run the KB health check]] (mechanical sibling) · [[Optimize the knowledge base]] ·
[[karpathy-method]] (the lint stage this job deepens)
