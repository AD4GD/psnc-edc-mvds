#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Publish images to public DockerHub (https://hub.docker.com/u/psncedcmvds)
#
# One image set serves every project; differences come from configuration and
# deployment profiles. The published tags are derived from the git ref:
#
#   sha-<short-sha>   every publish; immutable, use it to pin or roll back
#   <git-tag>         release pipelines, e.g. v0.11.0; immutable
#   latest            newest stable release only; moving
#
# A branch publish gets only sha-<short-sha>. On a release pipeline the image
# built and tested on develop is promoted as is - Build images does not run for
# tags. `latest` moves only forward on stable vX.Y.Z tags, so a feature branch,
# a pre-release or a backport can never become "latest".
#
# Inputs:
#   PUBLIC_IMAGES            optional, space separated override of the image list
#   PUBLIC_IMAGE_KEEP        optional, default 5 - how many sha-<hex> tags to
#                            keep per image; 0 disables pruning
#   PUBLIC_IMAGE_PROTECT     optional, space separated tags that are never
#                            pruned (e.g. a sha tag a deployment is pinned to)
#
# Retention: only sha-<hex> tags are pruned. Release tags and latest are never
# touched.
# ---------------------------------------------------------------------------

DOCKER_REPO="psncedcmvds" # username on DockerHub

: "${CI_REGISTRY_DOMAIN:?CI_REGISTRY_DOMAIN is not set}"
: "${CI_COMMIT_SHA:?CI_COMMIT_SHA is not set}"

# The tag `make push` gives every image of this commit. CI_IMAGE_TAG is
# "local-build", which is never pushed and on a shared runner may hold another
# branch's build.
SRC_TAG="commit-${CI_COMMIT_SHA}"

GIT_TAG="${CI_COMMIT_TAG:-}"
SHORT_SHA="${CI_COMMIT_SHORT_SHA:-$(git rev-parse --short HEAD)}"
KEEP="${PUBLIC_IMAGE_KEEP:-5}"
PROTECT=" ${PUBLIC_IMAGE_PROTECT:-} "

case "${KEEP}" in
  ''|*[!0-9]*)
    echo " PUBLISHING BLOCKED: PUBLIC_IMAGE_KEEP must be a non-negative integer."
    exit 1
    ;;
esac

is_docker_tag() {
  printf '%s' "$1" | grep -Eq '^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$'
}

is_release_tag() {
  printf '%s' "$1" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$'
}

if [ -n "${GIT_TAG}" ] && ! is_docker_tag "${GIT_TAG}"; then
  echo " PUBLISHING BLOCKED: git tag '${GIT_TAG}' is not a valid Docker tag."
  exit 1
fi

# A release tag must point at a commit merged to develop. The release script
# enforces this; repeat it here for tags created in the UI. Fail closed: a shallow
# clone or a missing origin/develop must not turn the check into a silent pass
# (the job sets GIT_DEPTH=0).
if [ -n "${GIT_TAG}" ]; then
  if [ -f "$(git rev-parse --git-dir)/shallow" ] ||
    ! git rev-parse -q --verify refs/remotes/origin/develop >/dev/null; then
    echo " PUBLISHING BLOCKED: cannot check that ${GIT_TAG} is on origin/develop"
    echo " (shallow clone or no origin/develop). The job needs GIT_DEPTH=0."
    exit 1
  fi
  if ! git merge-base --is-ancestor HEAD refs/remotes/origin/develop; then
    echo " PUBLISHING BLOCKED: ${GIT_TAG} is not on origin/develop."
    echo " Release tags must point to a commit merged to develop."
    exit 1
  fi
fi

# `latest` is a moving pointer to the newest stable release. A backport (a
# stable tag older than the newest stable tag) still gets its immutable tags,
# but must not move `latest` backwards.
MOVE_LATEST=false
if [ -n "${GIT_TAG}" ] && is_release_tag "${GIT_TAG}"; then
  MOVE_LATEST=true
  previous="$(git tag --list 'v*' --sort=-v:refname \
    | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' \
    | grep -F -v -x "${GIT_TAG}" \
    | head -1)" || previous=""
  if [ -n "${previous}" ]; then
    highest="$(printf '%s\n%s\n' "${previous}" "${GIT_TAG}" | sort -V | tail -1)"
    if [ "${highest}" != "${GIT_TAG}" ]; then
      MOVE_LATEST=false
      echo " WARNING: ${GIT_TAG} is older than ${previous}; latest will not move."
    fi
  fi
fi

# Images to push
read -r -a IMAGES <<<"${PUBLIC_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider identity-provider-ishare}"

# Tags every image gets published under
TAGS=("sha-${SHORT_SHA}")
if [ -n "${GIT_TAG}" ]; then
  TAGS+=("${GIT_TAG}")
  [ "${MOVE_LATEST}" = "true" ] && TAGS+=("latest")
fi

# A git tag may coincide with a derived tag; push each tag once.
UNIQUE=()
for TAG in "${TAGS[@]}"; do
  case " ${UNIQUE[*]:-} " in
    *" ${TAG} "*) continue ;;
  esac
  UNIQUE+=("${TAG}")
done
TAGS=("${UNIQUE[@]}")

echo "=================================================================="
echo " Ref     : ${CI_COMMIT_REF_NAME:-unknown}"
echo " Release : ${GIT_TAG:-<none>}"
echo " Latest  : ${MOVE_LATEST}"
echo " Source  : ${SRC_TAG}"
echo " Tags    : ${TAGS[*]}"
echo " Images  : ${IMAGES[*]}"
echo " Keep    : ${KEEP} sha tag(s) per image"
echo "=================================================================="

# The runner's DOCKER_AUTH_CONFIG takes precedence over `docker login` and its
# credentials cannot pull from the demeter project.
unset DOCKER_AUTH_CONFIG
echo "${HARBOR_PASSWORD}" | docker login "${HARBOR_URL}" -u "${HARBOR_USERNAME}" --password-stdin
echo "${DOCKERHUB_PASS}" | docker login -u "${DOCKERHUB_USER}" --password-stdin

# ---------------------------------------------------------------------------
# Retention. The docker CLI cannot delete remote tags, so this goes through the
# DockerHub HTTP API and needs its own JWT. DOCKERHUB_PASS must be an access
# token with delete permission, otherwise the DELETE calls return 401/403 and
# are reported as warnings (a failed cleanup never fails a successful push).
# ---------------------------------------------------------------------------
HUB_API="https://hub.docker.com/v2"
HUB_TOKEN=""

hub_login() {
  HUB_TOKEN=$(
    jq -nc --arg u "${DOCKERHUB_USER}" --arg p "${DOCKERHUB_PASS}" '{username:$u,password:$p}' |
      curl -sf -H "Content-Type: application/json" -d @- "${HUB_API}/users/login/" |
      jq -r '.token // empty'
  )
  [ -n "${HUB_TOKEN}" ]
}

# Every tag of a repository, newest first, as "<last_updated>\t<name>".
hub_tags() {
  local url="${HUB_API}/repositories/${DOCKER_REPO}/$1/tags?page_size=100" resp
  while [ -n "${url}" ]; do
    resp=$(curl -sf -H "Authorization: JWT ${HUB_TOKEN}" "${url}") || return 1
    jq -r '.results[] | [.last_updated, .name] | @tsv' <<<"${resp}"
    url=$(jq -r '.next // empty' <<<"${resp}")
  done | sort -r
}

prune_image() {
  local img="$1" line tag deleted=0
  local -a stale=()

  # ISO-8601 sorts lexicographically, so "sort -r" above already ordered the
  # tags newest first; keep the first ${KEEP}, drop whatever comes after.
  while IFS= read -r line; do
    tag="${line#*$'\t'}"
    [[ "${PROTECT}" == *" ${tag} "* ]] && continue
    stale+=("${tag}")
  done < <(hub_tags "${img}" | grep -E "$(printf '\tsha-[0-9a-f]{7,40}$')" | tail -n "+$((KEEP + 1))")

  for tag in ${stale[@]+"${stale[@]}"}; do
    if curl -sf -X DELETE -H "Authorization: JWT ${HUB_TOKEN}" \
      "${HUB_API}/repositories/${DOCKER_REPO}/${img}/tags/${tag}/" >/dev/null; then
      echo "    deleted ${DOCKER_REPO}/${img}:${tag}"
      deleted=$((deleted + 1))
    else
      echo "    WARNING: could not delete ${DOCKER_REPO}/${img}:${tag}"
    fi
  done

  echo "==> Retention for ${img}: kept ${KEEP} newest 'sha-<hex>' tag(s), deleted ${deleted}"
}

if [ "${KEEP}" -gt 0 ]; then
  if hub_login; then
    echo "==> Logged in to the DockerHub API, retention enabled"
  else
    echo "==> WARNING: DockerHub API login failed, skipping retention (images are still published)"
    KEEP=0
  fi
fi

# Private registry prefix
SRC_PREFIX="${CI_REGISTRY_DOMAIN}/demeter/edc-connector"

for IMG in "${IMAGES[@]}"; do
  SRC_IMAGE="${SRC_PREFIX}/${IMG}:${SRC_TAG}"
  if ! docker pull "${SRC_IMAGE}"; then
    echo "=================================================================="
    echo " PUBLISHING BLOCKED: ${SRC_IMAGE} is not in Harbor."
    echo " The image is built on develop; tag a commit that has been built."
    echo "=================================================================="
    exit 1
  fi

  for TAG in "${TAGS[@]}"; do
    DST_IMAGE="${DOCKER_REPO}/${IMG}:${TAG}"
    echo "==> Tagging ${SRC_IMAGE} as ${DST_IMAGE}"
    docker tag "${SRC_IMAGE}" "${DST_IMAGE}"
    echo "==> Pushing ${DST_IMAGE} to DockerHub..."
    docker push "${DST_IMAGE}"
  done

  # Prune only after this image published successfully, so a failed push never
  # deletes the older builds it was supposed to replace.
  [ "${KEEP}" -gt 0 ] && prune_image "${IMG}"
done

echo "All sent to DockerHub."
