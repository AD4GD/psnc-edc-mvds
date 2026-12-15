#!/bin/sh
# Usage: trivy-new-findings.sh <head dir> <base dir>
# Prints the HIGH and CRITICAL findings of <head dir> that <base dir> does not have and exits 1 if
# there are any. The full report of <head dir> goes to trivy.json in the current directory.
set -eu

head_dir=$1
base_dir=$2
template="@$(dirname "$0")/trivy-findings.tpl"
tmp=$(mktemp -d)

scan() {
  trivy fs --quiet --scanners vuln,misconfig --severity HIGH,CRITICAL --ignore-unfixed \
    --skip-dirs '**/.trivy-cache' "$@"
}
# Writes to a file first: sh has no pipefail, and a failed convert must not read as "no findings".
findings() {
  trivy convert --quiet --format template --template "$template" --output "$tmp/lines" "$1"
  sed '/^$/d' "$tmp/lines" | sort -u > "$2"
}

scan --format json --output trivy.json "$head_dir"
scan --skip-db-update --skip-check-update --format json --output "$tmp/base.json" "$base_dir"
findings trivy.json "$tmp/head.txt"
findings "$tmp/base.json" "$tmp/base.txt"
comm -13 "$tmp/base.txt" "$tmp/head.txt" > "$tmp/new.txt"

if [ -s "$tmp/new.txt" ]; then
  echo "New HIGH and CRITICAL findings:"
  cat "$tmp/new.txt"
  exit 1
fi
echo "No new HIGH or CRITICAL findings."
