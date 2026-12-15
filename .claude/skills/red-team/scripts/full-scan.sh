#!/usr/bin/env bash
# Usage: full-scan.sh <output dir>
# The CI scanners over the whole repository, its whole history and the images of the running
# devstack. Run inside WSL (or any Linux with docker) from the repository. Writes gitleaks.json,
# semgrep.json, trivy-repo.json and trivy-image-<name>.json to <output dir>, then prints counts.
set -uo pipefail

out=$(mkdir -p "$1" && cd "$1" && pwd)
repo=$(git rev-parse --show-toplevel)
# A worktree's .git points into the main checkout, which the containers must see as well.
git_dir=$(cd "$(git rev-parse --git-common-dir)" && pwd)
mounts=(-v "$repo:$repo:ro")
case "$git_dir" in "$repo"/*) ;; *) mounts+=(-v "$git_dir:$git_dir:ro") ;; esac
pin() { grep -oE "$1:[^[:space:]\"]+" "$repo/.gitlab/ci/security.yml" | head -1; }
gitleaks=$(pin zricethezav/gitleaks)
semgrep=$(pin semgrep/semgrep)
trivy=$(pin aquasec/trivy)
cache=${XDG_CACHE_HOME:-$HOME/.cache}/edc-security/trivy
mkdir -p "$cache"

run() {
  docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp "${mounts[@]}" -v "$out:/out" -w "$repo" \
    --entrypoint "" "$@"
}

echo "secrets: $gitleaks, whole history"
run "$gitleaks" sh -c 'git config --global --add safe.directory "*" &&
  gitleaks git --no-banner --log-level error --redact --report-format json --report-path /out/gitleaks.json .'

echo "code: $semgrep"
run -e SEMGREP_SRC_DIRECTORY="$repo" "$semgrep" sh -c 'git config --global --add safe.directory "*" &&
  semgrep scan --config p/default --metrics off --quiet --json-output /out/semgrep.json >/dev/null'

echo "dependencies and configuration: $trivy"
run -v "$cache:/cache" -e TRIVY_CACHE_DIR=/cache "$trivy" \
  trivy fs --quiet --scanners vuln,misconfig --severity MEDIUM,HIGH,CRITICAL \
  --format json --output /out/trivy-repo.json "$repo"

images=$(docker ps --filter label=com.docker.compose.project=edc_connector_devstack --format '{{.Image}}' | sort -u)
[ -n "$images" ] || echo "devstack is not running: no image scan"
for image in $images; do
  echo "image: $image"
  docker run --rm -u "$(id -u):$(id -g)" --group-add "$(stat -c %g /var/run/docker.sock)" -e HOME=/tmp \
    -v /var/run/docker.sock:/var/run/docker.sock -v "$cache:/cache" -v "$out:/out" -e TRIVY_CACHE_DIR=/cache \
    --entrypoint "" "$trivy" trivy image --quiet --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed \
    --format json --output "/out/trivy-image-$(tr '/:' '__' <<<"$image").json" "$image"
done

echo
echo "findings per report:"
for f in "$out"/*.json; do
  case "$f" in
    */gitleaks.json) n=$(jq length "$f") ;;
    */semgrep.json) n=$(jq '.results | length' "$f") ;;
    *) n=$(jq '[.Results[]? | (.Vulnerabilities // []) + (.Misconfigurations // []) | length] | add // 0' "$f") ;;
  esac
  printf '  %-70s %s\n' "$(basename "$f")" "$n"
done
