#!/usr/bin/env bash
set -euo pipefail

# Release helper: preflight, annotated tag, push, pipeline/release status.
# See README.md, section "Releases and image tags".
#
#   scripts/release.sh check  v0.11.0
#   scripts/release.sh tag    v0.11.0 --staging-ok [--wait] [--dry-run]
#   scripts/release.sh status v0.11.0
#
# GITLAB_TOKEN is read from the environment or ~/.config/gitlab-pat. The token
# needs write_repository (push the tag) and read_api (pipeline/release status).

GITLAB_URL="${GITLAB_URL:-https://gitlab.pcss.pl}"
TOKEN_FILE="${GITLAB_TOKEN_FILE:-${HOME}/.config/gitlab-pat}"
WAIT_SECONDS="${RELEASE_WAIT_SECONDS:-1800}"
POLL_SECONDS="${RELEASE_POLL_SECONDS:-15}"

die() { echo "error: $*" >&2; exit 1; }
info() { echo "==> $*"; }

usage() {
  cat >&2 <<'EOF'
usage:
  scripts/release.sh check  <vX.Y.Z> [--allow-branch] [--allow-older] [--skip-pipeline]
  scripts/release.sh tag    <vX.Y.Z> --staging-ok [--allow-older] [--wait] [--dry-run]
  scripts/release.sh status <vX.Y.Z>
EOF
  exit 2
}

load_token() {
  if [ -n "${GITLAB_TOKEN:-}" ]; then
    return 0
  fi
  if [ -f "${TOKEN_FILE}" ]; then
    GITLAB_TOKEN="$(tr -d '[:space:]' < "${TOKEN_FILE}")"
    export GITLAB_TOKEN
  fi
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

check_branch() {
  local allow_branch="$1" branch
  branch="$(git rev-parse --abbrev-ref HEAD)"
  if [ "${allow_branch}" != "true" ] && [ "${branch}" != "develop" ]; then
    die "current branch is '${branch}', release tags are created on develop (use --allow-branch to override)"
  fi
}

check_version_order() {
  local version="$1" newest highest
  newest="$(git tag --list 'v*' --sort=-v:refname | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$' | head -1)" || newest=""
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
  local allow_older="$1"
  git fetch --tags origin >/dev/null 2>&1 || die "git fetch origin failed"
  git merge-base --is-ancestor HEAD origin/develop ||
    die "HEAD is not on origin/develop; push the commit first"
  if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/develop)" ]; then
    if [ "${allow_older}" = "true" ]; then
      info "warning: HEAD is not the tip of origin/develop; tagging an older commit"
    else
      die "HEAD is not the tip of origin/develop; pull first or pass --allow-older"
    fi
  fi
}

pipeline_for() {
  local sha="$1" ref="$2"
  api_get "/pipelines?sha=${sha}&ref=${ref}&per_page=1" 2>/dev/null || return 1
}

check_pipeline() {
  local sha="$1" body status
  [ -n "${GITLAB_TOKEN:-}" ] || { info "warning: no GitLab token, skipping pipeline check"; return 0; }
  body="$(pipeline_for "${sha}" develop)" || { info "warning: cannot query the pipeline, skipping check"; return 0; }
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
      die "image ${ref} not found (build this commit on develop first)"
  done
  info "Harbor images for ${sha}: present"
}

run_check() {
  local version="$1" allow_branch="$2" skip_pipeline="$3" allow_older="$4" sha
  validate_version "${version}"
  check_clean_tree
  check_branch "${allow_branch}"
  check_pushed "${allow_older}"
  check_version_order "${version}"
  check_tag_free "${version}"
  sha="$(git rev-parse HEAD)"
  info "version ${version} on $(git rev-parse --short HEAD) (${sha})"
  if [ "${skip_pipeline}" != "true" ]; then
    check_pipeline "${sha}"
  fi
  check_harbor "${sha}"
}

push_tag() {
  local version="$1"
  if [ -n "${GITLAB_TOKEN:-}" ]; then
    local askpass
    askpass="$(mktemp "${TMPDIR:-/tmp}/git-askpass.XXXXXX")"
    trap "rm -f '${askpass}'" EXIT
    cat > "${askpass}" <<'EOF'
#!/bin/sh
case "$1" in
  *Username*) echo oauth2 ;;
  *) echo "$GITLAB_TOKEN" ;;
esac
EOF
    chmod 700 "${askpass}"
    GIT_ASKPASS="${askpass}" GIT_TERMINAL_PROMPT=0 git push origin "${version}"
    rm -f "${askpass}"
    trap - EXIT
  else
    git push origin "${version}"
  fi
}

wait_for_pipeline() {
  local version="$1" deadline status body
  deadline=$(( $(date +%s) + WAIT_SECONDS ))
  while :; do
    body="$(pipeline_for "$(git rev-parse "${version}^{commit}")" "${version}")" || body=""
    status="$(printf '%s' "${body}" | json_first_field status 2>/dev/null || true)"
    case "${status}" in
      success) info "tag pipeline: success"; return 0 ;;
      failed|canceled) die "tag pipeline: ${status}" ;;
      "") info "waiting for the tag pipeline to appear..." ;;
      *) info "tag pipeline: ${status}" ;;
    esac
    [ "$(date +%s)" -lt "${deadline}" ] || die "timed out waiting for the tag pipeline"
    sleep "${POLL_SECONDS}"
  done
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

cmd_tag() {
  local version="" staging_ok=false wait=false dry_run=false allow_older=false
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --staging-ok) staging_ok=true; shift ;;
      --allow-older) allow_older=true; shift ;;
      --wait) wait=true; shift ;;
      --dry-run) dry_run=true; shift ;;
      -*) usage ;;
      *) [ -z "${version}" ] || usage; version="$1"; shift ;;
    esac
  done
  [ -n "${version}" ] || usage
  [ "${staging_ok}" = "true" ] || die "pass --staging-ok after testing this commit on staging"
  run_check "${version}" false false "${allow_older}"

  if [ "${dry_run}" = "true" ]; then
    info "dry run: git tag -a ${version} -m \"${version}\""
    info "dry run: git push origin ${version}"
    return 0
  fi

  git tag -a "${version}" -m "${version}"
  info "created annotated tag ${version} on $(git rev-parse --short HEAD)"
  push_tag "${version}"
  info "pushed ${version}"

  if [ "${wait}" = "true" ]; then
    [ -n "${GITLAB_TOKEN:-}" ] || die "--wait needs GITLAB_TOKEN"
    wait_for_pipeline "${version}"
  else
    info "tag pipeline: ${GITLAB_URL%/}/${PROJECT_PATH}/-/pipelines?ref=${version}"
  fi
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
load_token

case "${COMMAND}" in
  check) cmd_check "$@" ;;
  tag) cmd_tag "$@" ;;
  status) cmd_status "${1:-}" ;;
  *) usage ;;
esac
