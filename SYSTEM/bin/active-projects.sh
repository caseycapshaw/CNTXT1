#!/usr/bin/env bash
# active-projects.sh — list every active project + its next open action.
# Scans the project notes in 03 Projects/<slug>/<slug>.md (archive/ and TEMPLATE
# files excluded) for
# frontmatter `status: active`, then prints each note's first open `#action`
# checkbox (or "(no open actions)" if none) — with source=external, its first
# open task from the task app's mirror (SYSTEM/bin/task_source.py). Feeds the
# daily-plan rollup.
# Exit 0 always (an empty list is not an error).
set -uo pipefail
_BIN="$(cd "$(dirname "$0")" && pwd)"
cd "$_BIN/../.."   # vault root
# shellcheck source=kb-folders.sh
. "$_BIN/kb-folders.sh"

count=0
src="$(python3 SYSTEM/bin/task_source.py source 2>/dev/null || echo notes)"
[ "$src" = external ] && ext_next="$(python3 SYSTEM/bin/task_source.py next-all 2>/dev/null)"
for f in "$KB_PROJECTS"/*.md "$KB_PROJECTS"/*/*.md; do
  kb_is_project_note "$f" "$KB_PROJECTS" || continue   # <slug>/<slug>.md (or legacy flat)
  case "$f" in *TEMPLATE*) continue ;; esac
  # frontmatter status: active (first block only; strip trailing comment)
  status="$(awk '/^---$/{c++; next} c==1 && /^status:/{sub(/^status:[[:space:]]*/,""); sub(/[[:space:]]*#.*$/,""); print; exit} c==2{exit}' "$f")"
  [ "$status" = "active" ] || continue
  count=$((count + 1))
  slug="$(basename "$f" .md)"
  if [ "$src" = external ]; then
    next="$(printf '%s\n' "$ext_next" | awk -F'\t' -v h="$f" '$1 == h { sub(/^[^\t]*\t/, ""); print; exit }')"
  else
    next="$(grep -m1 -E '^[[:space:]]*- \[ \] .*#action' "$f" | sed -E 's/^[[:space:]]*- \[ \][[:space:]]*//')"
  fi
  printf '%s\n' "[[$slug]]"
  if [ -n "$next" ]; then
    printf '  next: %s\n' "$next"
  else
    printf '  next: (no open actions)\n'
  fi
done

[ "$count" -eq 0 ] && echo "(no active projects)"
exit 0
