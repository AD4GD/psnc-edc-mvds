# shellcheck shell=bash
# Sourced by the release publish scripts, which define block(). The Release job creates the tag
# first, so a publish runs only for a version whose tag is on this commit. Sets LATEST=false when
# a newer release exists, so a late publish or a retry never moves latest backwards.
check_release_tag() {
  printf '%s' "${VERSION}" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$' ||
    block "RELEASE_VERSION '${VERSION}' is not vMAJOR.MINOR.PATCH."
  case "${LATEST}" in
    true|false) ;;
    *) block "RELEASE_LATEST must be true or false, got '${LATEST}'." ;;
  esac
  [ ! -f "$(git rev-parse --git-dir)/shallow" ] || block "shallow clone; the job needs GIT_DEPTH=0."
  git fetch --force --tags origin >/dev/null 2>&1 || block "cannot fetch tags from origin."
  [ "$(git rev-parse -q --verify "refs/tags/${VERSION}^{commit}")" = "${CI_COMMIT_SHA}" ] ||
    block "tag ${VERSION} is not on ${CI_COMMIT_SHA}; the Release job creates it before any publish."
  if [ "${LATEST}" = true ]; then
    local newest
    newest="$(git tag --list 'v*' --sort=-v:refname | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | head -1)"
    if [ "${newest}" != "${VERSION}" ]; then
      echo "==> ${newest} is newer than ${VERSION}: latest stays where it is."
      LATEST=false
    fi
  fi
}

# Digest of the manifest (or manifest list) a reference points to; EMPTY_DIGEST when it does not exist.
digest() { skopeo inspect --raw "docker://$1" 2>/dev/null | sha256sum | cut -d' ' -f1 || true; }
EMPTY_DIGEST="$(printf '' | sha256sum | cut -d' ' -f1)"

copy() { skopeo copy --all --preserve-digests --retry-times 3 "docker://$1" "docker://$2"; }

# Release tags are immutable: refuses a destination that already holds another image.
check_free_or_same() {
  local have
  have="$(digest "$1")"
  [ "${have}" = "${EMPTY_DIGEST}" ] || [ "${have}" = "$2" ] ||
    block "$1 already exists with another image; release tags are immutable."
}

# Copies unless the destination already holds this digest, so a retry changes nothing.
copy_once() {
  if [ "$(digest "$2")" = "$3" ]; then
    echo "==> $2 is already this image."
  else
    echo "==> Copying $2..."
    copy "$1" "$2"
  fi
}

# Own auth file for skopeo: the runner is shared, nothing may stay logged in after the job.
skopeo_auth_file() {
  REGISTRY_AUTH_FILE="$(mktemp)"
  export REGISTRY_AUTH_FILE
  trap 'rm -f "${REGISTRY_AUTH_FILE}"' EXIT
  echo '{}' >"${REGISTRY_AUTH_FILE}"
}
