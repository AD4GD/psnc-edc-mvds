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
# fails the job instead of publishing a different build.
#
# Inputs:
#   RELEASE_VERSION          set by the release pipeline, see .gitlab/ci/plan-release.py
#   RELEASE_LATEST           set with RELEASE_VERSION: true on develop, false on a
#                            release/X.Y.x line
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

# Release versions are immutable and `latest` only moves forward. A develop release
# must be newer than every release; a line release only newer than the rest of its
# line. The pipeline computes the version from the tags, so these fail only when two
# release pipelines raced. Fail closed on a shallow clone: the checks need every tag.
check_release_version() {
  printf '%s' "${VERSION}" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$' ||
    block "RELEASE_VERSION '${VERSION}' is not vMAJOR.MINOR.PATCH."
  case "${LATEST}" in
    true|false) ;;
    *) block "RELEASE_LATEST must be true or false with RELEASE_VERSION, got '${LATEST}'." ;;
  esac
  [ ! -f "$(git rev-parse --git-dir)/shallow" ] || block "shallow clone; the job needs GIT_DEPTH=0."
  git fetch --tags origin >/dev/null 2>&1 || block "cannot fetch tags from origin."
  git rev-parse -q --verify "refs/tags/${VERSION}" >/dev/null && block "tag ${VERSION} already exists."
  local pattern='^v[0-9]+\.[0-9]+\.[0-9]+$' newest
  if [ "${LATEST}" = "false" ]; then
    local line="${VERSION%.*}"
    pattern="^${line//./\\.}\.[0-9]+$"
  fi
  newest="$(git tag --list 'v*' --sort=-v:refname | grep -E "${pattern}" | head -1)" || newest=""
  if [ -n "${newest}" ] && [ "$(printf '%s\n%s\n' "${newest}" "${VERSION}" | sort -V | tail -1)" != "${VERSION}" ]; then
    block "${VERSION} is older than ${newest}, the newest release it must follow."
  fi
}

[ -z "${VERSION}" ] || check_release_version

# Images to push
read -r -a IMAGES <<<"${PUBLIC_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider}"
# Runs only on the SAGE shared node, which pulls from Harbor; never published to DockerHub.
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

# Private registry prefix
SRC_PREFIX="${CI_REGISTRY_DOMAIN}/demeter/edc-connector"

for IMG in "${IMAGES[@]}"; do
  SRC_IMAGE="${SRC_PREFIX}/${IMG}:${SRC_TAG}"
  docker pull "${SRC_IMAGE}" || block "${SRC_IMAGE} is not in Harbor. Build and upload this commit first (Upload images)."

  # Every destination is tagged before the first push. The runner's Docker daemon is shared, so
  # another job can remove ${SRC_IMAGE} while a slow push is running; these names are ours alone.
  DESTINATIONS=()
  for TAG in "${TAGS[@]}"; do
    DESTINATIONS+=("${DOCKER_REPO}/${IMG}:${TAG}")
  done
  [ -z "${VERSION}" ] || DESTINATIONS+=("${SRC_PREFIX}/${IMG}:${VERSION}")

  for DST_IMAGE in "${DESTINATIONS[@]}"; do
    echo "==> Tagging ${SRC_IMAGE} as ${DST_IMAGE}"
    docker tag "${SRC_IMAGE}" "${DST_IMAGE}"
  done
  for DST_IMAGE in "${DESTINATIONS[@]}"; do
    echo "==> Pushing ${DST_IMAGE}..."
    docker push "${DST_IMAGE}"
  done

  # Prune only after this image published successfully, so a failed push never
  # deletes the older builds it was supposed to replace.
  if [ "${KEEP}" -gt 0 ]; then
    prune_image "${IMG}"
  fi
done

if [ -n "${VERSION}" ]; then
  for IMG in ${HARBOR_ONLY_IMAGES[@]+"${HARBOR_ONLY_IMAGES[@]}"}; do
    SRC_IMAGE="${SRC_PREFIX}/${IMG}:${SRC_TAG}"
    docker pull "${SRC_IMAGE}" || block "${SRC_IMAGE} is not in Harbor. Build and upload this commit first (Upload images)."
    echo "==> Pushing ${SRC_PREFIX}/${IMG}:${VERSION} to Harbor (not published to DockerHub)..."
    docker tag "${SRC_IMAGE}" "${SRC_PREFIX}/${IMG}:${VERSION}"
    docker push "${SRC_PREFIX}/${IMG}:${VERSION}"
  done
fi

echo "All sent to DockerHub."
