---
type: note
of: "[[SCHEMA]]"
description: The closed tag registry — every `tags:` value in the vault must be a slug listed here (lint check 9 FAILs on unknown tags).
---
# Tag registry

The law for `tags:` (SCHEMA § Frontmatter (v2)). A tag adds information `type:` doesn't, so never tag a note with its own type.
A tag is a slug: lowercase letters, digits and hyphens only (`home-garden`, never `Home`, `home/garden` or `home_garden`).
To add a tag, add a row `| \`slug\` | meaning |` here in the same edit that first uses it; a row that doesn't parse fails lint. Keep the list short: merge near-duplicates, and drop a
tag that only one note uses. This is a starter vocabulary — grow it from your own notes.

| Tag | Meaning |
| :-- | :-- |
| `kb-meta` | about the KB itself |
| `method` | reusable method or approach |
| `standing-fact` | concept kind: durable fact |
| `watchlist` | watched items with triggers |
| `research` | research topics |
| `evaluation` | comparing options or products |
| `tools` | software and hardware tools |
| `ai` | AI topics |
| `agents` | agent roles and machinery |
| `skills` | skills machinery |
| `automation` | automated workflows |
| `family` | family members and household |
| `friend` | personal friends |
| `service-provider` | paid vendors and tradespeople |
| `home` | house and household |
| `assets` | owned physical things |
| `finances` | household money |
| `health` | health topics |
| `travel` | trips |
| `writing` | writing |
| `ideas` | idea backlog |
| `purpose` | purpose and principles |
| `vision` | long-range vision |
