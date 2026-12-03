#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Publishes a release from Harbor to the EGI registry, where IM (Infrastructure
# Manager) deploys SAGE from. A manual job of the release pipeline, next to the
# DockerHub publish and with the same checks, with the date (UTC, taken when the
# job runs) added to the tag:
#
#   <harbor>/demeter/edc-connector/<img>:commit-<sha>
#     -> <EGI_REGISTRY>/psnc-<img>:vX.Y.Z-YYYYMMDD, plus :latest when RELEASE_LATEST=true
#        and no newer release exists
#
# The copy goes registry to registry with the same digest. A retry reuses the
# vX.Y.Z-* tag already on EGI, so one version never gets two dates, and that tag
# is never overwritten with another image.
#
# Inputs:
#   RELEASE_VERSION           vX.Y.Z, set by the release pipeline (.gitlab/ci/plan-release.py)
#   RELEASE_LATEST            true on develop, false on a release/X.Y.x line
#   EGI_REGISTRY_USER         robot account of the EGI project (protected, masked)
#   EGI_REGISTRY_PASSWORD
#   EGI_REGISTRY              optional, default registry.egi.eu/sage.greendealdata.eu
#   EGI_IMAGES                optional, space separated override of the image list
# Needs skopeo.
# ---------------------------------------------------------------------------

EGI_REGISTRY="${EGI_REGISTRY:-registry.egi.eu/sage.greendealdata.eu}"
EGI_HOST="${EGI_REGISTRY%%/*}"
EGI_PREFIX="psnc-"

: "${CI_REGISTRY_DOMAIN:?CI_REGISTRY_DOMAIN is not set}"
: "${CI_COMMIT_SHA:?CI_COMMIT_SHA is not set}"
: "${EGI_REGISTRY_USER:?EGI_REGISTRY_USER is not set}"
: "${EGI_REGISTRY_PASSWORD:?EGI_REGISTRY_PASSWORD is not set}"

VERSION="${RELEASE_VERSION:-}"
LATEST="${RELEASE_LATEST:-}"
SRC_PREFIX="${CI_REGISTRY_DOMAIN}/demeter/edc-connector"
SRC_TAG="commit-${CI_COMMIT_SHA}"
read -r -a IMAGES <<<"${EGI_IMAGES:-connector identity-hub consumer-backend data-dashboard federated-catalog identity-provider}"

block() {
  echo "=================================================================="
  echo " PUSH TO EGI BLOCKED: $*"
  echo "=================================================================="
  exit 1
}

# shellcheck source=release-common.sh
. "$(dirname "$0")/release-common.sh"
check_release_tag

skopeo_auth_file
echo "${HARBOR_PASSWORD}" | skopeo login --password-stdin -u "${HARBOR_USERNAME}" "${HARBOR_URL#*://}"
echo "${EGI_REGISTRY_PASSWORD}" | skopeo login --password-stdin -u "${EGI_REGISTRY_USER}" "${EGI_HOST}"

# A retry on a later day keeps the date of the first run; IMAGES[0] is copied first.
DATED="$(skopeo list-tags "docker://${EGI_REGISTRY}/${EGI_PREFIX}${IMAGES[0]}" 2>/dev/null |
  grep -Eo "\"${VERSION//./\\.}-[0-9]{8}\"" | tr -d '"' | head -n1 || true)"
DATED="${DATED:-${VERSION}-$(date -u +%Y%m%d)}"

echo "=================================================================="
echo " Source  : ${SRC_PREFIX}/<image>:${SRC_TAG}"
echo " Target  : ${EGI_REGISTRY}/${EGI_PREFIX}<image>"
echo " Tags    : ${DATED}$([ "${LATEST}" = true ] && echo " latest")"
echo " Images  : ${IMAGES[*]}"
echo "=================================================================="

# Check every image before the first copy, so a refusal leaves EGI unchanged.
declare -A SRC_DIGEST
for IMG in "${IMAGES[@]}"; do
  src="${SRC_PREFIX}/${IMG}:${SRC_TAG}"
  SRC_DIGEST[$IMG]="$(digest "${src}")"
  [ "${SRC_DIGEST[$IMG]}" != "${EMPTY_DIGEST}" ] || block "${src} is not in Harbor. Build and upload this commit first (Upload images)."
  check_free_or_same "${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:${DATED}" "${SRC_DIGEST[$IMG]}"
done

for IMG in "${IMAGES[@]}"; do
  copy_once "${SRC_PREFIX}/${IMG}:${SRC_TAG}" "${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:${DATED}" "${SRC_DIGEST[$IMG]}"
done

# latest moves only after every dated tag is up, so a failed copy leaves IM on the
# previous complete set.
if [ "${LATEST}" = true ]; then
  for IMG in "${IMAGES[@]}"; do
    copy_once "${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:${DATED}" "${EGI_REGISTRY}/${EGI_PREFIX}${IMG}:latest" "${SRC_DIGEST[$IMG]}"
  done
fi

echo "All on EGI as ${DATED}$([ "${LATEST}" = true ] && echo " and latest")."
