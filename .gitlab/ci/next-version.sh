#!/usr/bin/env bash
set -euo pipefail

# Prints the next PCSS version, based on the newest version-bearing git tag
# (vX.Y.Z, or the historical vX.Y.Z-dcp; the suffix is dropped).
#
#   .gitlab/ci/next-version.sh patch              # v0.11.0 -> v0.11.1
#   .gitlab/ci/next-version.sh minor              # v0.11.0 -> v0.12.0
#   .gitlab/ci/next-version.sh major              # v0.11.0 -> v1.0.0
#   .gitlab/ci/next-version.sh patch --line 0.11  # v0.11.3 -> v0.11.4, even when v0.13.0
#                                                 # exists (the release/0.11.x line)

usage() {
  echo "usage: $0 {major|minor|patch} [--from <vX.Y.Z> | --line <X.Y>]" >&2
  exit 2
}

part="${1:-}"
[ -n "${part}" ] || usage
shift || true

from=""
line=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --from) from="${2:-}"; shift 2 ;;
    --line) line="${2:-}"; shift 2 ;;
    *) usage ;;
  esac
done

case "${part}" in
  major|minor|patch) ;;
  *) usage ;;
esac

if [ -n "${line}" ]; then
  [ -z "${from}" ] || usage
  [ "${part}" = "patch" ] || { echo "A release line takes patch releases only." >&2; exit 2; }
  printf '%s' "${line}" | grep -Eq '^[0-9]+\.[0-9]+$' || { echo "'${line}' is not MAJOR.MINOR." >&2; exit 2; }
  from="$(git tag --list "v${line}.*" --sort=-v:refname | grep -E "^v${line//./\\.}\.[0-9]+$" | head -1)" || from=""
  [ -n "${from}" ] || { echo "No v${line}.Z tag found; a release line starts from a release." >&2; exit 1; }
fi

if [ -z "${from}" ]; then
  # Newest version-bearing tag, including the historical vX.Y.Z-dcp names but
  # not -rc/-alpha/-beta pre-releases. The suffix is dropped, so
  # "next-version.sh minor" on v0.10.0-dcp gives v0.11.0.
  from="$(git tag --list 'v*' --sort=-v:refname \
    | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$' \
    | grep -Ev '^v[0-9]+\.[0-9]+\.[0-9]+-(rc|alpha|beta)([.-]|$)' \
    | head -1)" || from=""
fi

# Accept the old vX.Y.Z-dcp spelling and strip the suffix.
from="${from%%-*}"

if [ -z "${from}" ]; then
  echo "No version tag found; pass --from <version>." >&2
  exit 1
fi

if ! printf '%s' "${from}" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$'; then
  echo "'${from}' is not a vMAJOR.MINOR.PATCH version." >&2
  exit 1
fi

version="${from#v}"
major="${version%%.*}"
rest="${version#*.}"
minor="${rest%%.*}"
patch="${rest#*.}"

case "${part}" in
  major) major=$((major + 1)); minor=0; patch=0 ;;
  minor) minor=$((minor + 1)); patch=0 ;;
  patch) patch=$((patch + 1)) ;;
esac

printf 'v%s.%s.%s\n' "${major}" "${minor}" "${patch}"
