#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Copies the build SAGE production runs from Harbor to the EGI registry, where
# IM (Infrastructure Manager) deploys SAGE from. IM pulls `latest`.
#
#   <harbor>/demeter/edc-connector/<img>:commit-<sha>
#     -> <EGI_REGISTRY>/psnc-<img>:<UTC %Y-%m-%d_%H%M%S> and :latest
#
# Inputs:
#   SAGE_PRODUCTION_DEPLOYED  "true", left by a successful "Deploy to sage-bst2-dcp"
#   EGI_REGISTRY_USER         robot account of the EGI project (protected, masked)
#   EGI_REGISTRY_PASSWORD
#   EGI_REGISTRY              optional, default registry.egi.eu/sage.greendealdata.eu
#   EGI_IMAGES                optional, space separated override of the image list
# ---------------------------------------------------------------------------

EGI_REGISTRY="${EGI_REGISTRY:-registry.egi.eu/sage.greendealdata.eu}"
EGI_HOST="${EGI_REGISTRY%%/*}"
EGI_PREFIX="psnc-"

: "${CI_REGISTRY_DOMAIN:?CI_REGISTRY_DOMAIN is not set}"
: "${CI_COMMIT_SHA:?CI_COMMIT_SHA is not set}"
: "${EGI_REGISTRY_USER:?EGI_REGISTRY_USER is not set}"
: "${EGI_REGISTRY_PASSWORD:?EGI_REGISTRY_PASSWORD is not set}"

SRC_PREFIX="${CI_REGISTRY_DOMAIN}/demeter/edc-connector"
SRC_TAG="commit-${CI_COMMIT_SHA}"
read -r -a IMAGES <<<"${EGI_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider}"

block() {
  echo "=================================================================="
  echo " PUSH TO EGI BLOCKED: $*"
  echo "=================================================================="
  exit 1
}

[ "${SAGE_PRODUCTION_DEPLOYED:-}" = "true" ] ||
  block "\"Deploy to sage-bst2-dcp\" did not succeed, so SAGE production does not run this build."

STAMP="$(date -u +%Y-%m-%d_%H%M%S)"

echo "=================================================================="
echo " Source  : ${SRC_PREFIX}/<image>:${SRC_TAG}"
echo " Target  : ${EGI_REGISTRY}/${EGI_PREFIX}<image>"
echo " Tags    : ${STAMP} latest"
echo " Images  : ${IMAGES[*]}"
echo "=================================================================="

# The runner's DOCKER_AUTH_CONFIG takes precedence over `docker login` and its
# credentials cannot pull from the demeter project.
unset DOCKER_AUTH_CONFIG
echo "${HARBOR_PASSWORD}" | docker login "${HARBOR_URL}" -u "${HARBOR_USERNAME}" --password-stdin
echo "${EGI_REGISTRY_PASSWORD}" | docker login "${EGI_HOST}" -u "${EGI_REGISTRY_USER}" --password-stdin

# Every destination is tagged before the first push: the runner's Docker daemon is
# shared, and another job can remove a source image while a slow push is running.
for IMG in "${IMAGES[@]}"; do
  SRC_IMAGE="${SRC_PREFIX}/${IMG}:${SRC_TAG}"
  docker pull "${SRC_IMAGE}" || block "${SRC_IMAGE} is not in Harbor."
  for TAG in "${STAMP}" latest; do
    docker tag "${SRC_IMAGE}" "${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:${TAG}"
  done
done

for IMG in "${IMAGES[@]}"; do
  echo "==> Pushing ${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:${STAMP}..."
  docker push "${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:${STAMP}"
done

# latest moves only after every image is up, so a failed push leaves IM on the
# previous complete set.
for IMG in "${IMAGES[@]}"; do
  echo "==> Pushing ${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:latest..."
  docker push "${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:latest"
done

echo "All sent to EGI as ${STAMP} and latest."
