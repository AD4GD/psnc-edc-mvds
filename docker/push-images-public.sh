#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Publish images to public DockerHub (https://hub.docker.com/u/psncedcmvds)
#
# Several long-lived branches produce a different flavour of the same images.
# Every tag is prefixed with a "variant" so one branch can never overwrite
# another's images. NOTHING is inferred from the branch or the git tag: you pick
# the variant and type the version in the manual job's form (see the inputs
# block in .gitlab-ci.yml). If you did not pick it, it does not get published.
#
# Input variables - normally supplied by that form, but any of them can also be
# typed into the manual job's variable box or set as a project CI/CD variable:
#
#   PUBLIC_IMAGE_VARIANT     required, e.g. main | ceads | sage
#   PUBLIC_IMAGE_VERSION     optional, one or more SPACE SEPARATED versions.
#                            Several are useful when one build needs both a
#                            precise and a rolling name, e.g.
#                            "v0.10.1-dcp v0.10-dcp". Empty publishes only the
#                            immutable <variant>-<sha> tag.
#   PUBLIC_IMAGE_UNPREFIXED_VARIANT
#                            optional, the ONE variant that additionally owns
#                            the bare :latest / :<version> that the deployment
#                            instructions and the k8s vars reference. Set it to
#                            "main".
#   PUBLIC_IMAGE_PUBLISH_LATEST  default false - see "Moving tags" below.
#   PUBLIC_IMAGES            optional, space separated override of the image
#                            list (useful when a variant ships a subset)
#   PUBLIC_IMAGE_KEEP        optional, default 5 - how many <variant>-<sha>
#                            tags to keep per image PER VARIANT; 0 disables
#   PUBLIC_IMAGE_PROTECT     optional, space separated tags never pruned
#
# Resulting tags, per image:
#
#   <variant>-<short-sha>    immutable, always published, use it to pin
#   <variant>-<version>      one per version given
#   <variant>-latest         moving  - frozen, see below
#   <version>                only for PUBLIC_IMAGE_UNPREFIXED_VARIANT
#   latest                   only for PUBLIC_IMAGE_UNPREFIXED_VARIANT, moving
#
# Moving tags. :latest and <variant>-latest are what already running
# deployments pull, so republishing them ships an untested build to whoever
# restarts a pod next. They are FROZEN: whatever is on DockerHub today stays
# there. Re-enable with PUBLIC_IMAGE_PUBLISH_LATEST=true.
#
# DockerHub tags cannot contain "/" and repository names are exactly
# <namespace>/<repo>, so "sage/connector" is not an option - the "<variant>-"
# tag prefix is what keeps the variants apart.
#
# Retention counts tags PER VARIANT, so a busy variant can never push a quiet
# variant's tags out of the window. It only ever considers ^<variant>-<hex sha>$
# - moving tags and version tags are never touched.
# ---------------------------------------------------------------------------

DOCKER_REPO="psncedcmvds" # username on DockerHub

: "${CI_IMAGE_TAG:?CI_IMAGE_TAG is not set}"
: "${CI_REGISTRY_DOMAIN:?CI_REGISTRY_DOMAIN is not set}"

# The form's default. Refusing it is what keeps a blind click on the play button
# from publishing under a variant nobody chose.
if [ "${PUBLIC_IMAGE_VARIANT:-CHOOSE}" = "CHOOSE" ]; then
  echo "=================================================================="
  echo " PUBLISHING BLOCKED - no variant chosen"
  echo "------------------------------------------------------------------"
  echo " Select the JOB NAME (not the play button) and pick a variant in"
  echo " the form, then Run job."
  echo "=================================================================="
  exit 1
fi

VARIANT="${PUBLIC_IMAGE_VARIANT}"
read -r -a VERSIONS <<<"${PUBLIC_IMAGE_VERSION:-}"

# Everything here becomes a DockerHub tag component, so it has to be legal
# there - the form validates it, the variable box does not.
check_tag_component() {
  [[ "$2" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]*$ ]] && return 0
  echo "PUBLISHING BLOCKED: $1 '$2' is not a valid DockerHub tag component."
  echo "Allowed: letters, digits, '.', '_', '-'; must not start with '.' or '-'."
  exit 1
}

check_tag_component variant "${VARIANT}"
for version in ${VERSIONS[@]+"${VERSIONS[@]}"}; do
  check_tag_component version "${version}"
  case "${version}" in
    "${VARIANT}-"*)
      echo "PUBLISHING BLOCKED: drop the '${VARIANT}-' from version '${version}'."
      echo "The variant prefix is added for you - this would publish '${VARIANT}-${version}'."
      exit 1
      ;;
  esac
done

UNPREFIXED=false
[ "${VARIANT}" = "${PUBLIC_IMAGE_UNPREFIXED_VARIANT:-}" ] && UNPREFIXED=true

# A boolean job input arrives as interpolated text, so accept the spellings it
# could plausibly render as rather than silently staying frozen.
case "${PUBLIC_IMAGE_PUBLISH_LATEST:-false}" in
  [Tt]rue | 1 | [Yy]es) PUBLISH_LATEST=true ;;
  *) PUBLISH_LATEST=false ;;
esac

SHORT_SHA="${CI_COMMIT_SHORT_SHA:-$(git rev-parse --short HEAD)}"
KEEP="${PUBLIC_IMAGE_KEEP:-5}"
PROTECT=" ${PUBLIC_IMAGE_PROTECT:-} "

# Images to push
read -r -a IMAGES <<<"${PUBLIC_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider}"

# Tags every image gets published under
TAGS=("${VARIANT}-${SHORT_SHA}")

for version in ${VERSIONS[@]+"${VERSIONS[@]}"}; do
  TAGS+=("${VARIANT}-${version}")
  [ "${UNPREFIXED}" = "true" ] && TAGS+=("${version}")
done

if [ "${PUBLISH_LATEST}" = "true" ]; then
  TAGS+=("${VARIANT}-latest")
  [ "${UNPREFIXED}" = "true" ] && TAGS+=("latest")
fi

LATEST_NOTE=""
[ "${PUBLISH_LATEST}" = "true" ] || LATEST_NOTE="   (frozen - set PUBLIC_IMAGE_PUBLISH_LATEST=true to restore)"

echo "=================================================================="
echo " Variant : ${VARIANT}"
echo " Version : ${VERSIONS[*]:-<none, sha tag only>}"
echo " Ref     : ${CI_COMMIT_REF_NAME:-unknown}"
echo " Bare :latest / :<version> : ${UNPREFIXED}"
echo " Moving '-latest' tags     : ${PUBLISH_LATEST}${LATEST_NOTE}"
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
