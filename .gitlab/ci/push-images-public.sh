#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Publishes this commit's images from Harbor to public DockerHub
# (https://hub.docker.com/u/psncedcmvds). One image set serves every project.
#
#   RELEASE_VERSION=vX.Y.Z   release: vX.Y.Z on DockerHub and Harbor, plus latest on
#                            DockerHub when RELEASE_LATEST=true
#   RELEASE_VERSION unset    manual publish: sha-<short-sha> only, then retention
#
# The image built and tested on the branch is promoted as is; a missing image
# fails the job instead of publishing a different build. Copies go registry to
# registry (skopeo), so every registry holds Harbor's digest.
#
# A release runs after the Release job has created the tag, and only for that
# tag's commit. vX.Y.Z is never overwritten with another image; a retry with the
# same one changes nothing and completes what a failed run left out.
#
# Inputs:
#   RELEASE_VERSION          set by the release pipeline, see .gitlab/ci/plan-release.py
#   RELEASE_LATEST           set with RELEASE_VERSION: true on develop, false on a
#                            release/X.Y.x line; ignored when a newer release exists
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

VERSION="${RELEASE_VERSION:-}"
LATEST="${RELEASE_LATEST:-}"
SHORT_SHA="${CI_COMMIT_SHORT_SHA:-$(git rev-parse --short HEAD)}"
KEEP="${PUBLIC_IMAGE_KEEP:-5}"
PROTECT=" ${PUBLIC_IMAGE_PROTECT:-} "

case "${KEEP}" in
  ''|*[!0-9]*)
    echo " PUBLISHING BLOCKED: PUBLIC_IMAGE_KEEP must be a non-negative integer."
    exit 1
    ;;
esac

block() {
  echo "=================================================================="
  echo " PUBLISHING BLOCKED: $*"
  echo "=================================================================="
  exit 1
}

# shellcheck source=release-common.sh
. "$(dirname "$0")/release-common.sh"
[ -z "${VERSION}" ] || check_release_tag

# Images to push
read -r -a IMAGES <<<"${PUBLIC_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider}"
read -r -a HARBOR_ONLY_IMAGES <<<"${HARBOR_ONLY_IMAGES:-identity-provider-ishare}"

if [ -n "${VERSION}" ]; then
  TAGS=("${VERSION}")
  [ "${LATEST}" != "true" ] || TAGS+=("latest")
else
  TAGS=("sha-${SHORT_SHA}")
fi

echo "=================================================================="
echo " Release : ${VERSION:-<none>}"
echo " Source  : ${SRC_TAG}"
echo " Tags    : ${TAGS[*]}"
echo " Images  : ${IMAGES[*]}"
[ -n "${VERSION}" ] || echo " Keep    : ${KEEP} sha tag(s) per image"
echo "=================================================================="

skopeo_auth_file
echo "${HARBOR_PASSWORD}" | skopeo login --password-stdin -u "${HARBOR_USERNAME}" "${HARBOR_URL#*://}"
echo "${DOCKERHUB_PASS}" | skopeo login --password-stdin -u "${DOCKERHUB_USER}" docker.io

# ---------------------------------------------------------------------------
# Retention. DockerHub does not delete tags through the registry API, so this goes through the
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

  # ISO-8601 sorts lexicographically. Keep the first ${KEEP}, drop whatever comes after.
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

if [ -n "${VERSION}" ]; then
  KEEP=0
fi

if [ "${KEEP}" -gt 0 ]; then
  if hub_login; then
    echo "==> Logged in to the DockerHub API, retention enabled"
  else
    echo "==> WARNING: DockerHub API login failed, skipping retention (images are still published)"
    KEEP=0
  fi
fi

SRC_PREFIX="${CI_REGISTRY_DOMAIN}/demeter/edc-connector"
HUB="docker.io/${DOCKER_REPO}"

# Every source and every release destination is checked before the first copy, so a refusal
# leaves DockerHub and Harbor unchanged.
SOURCES=("${IMAGES[@]}")
[ -z "${VERSION}" ] || SOURCES+=(${HARBOR_ONLY_IMAGES[@]+"${HARBOR_ONLY_IMAGES[@]}"})
declare -A SRC_DIGEST
for IMG in "${SOURCES[@]}"; do
  src="${SRC_PREFIX}/${IMG}:${SRC_TAG}"
  SRC_DIGEST[$IMG]="$(digest "${src}")"
  [ "${SRC_DIGEST[$IMG]}" != "${EMPTY_DIGEST}" ] ||
    block "${src} is not in Harbor. Build and upload this commit first (Upload images)."
  [ -z "${VERSION}" ] || check_free_or_same "${SRC_PREFIX}/${IMG}:${VERSION}" "${SRC_DIGEST[$IMG]}"
done
if [ -n "${VERSION}" ]; then
  for IMG in "${IMAGES[@]}"; do
    check_free_or_same "${HUB}/${IMG}:${VERSION}" "${SRC_DIGEST[$IMG]}"
  done
fi

for IMG in "${IMAGES[@]}"; do
  src="${SRC_PREFIX}/${IMG}:${SRC_TAG}"
  if [ -n "${VERSION}" ]; then
    copy_once "${src}" "${HUB}/${IMG}:${VERSION}" "${SRC_DIGEST[$IMG]}"
    copy_once "${src}" "${SRC_PREFIX}/${IMG}:${VERSION}" "${SRC_DIGEST[$IMG]}"
  else
    echo "==> Copying ${HUB}/${IMG}:sha-${SHORT_SHA}..."
    copy "${src}" "${HUB}/${IMG}:sha-${SHORT_SHA}"
  fi

  # Prune only after this image published successfully, so a failed push never
  # deletes the older builds it was supposed to replace.
  if [ "${KEEP}" -gt 0 ]; then
    prune_image "${IMG}"
  fi
done

# Runs only on the SAGE shared node, which pulls from Harbor; never published to DockerHub.
if [ -n "${VERSION}" ]; then
  for IMG in ${HARBOR_ONLY_IMAGES[@]+"${HARBOR_ONLY_IMAGES[@]}"}; do
    copy_once "${SRC_PREFIX}/${IMG}:${SRC_TAG}" "${SRC_PREFIX}/${IMG}:${VERSION}" "${SRC_DIGEST[$IMG]}"
  done
fi

# latest moves only after every version tag is up, so a failed copy leaves it on the
# previous complete set.
if [ "${LATEST}" = true ]; then
  for IMG in "${IMAGES[@]}"; do
    copy_once "${HUB}/${IMG}:${VERSION}" "${HUB}/${IMG}:latest" "${SRC_DIGEST[$IMG]}"
  done
fi

echo "All sent to DockerHub."
