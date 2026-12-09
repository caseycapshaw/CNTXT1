---
name: add-a-person-to-the-kb
description: Creates a 04 People/ note (and indexes it in 05 concepts/contacts.md) for a new person relevant to your work. Use when a new person appears who is relevant to your work.
metadata:
  title: Add a Person to the KB
  type: do
  domain: kb-meta
  trigger: a new person appears who is relevant to your work
  frequency: ad-hoc
  tools: ["Read", "Write", "Edit"]
  owner: "{{NAME}}"
  status: active
  version: "1.1"
  tags: [do, kb-meta]
  aliases: ["Add a person to the KB", "add-a-person-to-the-kb"]
  summary: Creates a 04 People/ note (and indexes it in 05 concepts/contacts.md) for a new person relevant to your work.
  updated: 2026-12-09
---


# Skill — Add a person to the KB

> **When:** a new person enters the picture — a collaborator, stakeholder, or contact
> **Outcome:** a note in `04 People/` + a row in `05 concepts/contacts.md`

## When to run this
Any named person who will recur in your work: a new colleague, a counterpart on another team, someone you just met in a meeting, or a person referenced repeatedly in raw captures.

## Steps
1. Copy `04 People/People TEMPLATE.md` to `04 People/<Full Name>.md` (Title Case, with spaces).
2. Fill in the frontmatter: `status`, `org`, `team`, `role`, `reports-to`, `location`, `aliases` (nicknames + short forms).
3. Fill in the body sections: Relationship to me, Personal, Notes (one dated entry), Related.
4. In `05 concepts/contacts.md`, add a row to the relevant table (or the go-to map if they're a primary contact). Format: `| [[Full Name]] | Role | Usage context |`.
5. If you added an alias, verify the `[[alias]]` wikilink resolves (Obsidian or a quick grep).
6. Log it: `SYSTEM/bin/log-line "Added [[Full Name]] to 04 People/"` (it adds the date).

## Gotchas / rules
- Filename must be `Full Name.md` (Title Case, spaces) — this is what `[[Full Name]]` resolves to.
- Aliases go in frontmatter `aliases:`, not as separate files. A bare first name shared by two people should NOT be aliased.
- Keep per-person detail in the note, not in `05 concepts/contacts.md`. The contacts page is an index, not a biography.
- Don't add a person just because they're mentioned once. One-off names stay in the raw note.

## Done when
- [ ] `04 People/<Full Name>.md` exists and is filled in.
- [ ] A row in `05 concepts/contacts.md` links to the note.
- [ ] Logged with `SYSTEM/bin/log-line`.

## Related
[[contacts]] (the index) · [[Capture a meeting or conversation into the KB]] · [[SCHEMA]]
