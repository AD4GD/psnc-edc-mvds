#!/usr/bin/env bash
set -euo pipefail

# Read-only release helper. Tags are created by the pipeline of develop or of a release/X.Y.x
# line, never by hand. See README.md, section "Releases and image tags".
#
#   .gitlab/ci/release.sh check  v0.11.0    # on develop, or on release/0.11.x for a line release
#   .gitlab/ci/release.sh status v0.11.0
#
# Pipeline and release status come from the GitLab API and need GITLAB_TOKEN
# (read_api) in the environment; without it those checks are skipped with a warning.

GITLAB_URL="${GITLAB_URL:-https://gitlab.pcss.pl}"

die() { echo "error: $*" >&2; exit 1; }
info() { echo "==> $*"; }

usage() {
  cat >&2 <<'EOF'
usage:
  .gitlab/ci/release.sh check  <vX.Y.Z> [--allow-branch] [--allow-older] [--skip-pipeline]
  .gitlab/ci/release.sh status <vX.Y.Z>
EOF
  exit 2
}

project_path() {
  local remote path
  remote="$(git remote get-url origin 2>/dev/null)" || die "origin remote not found"
  case "${remote}" in
    *gitlab.pcss.pl:*) path="${remote#*gitlab.pcss.pl:}" ;;
    *gitlab.pcss.pl/*) path="${remote#*gitlab.pcss.pl/}" ;;
    *) die "origin does not point at ${GITLAB_URL}" ;;
  esac
  path="${path%.git}"
  [ -n "${path}" ] || die "cannot derive the project path from ${remote}"
  printf '%s' "${path}"
}

api_get() {
  local path="$1"
  [ -n "${GITLAB_TOKEN:-}" ] || return 1
  curl -fsS --max-time 30 -H "PRIVATE-TOKEN: ${GITLAB_TOKEN}" \
    "${GITLAB_URL%/}/api/v4/projects/${PROJECT_ENC}${path}"
}

json_first_field() {
  python3 -c 'import json,sys
d=json.load(sys.stdin)
print(d[0].get(sys.argv[1], "") if d else "")' "$1"
}

validate_version() {
  printf '%s' "$1" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$' ||
    die "'$1' is not vMAJOR.MINOR.PATCH (pre-release: vX.Y.Z-rc.N)"
}

check_clean_tree() {
  [ -z "$(git status --porcelain)" ] || die "working tree is not clean"
}

# The branch a version is released from: release/X.Y.x when that line is checked out, else develop.
release_ref() {
  local version="${1%%-*}" branch line
  branch="$(git rev-parse --abbrev-ref HEAD)"
  line="${version#v}"
  line="${line%.*}"
  if [ "${branch}" = "release/${line}.x" ]; then printf '%s' "${branch}"; else printf 'develop'; fi
}

check_branch() {
  local allow_branch="$1" ref="$2" branch
  branch="$(git rev-parse --abbrev-ref HEAD)"
  if [ "${allow_branch}" != "true" ] && [ "${branch}" != "${ref}" ]; then
    die "current branch is '${branch}', this version is tagged on ${ref} (use --allow-branch to override)"
  fi
}

# A line release follows the rest of its line only; a develop release follows every release.
check_version_order() {
  local version="$1" ref="$2" pattern='^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$' line newest highest
  if [ "${ref}" != "develop" ]; then
    line="${ref#release/}"
    line="${line%.x}"
    pattern="^v${line//./\\.}\.[0-9]+(-[0-9A-Za-z.-]+)?$"
  fi
  newest="$(git tag --list 'v*' --sort=-v:refname | grep -E "${pattern}" | head -1)" || newest=""
  [ -n "${newest}" ] || return 0
  highest="$(printf '%s\n%s\n' "${newest}" "${version}" | sort -V | tail -1)"
  [ "${highest}" = "${version}" ] || die "version ${version} is not newer than the newest tag ${newest}"
}

check_tag_free() {
  local version="$1" remote_tags
  git rev-parse -q --verify "refs/tags/${version}" >/dev/null && die "tag ${version} already exists locally"
  remote_tags="$(git ls-remote --tags origin "refs/tags/${version}")" || die "git ls-remote failed"
  [ -z "${remote_tags}" ] || die "tag ${version} already exists on origin"
}

check_pushed() {
  local allow_older="$1" ref="$2"
  git fetch --tags origin >/dev/null 2>&1 || die "git fetch origin failed"
  git merge-base --is-ancestor HEAD "origin/${ref}" ||
    die "HEAD is not on origin/${ref}; push the commit first"
  if [ "$(git rev-parse HEAD)" != "$(git rev-parse "origin/${ref}")" ]; then
    if [ "${allow_older}" = "true" ]; then
      info "warning: HEAD is not the tip of origin/${ref}; tagging an older commit"
    else
      die "HEAD is not the tip of origin/${ref}; pull first or pass --allow-older"
    fi
  fi
}

pipeline_for() {
  local sha="$1" ref="$2"
  api_get "/pipelines?sha=${sha}&ref=${ref}&per_page=1" 2>/dev/null || return 1
}

check_pipeline() {
  local sha="$1" ref="$2" body status
  [ -n "${GITLAB_TOKEN:-}" ] || { info "warning: no GitLab token, skipping pipeline check"; return 0; }
  body="$(pipeline_for "${sha}" "${ref}")" || { info "warning: cannot query the pipeline, skipping check"; return 0; }
  status="$(printf '%s' "${body}" | json_first_field status)"
  [ -n "${status}" ] || { info "warning: no pipeline found for ${sha}, skipping check"; return 0; }
  [ "${status}" = "success" ] || die "pipeline for ${sha} is '${status}', not success"
  info "pipeline for ${sha}: success"
}

check_harbor() {
  local sha="$1"
  [ "${CHECK_HARBOR_IMAGES:-false}" = "true" ] || return 0
  [ -n "${HARBOR_URL:-}" ] || die "CHECK_HARBOR_IMAGES=true but HARBOR_URL is not set"
  local images="${PUBLIC_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider identity-provider-ishare}"
  local img ref
  for img in ${images}; do
    ref="${HARBOR_URL%/}/demeter/edc-connector/${img}:commit-${sha}"
    docker manifest inspect "${ref}" >/dev/null 2>&1 ||
      die "image ${ref} not found (build this commit first)"
  done
  info "Harbor images for ${sha}: present"
}

run_check() {
  local version="$1" allow_branch="$2" skip_pipeline="$3" allow_older="$4" sha ref
  validate_version "${version}"
  ref="$(release_ref "${version}")"
  check_clean_tree
  check_branch "${allow_branch}" "${ref}"
  check_pushed "${allow_older}" "${ref}"
  check_version_order "${version}" "${ref}"
  check_tag_free "${version}"
  sha="$(git rev-parse HEAD)"
  info "version ${version} on ${ref} at $(git rev-parse --short HEAD) (${sha})"
  if [ "${skip_pipeline}" != "true" ]; then
    check_pipeline "${sha}" "${ref}"
  fi
  check_harbor "${sha}"
}

cmd_check() {
  local version="" allow_branch=false skip_pipeline=false allow_older=false
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --allow-branch) allow_branch=true; shift ;;
      --allow-older) allow_older=true; shift ;;
      --skip-pipeline) skip_pipeline=true; shift ;;
      -*) usage ;;
      *) [ -z "${version}" ] || usage; version="$1"; shift ;;
    esac
  done
  [ -n "${version}" ] || usage
  run_check "${version}" "${allow_branch}" "${skip_pipeline}" "${allow_older}"
  info "OK: ${version} can be tagged"
}

cmd_status() {
  local version="$1" body status
  [ -n "${version}" ] || usage
  git rev-parse -q --verify "refs/tags/${version}" >/dev/null || die "tag ${version} does not exist locally"
  info "tag ${version} -> $(git rev-parse --short "${version}^{commit}")"
  if [ -z "${GITLAB_TOKEN:-}" ]; then
    info "no GitLab token; pipeline and release status unavailable"
    return 0
  fi
  body="$(pipeline_for "$(git rev-parse "${version}^{commit}")" "${version}")" || body=""
  status="$(printf '%s' "${body}" | json_first_field status 2>/dev/null || true)"
  info "pipeline: ${status:-<none>}"
  if api_get "/releases/${version}" >/dev/null 2>&1; then
    info "release: ${GITLAB_URL%/}/${PROJECT_PATH}/-/releases/${version}"
  else
    info "release: not created yet"
  fi
}

COMMAND="${1:-}"
[ -n "${COMMAND}" ] || usage
shift || true

PROJECT_PATH="$(project_path)"
PROJECT_ENC="$(printf '%s' "${PROJECT_PATH}" | sed 's|/|%2F|g')"

case "${COMMAND}" in
  check) cmd_check "$@" ;;
  status) cmd_status "${1:-}" ;;
  *) usage ;;
esac
