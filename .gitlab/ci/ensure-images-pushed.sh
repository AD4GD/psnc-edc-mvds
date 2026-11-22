#!/usr/bin/env bash
set -euo pipefail

# Pushes this commit's images to the private registry, unless every one of them
# is already there - so clicking several deploy buttons uploads only once.

cd "${CI_PROJECT_DIR}/docker"

TAG="$(make -s show-git-commit-tag)"
read -r -a IMAGES <<<"$(make -s show-push-image-names)"

# Empty on a dirty tree; make push would then publish no commit tag either.
: "${TAG:?work tree is dirty, refusing to push untagged images}"

unset DOCKER_AUTH_CONFIG
echo "${HARBOR_PASSWORD}" | docker login "${HARBOR_URL}" -u "${HARBOR_USERNAME}" --password-stdin

missing=()
for img in "${IMAGES[@]}"; do
  docker manifest inspect "${img}:${TAG}" >/dev/null 2>&1 || missing+=("${img##*/}")
done

if [ ${#missing[@]} -eq 0 ]; then
  echo "All ${#IMAGES[@]} images already in the registry as :${TAG} - skipping upload."
  exit 0
fi

echo "Missing :${TAG} for: ${missing[*]} - uploading."
devlab_push_images
