#!/usr/bin/env bash
# regen-all.sh — run every generator lint.sh verifies, in the right order, so
# a scheduled maintainer (or you) can make lint green before having to guess
# at intent. Deterministic, fail-loud: any generator's non-zero exit is
# reported and the run ends non-zero, same spirit as the generators
# themselves (SYSTEM/SCHEMA.md § Generated sections — "pin expected input
# headers and exit non-zero rather than write partial or silently-wrong
# output").
#
# Order matters: mirrors first (they create/rename Skills/ notes), then the link
# map (which maps them), then the content-derived indexes, then the action
# census last since it can reflect any #action lines the earlier steps touched.
#
# Every generator the starter ships is wired below.
#
# Usage: SYSTEM/bin/regen-all.sh
#   Exit 0 = every generator ran clean. Exit 1 = at least one failed (see the
#   per-step FAIL lines above the summary).
set -uo pipefail
_BIN="$(cd "$(dirname "$0")" && pwd)"
cd "$_BIN/../.." || exit 1   # vault root

# One writer per generated file (SYSTEM/SCHEMA.md): on a multi-machine vault
# (SYSTEM/writer-host.conf names a host) the generated views are rewritten only
# on the writer host, so two machines never rewrite the same file inside one
# sync window (that makes sync-conflict copies). Run anywhere else, this script
# hands the run to the writer. Best effort, not a proof: a file-sync tool does
# not order files, so the handshake shows the link works, not that every edit
# has landed.
#   1. drops this host's token file and waits until the writer can read it,
#   2. runs itself there over ssh,
#   3. waits for the writer's done-token to sync back (so lint sees fresh views).
# writer-host.conf keys: `ssh=` (ssh target, default the host name), `path=`
# (the vault's path on the writer, default the same path as here), `user=`
# (the account that owns the vault there; needs passwordless sudo for that
# account when ssh lands as another).
# An unreachable writer is a declared FAIL (exit 1), never a silent local run.
# REGEN_LOCAL=1 runs here anyway, at the conflict risk. The tokens travel
# through SYSTEM/.sync/ (gitignored, one file pair per host), which must stay
# in the synced set. REGEN_WAIT_S (whole
# seconds, default 90) bounds each wait.
conf="SYSTEM/writer-host.conf"
if [ "${REGEN_LOCAL:-}" != 1 ] && [ -f "$conf" ] && ! w_host="$(python3 SYSTEM/bin/log-line --is-writer)"; then
  fail() { echo "FAIL  regen-all: $* — nothing regenerated."; exit 1; }
  key() { sed -n "s/^[[:space:]]*$1=//p" "$conf" | head -n1 | sed 's/^[[:space:]]*//; s/[[:space:]]*$//'; }
  [ -n "$w_host" ] || fail "couldn't read the writer host (SYSTEM/bin/log-line --is-writer failed)"
  w_ssh="$(key ssh)"; w_ssh="${w_ssh:-$w_host}"
  w_path="$(key path)"; path_from_conf="$w_path"; w_path="${w_path:-$PWD}"
  w_user="$(key user)"
  # Every value below is pasted into a command the writer's shell parses, so
  # refuse anything that could break out of its quotes.
  case "$w_path" in *[\'\"\$\`\\]*|'')
    if [ -n "$path_from_conf" ]; then fail "path= in $conf has a quote, \$, backquote or backslash — use a plain path"
    else fail "this vault's path '$w_path' has a quote, \$, backquote or backslash — move the vault to a plain path, or set path= in $conf if it sits at a plain path on the writer"; fi ;;
  esac
  case "$w_user" in *[!A-Za-z0-9._-]*) fail "user= in $conf must be a plain account name" ;; esac
  case "$w_ssh" in -*|*[!A-Za-z0-9._@:-]*) fail "ssh= in $conf must be a plain ssh target (host, user@host or an ssh config alias)" ;; esac
  wait_s="${REGEN_WAIT_S:-90}"
  case "$wait_s" in ''|*[!0-9]*) fail "REGEN_WAIT_S must be whole seconds, got '$wait_s'" ;; esac
  tries=$(( 10#$wait_s / 2 )); [ "$tries" -ge 1 ] || tries=1
  me="${LOG_LINE_HOST:-$(hostname -s 2>/dev/null || hostname)}"; me="$(printf '%s' "$me" | tr -cd 'A-Za-z0-9._-')"
  sync_tok="SYSTEM/.sync/regen-sync-token.$me"; done_tok="SYSTEM/.sync/regen-done-token.$me"  # one pair per host: no two hosts write one file
  echo "regen-all: $me is not the writer host ($w_host) — regenerating there."
  tok="$me-$(date +%s)-$$"; mkdir -p SYSTEM/.sync
  printf '%s\n' "$tok" > "$sync_tok"
  # Run a command on the writer in a bash login shell (so uv & co. are on
  # PATH), as the `user=` account when set and ssh didn't land as it (that
  # account needs no login shell of its own; the ssh account's shell must be
  # POSIX). The command must hold no single quotes. ssh -n: never read the
  # caller's stdin.
  onw() {
    if [ -n "$w_user" ]; then
      ssh -n -o ConnectTimeout=10 -o BatchMode=yes "$w_ssh" "if [ \"\$(id -un)\" = '$w_user' ]; then bash -lc '$1'; else sudo -n -H -u '$w_user' bash -lc '$1'; fi"
    else
      ssh -n -o ConnectTimeout=10 -o BatchMode=yes "$w_ssh" "bash -lc '$1'"
    fi
  }
  got=""
  for _ in $(seq 1 "$tries"); do
    # A missing token exits 0 (keep waiting); any other failure is the link or the account.
    got="$(onw "cat \"$w_path/$sync_tok\" 2>/dev/null || true")"; s=$?
    got="$(printf '%s\n' "$got" | tail -n 1)"  # a chatty login profile prints first,
    case "$got" in *"$tok") got="$tok" ;; esac    # maybe with no newline before the token
    [ "$s" = 255 ] && fail "can't reach $w_host (ssh '$w_ssh' failed). Fix the link, or run with REGEN_LOCAL=1 knowing it risks sync-conflict copies"
    [ "$s" != 0 ] && fail "can't run commands on $w_host${w_user:+ as $w_user} (exit $s; with user= ssh needs passwordless sudo to it)"
    [ "$got" = "$tok" ] && break; sleep 2
  done
  [ "$got" = "$tok" ] || fail "$w_host hasn't received this host's token after about ${wait_s}s (file sync down, SYSTEM/.sync not synced, or path= wrong in $conf). Fix it, or run with REGEN_LOCAL=1 knowing it risks sync-conflict copies"
  onw "cd \"$w_path\" && REGEN_LOCAL=1 bash SYSTEM/bin/regen-all.sh && printf \"%s\n\" \"$tok\" > \"$done_tok\""
  rc=$?
  [ "$rc" = 255 ] && fail "ssh to $w_host ended with 255 mid-run (the link dropped, or the run itself exited 255)"
  if [ "$rc" = 0 ]; then
    for _ in $(seq 1 "$tries"); do
      [ "$(cat "$done_tok" 2>/dev/null)" = "$tok" ] && { echo "regen-all: outputs synced back from $w_host."; exit 0; }
      sleep 2
    done
    echo "WARN  regen-all: ran on $w_host but its outputs haven't synced back yet — lint may see stale generated views."
  else
    echo "FAIL  regen-all: the run on $w_host failed (exit $rc) — see its output above."
  fi
  exit "$rc"
fi

rc=0
step() {
  local name="$1"; shift
  echo "== $name =="
  if "$@"; then
    echo "OK    $name"
  else
    echo "FAIL  $name (exit $?)"
    rc=1
  fi
  echo
}
skip() { echo "SKIP  $1"; echo; }

step ".claude mirrors"       uv run python SYSTEM/bin/build_claude_mirrors.py
step "link-map"              ./SYSTEM/bin/build-link-map.sh   # after mirrors: it maps the Skills/ mirror files
step "index Concepts/Areas"  uv run python SYSTEM/bin/build_index_lists.py
step "index Projects"        uv run python SYSTEM/bin/build_index_projects.py
step "contacts directory"    uv run python SYSTEM/bin/build_contacts_directory.py
step "horizon serves"        uv run python SYSTEM/bin/build_horizon_serves.py --write
step "directory indexes"     uv run python SYSTEM/bin/build_directory_indexes.py --write
step "skills indexes"        uv run python SYSTEM/bin/build_skills_indexes.py
# The census needs the <!-- actions:auto:start/end --> marker pair in Actions.md
# (opt-in — see SYSTEM/bin/README.md); skip cleanly until you add it.
if grep -qs 'actions:auto:start' Actions.md; then
  step "actions census"      python3 SYSTEM/bin/actions.py --write
else
  skip "actions census (no actions:auto markers in Actions.md)"
fi

echo
if [ "$rc" = 0 ]; then
  echo "regen-all: all generators ran clean — run SYSTEM/bin/lint.sh to verify."
else
  echo "regen-all: one or more generators FAILED (see above) — a human must look; lint will still be red under LINT_STRICT=1."
fi
exit "$rc"
