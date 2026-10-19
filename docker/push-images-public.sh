#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Publish images to public DockerHub (https://hub.docker.com/u/psncedcmvds)
#
# This script is intentionally branch-agnostic: everything that differs between
# branches comes in as CI variables, so the file merges cleanly between
# develop / CEADS-related / DEM-579_PR-extension and any future variant.
#
# No branch name appears anywhere in this script or in .gitlab-ci.yml. The
# branch -> variant mapping lives in ONE GitLab CI/CD project variable, so it
# applies to every branch and every pipeline at once and never has to be merged
# between branches.
#
# Input variables (project CI/CD variables, or typed into the "Run job" form of
# the manual "Publish images to public DockerHub" job):
#
#   PUBLIC_IMAGE_VARIANT_MAP   semicolon separated <ref>=<variant> pairs, e.g.
#                              "develop=main;master=main;@tag=main;
#                               CEADS-related=ceads;DEM-579_PR-extension=sage"
#                              Looked up by branch name; the literal key "@tag"
#                              matches tag pipelines (which have no branch).
#                              Git forbids spaces in ref names and CI/CD variables
#                              cannot contain spaces, so semicolon is used.
#   PUBLIC_IMAGE_VARIANT       optional explicit override, wins over the map.
#                              Type it into the manual job to publish from a
#                              branch that is not mapped (use a fresh variant
#                              name - it gets its own tag namespace and its own
#                              retention window, so it cannot disturb others).
#   PUBLIC_IMAGE_UNPREFIXED_VARIANT
#                              optional, the ONE variant that additionally owns
#                              the bare :latest (and bare :<git-tag> on tag
#                              pipelines), for backwards compatibility with the
#                              deployment instructions. Set it to "main".
#                              The bare tags are only written when the variant
#                              was resolved FROM THE MAP - typing
#                              PUBLIC_IMAGE_VARIANT=main by hand on a feature
#                              branch can never move the bare :latest.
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
#   latest / <git-tag>       only for PUBLIC_IMAGE_UNPREFIXED_VARIANT (mainline)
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

: "${CI_REGISTRY_DOMAIN:?CI_REGISTRY_DOMAIN is not set}"
: "${CI_COMMIT_SHA:?CI_COMMIT_SHA is not set}"

# The tag `make push` gives every image of this commit. CI_IMAGE_TAG is
# "local-build", which is never pushed and on a shared runner may hold another
# branch's build.
SRC_TAG="commit-${CI_COMMIT_SHA}"

GIT_TAG="${CI_COMMIT_TAG:-}"

# Tag pipelines have no branch, so they are looked up under the literal "@tag".
MAP_KEY="${CI_COMMIT_BRANCH:-}"
[ -z "${MAP_KEY}" ] && [ -n "${GIT_TAG}" ] && MAP_KEY="@tag"

map_lookup() {
  local pair
  IFS=';' read -ra pairs <<< "${PUBLIC_IMAGE_VARIANT_MAP:-}"
  for pair in "${pairs[@]}"; do
    case "${pair}" in
      "$1="*)
        printf '%s' "${pair#*=}"
        return 0
        ;;
    esac
  done
  return 1
}

# An explicitly supplied variant wins; otherwise resolve the ref through the map.
# Tracking WHERE the variant came from is what keeps the bare :latest safe below.
if [ -n "${PUBLIC_IMAGE_VARIANT:-}" ]; then
  VARIANT="${PUBLIC_IMAGE_VARIANT}"
  VARIANT_SOURCE="explicit override"
elif VARIANT="$(map_lookup "${MAP_KEY}")"; then
  VARIANT_SOURCE="PUBLIC_IMAGE_VARIANT_MAP[${MAP_KEY}]"
else
  echo "=================================================================="
  echo " PUBLISHING BLOCKED"
  echo "------------------------------------------------------------------"
  echo " Cannot determine which image variant to publish for '${MAP_KEY:-unknown ref}'."
  echo ""
  echo " Either add the ref to the PUBLIC_IMAGE_VARIANT_MAP project variable"
  echo " (Settings > CI/CD > Variables), e.g. append:"
  echo "     ${MAP_KEY:-<branch>}=<variant>"
  echo ""
  echo " or re-run this manual job with PUBLIC_IMAGE_VARIANT set to a variant"
  echo " name for a one-off publish. Pick a NEW name (e.g. the issue key) so it"
  echo " gets its own tag namespace and cannot overwrite another branch."
  echo ""
  echo " Current map: ${PUBLIC_IMAGE_VARIANT_MAP:-<empty>}"
  echo "=================================================================="
  exit 1
fi

# The bare :latest / :<git-tag> belong to exactly one variant, and only when that
# variant was resolved from the map - so a hand-typed variant never moves them.
UNPREFIXED=false
if [ -n "${PUBLIC_IMAGE_UNPREFIXED_VARIANT:-}" ] &&
  [ "${VARIANT}" = "${PUBLIC_IMAGE_UNPREFIXED_VARIANT}" ] &&
  [ "${VARIANT_SOURCE}" != "explicit override" ]; then
  UNPREFIXED=true
fi

SHORT_SHA="${CI_COMMIT_SHORT_SHA:-$(git rev-parse --short HEAD)}"
KEEP="${PUBLIC_IMAGE_KEEP:-5}"
PROTECT=" ${PUBLIC_IMAGE_PROTECT:-} "

# Images to push
read -r -a IMAGES <<<"${PUBLIC_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider identity-provider-ishare}"

# Tags every image gets published under
TAGS=("${VARIANT}-latest" "${VARIANT}-${SHORT_SHA}")
[ -n "${GIT_TAG}" ] && TAGS+=("${VARIANT}-${GIT_TAG}")

if [ "${UNPREFIXED}" = "true" ]; then
  TAGS+=("latest")
  [ -n "${GIT_TAG}" ] && TAGS+=("${GIT_TAG}")
fi

echo "=================================================================="
echo " Variant : ${VARIANT}   (from ${VARIANT_SOURCE})"
echo " Branch  : ${CI_COMMIT_REF_NAME:-unknown}"
echo " Unprefixed :latest : ${UNPREFIXED}"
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
