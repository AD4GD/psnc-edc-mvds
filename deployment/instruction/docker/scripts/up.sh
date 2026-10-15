#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${1:-$ROOT_DIR/docker-compose.yaml}"
ENV_FILE="${2:-$ROOT_DIR/.env}"
VALUES_FILE="${3:-$ROOT_DIR/secrets/values.env}"
VAULT_FILE="${VAULT_FILE:-$ROOT_DIR/secrets/vault.env}"
PROFILES_RAW="${4:-}"

# Config is rendered by "make render", which "make up" runs first.

profile_args=()
has_identity=false

if [[ -n "$PROFILES_RAW" ]]; then
  for profile in $PROFILES_RAW; do
    profile_args+=("--profile" "$profile")
    if [[ "$profile" == "identity" ]]; then
      has_identity=true
    fi
  done
fi

# Vault init/unseal is a deliberate manual step (README section 7): applying the unseal key
# automatically from a file on the Vault host defeats the point of sealing it.
if [[ "$has_identity" == true ]]; then
  if ! grep -q "^VAULT_SERVICE_TOKEN=." "$VAULT_FILE" 2>/dev/null; then
    echo "Vault is not initialized: VAULT_SERVICE_TOKEN is empty in $VAULT_FILE" >&2
    echo "Run 'make vault-init' once, then 'make up'." >&2
    exit 1
  fi
  echo "Note: the identity profile needs Vault unsealed. After a host restart run 'make vault-unseal'."
fi

# docker-compose.yaml passes these to the containers, so a change in what was rendered
# for a service recreates it - the bind-mounted files alone would not.
if command -v sha256sum >/dev/null; then sha=(sha256sum); else sha=(shasum -a 256); fi
checksum() { cat "$@" 2>/dev/null | "${sha[@]}" | cut -c1-16; }
export CONNECTOR_CONFIG_CHECKSUM IDENTITY_HUB_CONFIG_CHECKSUM DASHBOARD_CONFIG_CHECKSUM
CONNECTOR_CONFIG_CHECKSUM="$(checksum "$ROOT_DIR/.generated/config/connector.properties")"
IDENTITY_HUB_CONFIG_CHECKSUM="$(checksum "$ROOT_DIR/.generated/config/identity-hub.properties")"
DASHBOARD_CONFIG_CHECKSUM="$(checksum "$ROOT_DIR"/.generated/config/dashboard/*)"

docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" --env-file "$VALUES_FILE" ${profile_args[@]+"${profile_args[@]}"} up -d
