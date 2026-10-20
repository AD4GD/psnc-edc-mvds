#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Publish images to public DockerHub (https://hub.docker.com/u/psncedcmvds)
#
# develop serves every project now, so the tag an image is published under is
# chosen when the job is run, not derived from the branch:
#
#   <tag>-latest         moving pointer to the newest build of that project
#   <tag>-<short-sha>    immutable, always published, use it to pin
#   <tag>-<git-tag>      only on tag pipelines
#   <tag>-<extra-tag>    optional, from PUBLIC_IMAGE_EXTRA_TAG
#   latest / <git-tag>   only when PUBLIC_IMAGE_MOVE_LATEST=true
#
# The bare tags are what the deployment instructions and the k8s vars still
# reference, so they move only on request - never as a side effect of picking a
# tag that happens to be spelled "main".
#
# Input variables (CI/CD variables, or the job inputs of the manual
# "Publish images to public DockerHub" job in .gitlab-ci.yml):
#
#   PUBLIC_IMAGE_VARIANT       tag prefix to publish: main, ceads or sage.
#                              Required - an empty tag is refused.
#   PUBLIC_IMAGE_CUSTOM_VARIANT
#                              optional free-form override, wins over
#                              PUBLIC_IMAGE_VARIANT. For a one-off publish under
#                              a tag that is not in the list (e.g. an issue key);
#                              it gets its own tag namespace and retention window.
#   PUBLIC_IMAGE_MOVE_LATEST   optional "true" - also move the bare :latest and,
#                              on tag pipelines, the bare :<git-tag>.
#   PUBLIC_IMAGE_EXTRA_TAG     optional additional "<variant>-<extra>" tag, e.g.
#                              a release version.
#   PUBLIC_IMAGES              optional, space separated override of the image
#                              list below (useful when a variant ships a subset)
#   PUBLIC_IMAGE_KEEP          optional, default 5 - how many <variant>-<sha>
#                              tags to keep per image PER VARIANT; 0 disables
#   PUBLIC_IMAGE_PROTECT       optional, space separated tags that are never
#                              pruned (e.g. a sha tag a production deployment
#                              is currently pinned to)
#
# Note: DockerHub tags cannot contain "/" and repository names are exactly
# <namespace>/<repo>, so "sage/connector" is not an option - the "<variant>-"
# tag prefix is what keeps the projects apart.
#
# Retention: pruning counts tags PER VARIANT, so a busy project can never push
# a quiet project's tags out of the retention window. It only ever considers
# tags matching ^<variant>-<hex sha>$ - moving tags (<variant>-latest, latest),
# extra tags and release tags (<variant>-v1.2.3, v1.2.3) are never touched.
# ---------------------------------------------------------------------------

DOCKER_REPO="psncedcmvds" # username on DockerHub

: "${CI_REGISTRY_DOMAIN:?CI_REGISTRY_DOMAIN is not set}"
: "${CI_COMMIT_SHA:?CI_COMMIT_SHA is not set}"

# The tag `make push` gives every image of this commit. CI_IMAGE_TAG is
# "local-build", which is never pushed and on a shared runner may hold another
# branch's build.
SRC_TAG="commit-${CI_COMMIT_SHA}"

GIT_TAG="${CI_COMMIT_TAG:-}"

# A free-form value wins over the selection; an empty result is refused so a
# publish always has a destination.
if [ -n "${PUBLIC_IMAGE_CUSTOM_VARIANT:-}" ]; then
  VARIANT="${PUBLIC_IMAGE_CUSTOM_VARIANT}"
  VARIANT_SOURCE="PUBLIC_IMAGE_CUSTOM_VARIANT"
elif [ -n "${PUBLIC_IMAGE_VARIANT:-}" ]; then
  VARIANT="${PUBLIC_IMAGE_VARIANT}"
  VARIANT_SOURCE="PUBLIC_IMAGE_VARIANT"
else
  echo "=================================================================="
  echo " PUBLISHING BLOCKED"
  echo "------------------------------------------------------------------"
  echo " No image tag selected."
  echo ""
  echo " Pick a tag in the job inputs (main, ceads, sage), or set"
  echo " PUBLIC_IMAGE_VARIANT, or type a one-off tag in"
  echo " PUBLIC_IMAGE_CUSTOM_VARIANT."
  echo "=================================================================="
  exit 1
fi

# Docker tag charset; also keeps the value safe in the retention regex below.
if ! printf '%s' "${VARIANT}" | grep -Eq '^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$'; then
  echo "=================================================================="
  echo " PUBLISHING BLOCKED"
  echo "------------------------------------------------------------------"
  echo " '${VARIANT}' is not a valid Docker tag."
  echo " Use letters, digits, '_', '.', '-' (max 128 characters)."
  echo "=================================================================="
  exit 1
fi

EXTRA_TAG="${PUBLIC_IMAGE_EXTRA_TAG:-}"
if [ -n "${EXTRA_TAG}" ] &&
  ! printf '%s' "${EXTRA_TAG}" | grep -Eq '^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$'; then
  echo " PUBLISHING BLOCKED: '${EXTRA_TAG}' is not a valid Docker tag."
  exit 1
fi

MOVE_LATEST=false
[ "${PUBLIC_IMAGE_MOVE_LATEST:-false}" = "true" ] && MOVE_LATEST=true

SHORT_SHA="${CI_COMMIT_SHORT_SHA:-$(git rev-parse --short HEAD)}"
KEEP="${PUBLIC_IMAGE_KEEP:-5}"
PROTECT=" ${PUBLIC_IMAGE_PROTECT:-} "

# Images to push
read -r -a IMAGES <<<"${PUBLIC_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider identity-provider-ishare}"

# Tags every image gets published under
TAGS=("${VARIANT}-latest" "${VARIANT}-${SHORT_SHA}")
[ -n "${GIT_TAG}" ] && TAGS+=("${VARIANT}-${GIT_TAG}")
[ -n "${EXTRA_TAG}" ] && TAGS+=("${VARIANT}-${EXTRA_TAG}")

if [ "${MOVE_LATEST}" = "true" ]; then
  TAGS+=("latest")
  [ -n "${GIT_TAG}" ] && TAGS+=("${GIT_TAG}")
fi

# extra_tag may repeat latest/sha; push each tag once.
declare -A seen=()
UNIQUE=()
for TAG in "${TAGS[@]}"; do
  [ -n "${seen[${TAG}]:-}" ] && continue
  seen["${TAG}"]=1
  UNIQUE+=("${TAG}")
done
TAGS=("${UNIQUE[@]}")

echo "=================================================================="
echo " Variant : ${VARIANT}   (from ${VARIANT_SOURCE})"
echo " Branch  : ${CI_COMMIT_REF_NAME:-unknown}"
echo " Move bare tags : ${MOVE_LATEST}"
echo " Source  : ${SRC_TAG}"
echo " Tags    : ${TAGS[*]}"
echo " Images  : ${IMAGES[*]}"
echo " Keep    : ${KEEP} sha tag(s) of variant '${VARIANT}' per image"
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
  local variant_re

  variant_re="$(printf '%s' "${VARIANT}" | sed 's/[][\.^$*+?(){}|]/\\&/g')"

  # ISO-8601 sorts lexicographically, so "sort -r" above already ordered the
  # tags newest first; keep the first ${KEEP}, drop whatever comes after.
  while IFS= read -r line; do
    tag="${line#*$'\t'}"
    [[ "${PROTECT}" == *" ${tag} "* ]] && continue
    stale+=("${tag}")
  done < <(hub_tags "${img}" | grep -E "$(printf '\t%s-[0-9a-f]{7,40}$' "${variant_re}")" | tail -n "+$((KEEP + 1))")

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
  SRC_IMAGE="${SRC_PREFIX}/${IMG}:${SRC_TAG}"
  docker pull "${SRC_IMAGE}"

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
