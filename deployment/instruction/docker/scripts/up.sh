#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${1:-$ROOT_DIR/docker-compose.yaml}"
ENV_FILE="${2:-$ROOT_DIR/.env}"
SECRETS_FILE="${3:-$ROOT_DIR/.env.secrets}"
PROFILES_RAW="${4:-}"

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
  if ! grep -q "^VAULT_SERVICE_TOKEN=." "$SECRETS_FILE" 2>/dev/null; then
    echo "Vault is not initialized: VAULT_SERVICE_TOKEN is empty in $SECRETS_FILE" >&2
    echo "Run 'make vault-init' once, then 'make up'." >&2
    exit 1
  fi
  echo "Note: the identity profile needs Vault unsealed. After a host restart run 'make vault-unseal'."
fi

bash "$ROOT_DIR/scripts/render/render-config.sh" "$ENV_FILE" "$SECRETS_FILE"
bash "$ROOT_DIR/scripts/render/render-dashboard.sh" "$ENV_FILE"

docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "${profile_args[@]}" up -d
