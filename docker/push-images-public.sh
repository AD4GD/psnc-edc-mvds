#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Publish images to public DockerHub (https://hub.docker.com/u/psncedcmvds)
#
# This script is intentionally branch-agnostic: everything that differs between
# branches comes in as CI variables, so the file merges cleanly between
# develop / CEADS-related / DEM-579_PR-extension and any future variant.
#
# Input variables (set by the "Publish images to public DockerHub" job in
# .gitlab-ci.yml):
#
#   PUBLIC_IMAGE_VARIANT     required, e.g. main | ceads | sage
#                            every published tag is prefixed with it, so two
#                            branches can never overwrite each other's images
#   PUBLIC_IMAGE_UNPREFIXED  optional, "true" only for the mainline variant -
#                            additionally publishes the bare :latest (and the
#                            bare :<git-tag> on tag pipelines) for backwards
#                            compatibility with the deployment instructions
#   PUBLIC_IMAGES            optional, space separated override of the image
#                            list below (useful when a variant ships a subset)
#   PUBLIC_IMAGE_KEEP        optional, default 5 - how many <variant>-<sha> tags
#                            to keep per image PER VARIANT; 0 disables pruning
#   PUBLIC_IMAGE_PROTECT     optional, space separated tags that are never
#                            pruned (e.g. a sha tag a production deployment
#                            is currently pinned to)
#
# Resulting tag scheme, per image:
#
#   <variant>-latest         moving pointer to the newest build of the variant
#   <variant>-<short-sha>    immutable, always published, use it to pin
#   <variant>-<git-tag>      only on tag pipelines
#   latest / <git-tag>       only when PUBLIC_IMAGE_UNPREFIXED=true (mainline)
#
# Note: DockerHub tags cannot contain "/" and repository names are exactly
# <namespace>/<repo>, so "sage/connector" is not an option - the "<variant>-"
# tag prefix is what keeps the variants apart.
#
# Retention: pruning counts tags PER VARIANT, so a busy variant can never push
# a quiet variant's tags out of the retention window. It only ever considers
# tags matching ^<variant>-<hex sha>$ - moving tags (<variant>-latest, latest)
# and release tags (<variant>-v1.2.3, v1.2.3) are never touched.
# ---------------------------------------------------------------------------

DOCKER_REPO="psncedcmvds" # username on DockerHub

: "${PUBLIC_IMAGE_VARIANT:?PUBLIC_IMAGE_VARIANT is not set - refusing to push untagged images}"
: "${CI_IMAGE_TAG:?CI_IMAGE_TAG is not set}"
: "${CI_REGISTRY_DOMAIN:?CI_REGISTRY_DOMAIN is not set}"

VARIANT="${PUBLIC_IMAGE_VARIANT}"
UNPREFIXED="${PUBLIC_IMAGE_UNPREFIXED:-false}"
SHORT_SHA="${CI_COMMIT_SHORT_SHA:-$(git rev-parse --short HEAD)}"
GIT_TAG="${CI_COMMIT_TAG:-}"
KEEP="${PUBLIC_IMAGE_KEEP:-5}"
PROTECT=" ${PUBLIC_IMAGE_PROTECT:-} "

# Images to push
read -r -a IMAGES <<<"${PUBLIC_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider}"

# Tags every image gets published under
TAGS=("${VARIANT}-latest" "${VARIANT}-${SHORT_SHA}")
[ -n "${GIT_TAG}" ] && TAGS+=("${VARIANT}-${GIT_TAG}")

if [ "${UNPREFIXED}" = "true" ]; then
  TAGS+=("latest")
  [ -n "${GIT_TAG}" ] && TAGS+=("${GIT_TAG}")
fi

echo "=================================================================="
echo " Variant : ${VARIANT}"
echo " Branch  : ${CI_COMMIT_REF_NAME:-unknown}"
echo " Source  : ${CI_IMAGE_TAG}"
echo " Tags    : ${TAGS[*]}"
echo " Images  : ${IMAGES[*]}"
echo " Keep    : ${KEEP} sha tag(s) of variant '${VARIANT}' per image"
echo "=================================================================="

# DockerHub login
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
  local img="$1" url="${HUB_API}/repositories/${DOCKER_REPO}/$1/tags?page_size=100" resp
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
  done < <(hub_tags "${img}" | grep -E "$(printf '\t%s-[0-9a-f]{7,40}$' "${VARIANT}")" | tail -n "+$((KEEP + 1))")

  for tag in ${stale[@]+"${stale[@]}"}; do
    if curl -sf -X DELETE -H "Authorization: JWT ${HUB_TOKEN}" \
      "${HUB_API}/repositories/${DOCKER_REPO}/${img}/tags/${tag}/" >/dev/null; then
      echo "    deleted ${DOCKER_REPO}/${img}:${tag}"
      deleted=$((deleted + 1))
    else
      echo "    WARNING: could not delete ${DOCKER_REPO}/${img}:${tag}"
    fi
  done

  echo "==> Retention for ${img}: kept ${KEEP} newest '${VARIANT}-<sha>' tag(s), deleted ${deleted}"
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
  SRC_IMAGE="${SRC_PREFIX}/${IMG}:${CI_IMAGE_TAG}"

  # This job is manual, so it can run long after the build job and the local
  # image cache may already be gone - pull first, fall back to the local copy.
  if ! docker pull "${SRC_IMAGE}"; then
    echo "==> Pull failed, trying the local image cache for ${SRC_IMAGE}"
    docker image inspect "${SRC_IMAGE}" >/dev/null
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
