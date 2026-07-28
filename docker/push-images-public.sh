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
#
# Resulting tag scheme, per image:
#
#   <variant>-latest         moving pointer to the newest build of the variant
#   <variant>-<short-sha>    immutable, always published, use it to pin
#   <variant>-<git-tag>      only on tag pipelines
#   latest / <git-tag>       only when PUBLIC_IMAGE_UNPREFIXED=true (mainline)
# ---------------------------------------------------------------------------

DOCKER_REPO="psncedcmvds" # username on DockerHub

: "${PUBLIC_IMAGE_VARIANT:?PUBLIC_IMAGE_VARIANT is not set - refusing to push untagged images}"
: "${CI_IMAGE_TAG:?CI_IMAGE_TAG is not set}"
: "${CI_REGISTRY_DOMAIN:?CI_REGISTRY_DOMAIN is not set}"

VARIANT="${PUBLIC_IMAGE_VARIANT}"
UNPREFIXED="${PUBLIC_IMAGE_UNPREFIXED:-false}"
SHORT_SHA="${CI_COMMIT_SHORT_SHA:-$(git rev-parse --short HEAD)}"
GIT_TAG="${CI_COMMIT_TAG:-}"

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
echo "=================================================================="

# DockerHub login
echo "${DOCKERHUB_PASS}" | docker login -u "${DOCKERHUB_USER}" --password-stdin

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
done

echo "All sent to DockerHub."
