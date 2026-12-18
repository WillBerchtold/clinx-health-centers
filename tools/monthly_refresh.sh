#!/usr/bin/env bash
# Monthly refresh of the funding and area files.
#
#   1. download HRSA's five area files and the funding answers (Grants.gov, Federal Register)
#   2. snapshot each part, record what changed, rebuild its tables, and check them
#   3. write a short report: what was downloaded, what changed, which files differ
#
# The records part (HRSA's yearly UDS workbooks) and the Medicare cost reports are not part of
# this run: they change once a year or once a quarter and are read by hand.
#
# Every step stops the run if it fails: a site that refuses the download, a file much smaller
# than the one before, or a table that differs from a rebuild. Nothing is committed here.
#
# Usage:  tools/monthly_refresh.sh [--dry-run]
#   --dry-run  run every step on this checkout, print the report, then put data/, snapshots/
#              and sources/ back as they were. It refuses to start if those folders hold
#              changes that are not committed, so nothing of yours is lost.
# Needs:   uv (or HC set to another way of running the healthcenters command), git.
# Writes:  raw/report.md (the report) and raw/report-line.txt (one line for a title).
# Exit 0:  the run passed (whether or not anything changed). Any other code: a step failed.
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
cd "$here"
dry=false
[[ "${1:-}" == "--dry-run" ]] && dry=true
read -r -a hc <<< "${HC:-uv run --locked healthcenters}"
kept=(data/areas data/funding snapshots/areas snapshots/funding sources/manifest.csv)

if $dry && [[ -n "$(git status --porcelain -- "${kept[@]}")" ]]; then
  echo "refused: data/, snapshots/ or sources/ hold changes that are not committed" >&2
  exit 1
fi

mkdir -p raw
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
step() {
  echo "\$ healthcenters $*" | tee -a "$log"
  "${hc[@]}" "$@" 2>&1 | tee -a "$log"
}

step fetch areas
step areas snapshot
step areas build
step areas check
step fetch funding
step funding snapshot
step funding build
step funding check

changed="$(git status --porcelain -- "${kept[@]}" | wc -l | tr -d ' ')"
day="$(date -u +%F)"
{
  echo "# Monthly refresh of $day"
  echo
  if [[ "$changed" == "0" ]]; then
    echo "Nothing changed: the files the agencies serve today give the same tables."
  else
    echo "Files that differ from the last refresh ($changed):"
    echo
    echo '```'
    git status --porcelain -- "${kept[@]}"
    echo '```'
  fi
  echo
  echo "## What each step said"
  echo
  echo '```'
  cat "$log"
  echo '```'
} > raw/report.md
if [[ "$changed" == "0" ]]; then
  echo "no change" > raw/report-line.txt
else
  echo "$changed file(s) changed" > raw/report-line.txt
fi
cat raw/report.md

if $dry; then
  git checkout -- "${kept[@]}"
  git clean -fdq -- data/areas data/funding snapshots/areas snapshots/funding
  echo "dry run: data/, snapshots/ and sources/ were put back as they were"
fi
