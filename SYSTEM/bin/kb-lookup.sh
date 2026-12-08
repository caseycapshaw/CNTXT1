#!/usr/bin/env bash
# kb-lookup.sh — ranked "where is X?" search. Run this BEFORE saying anything is missing
# from the KB. Wrapper for kb_lookup.py (stdlib python; no uv needed). See SCHEMA § Lookup rule.
exec python3 -I "$(cd "$(dirname "$0")" && pwd)/kb_lookup.py" "$@"
