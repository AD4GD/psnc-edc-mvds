#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${1:-$ROOT_DIR/docker-compose.yaml}"
ENV_FILE="${2:-$ROOT_DIR/.env}"
SECRETS_FILE="${3:-$ROOT_DIR/secrets/vault.env}"
SECRETS_DIR="$ROOT_DIR/secrets"


if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing env file: $ENV_FILE" >&2
  exit 1
fi

if [[ ! -f "$SECRETS_FILE" ]]; then
  cp "$ROOT_DIR/secrets/vault.env.example" "$SECRETS_FILE"
fi

mkdir -p "$SECRETS_DIR"

# Helper: update or insert env var in file
upsert_env() {
  local file="$1"
  local key="$2"
  local value="$3"
  if grep -q "^${key}=" "$file" 2>/dev/null; then
    sed -i.bak "s|^${key}=.*|${key}=${value}|" "$file"
    rm -f "$file.bak"
  else
    printf "%s=%s\n" "$key" "$value" >> "$file"
  fi
}



cd "$ROOT_DIR"

# values.env carries CONNECTOR_API_KEY, seeded below as the transfer callback key.
set -a
source "$ENV_FILE"
[[ -f "$SECRETS_DIR/values.env" ]] && source "$SECRETS_DIR/values.env"
source "$SECRETS_FILE"
set +a

# Shamir seal. A threshold above 1 means the shares are never written to disk: they are
# printed once for out-of-band distribution and supplied per unseal via VAULT_UNSEAL_KEYS.
# Note that `make up` calls this script, so a threshold above 1 makes startup interactive.
VAULT_KEY_SHARES="${VAULT_KEY_SHARES:-1}"
VAULT_KEY_THRESHOLD="${VAULT_KEY_THRESHOLD:-1}"

# Unseal an already-initialized Vault and stop there (used after a restart).
UNSEAL_ONLY="${VAULT_UNSEAL_ONLY:-false}"

kv_exec() {
  docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc "$1"
}

unseal_vault() {
  local keys=() key i
  if (( VAULT_KEY_THRESHOLD <= 1 )); then
    keys=("${VAULT_UNSEAL_KEY:-}")
  elif [[ -n "${VAULT_UNSEAL_KEYS:-}" ]]; then
    IFS=', ' read -r -a keys <<< "$VAULT_UNSEAL_KEYS"
  elif [[ -t 0 ]]; then
    for (( i = 1; i <= VAULT_KEY_THRESHOLD; i++ )); do
      read -r -s -p "Unseal share ${i}/${VAULT_KEY_THRESHOLD}: " key && echo
      keys+=("$key")
    done
  else
    echo "Vault needs ${VAULT_KEY_THRESHOLD} unseal shares: set VAULT_UNSEAL_KEYS or run this script interactively" >&2
    exit 1
  fi

  for key in "${keys[@]}"; do
    [[ -n "$key" ]] || continue
    kv_exec "vault operator unseal '${key}' >/dev/null" || true
    if kv_exec "vault status -format=json" | jq -e '.sealed == false' >/dev/null; then
      return 0
    fi
  done

  echo "Vault is still sealed after ${#keys[@]} share(s)" >&2
  exit 1
}


# Start Vault and Traefik containers if not running
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" --profile identity up -d key-vault traefik

echo "Waiting for Vault API to become reachable..."
max_wait_seconds=120
sleep_seconds=2
elapsed=0
status_json=""

while true; do
  status_json="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc 'vault status -format=json 2>/dev/null' 2>/dev/null || true)"
  if [[ -n "$status_json" ]]; then
    break
  fi
  if (( elapsed >= max_wait_seconds )); then
    echo "Vault API did not become reachable within ${max_wait_seconds}s" >&2
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" ps key-vault || true
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" logs --tail=120 key-vault || true
    exit 1
  fi
  sleep "$sleep_seconds"
  elapsed=$((elapsed + sleep_seconds))
done

# Use jq to parse status (no python)
initialized="$(echo "$status_json" | jq -r '.initialized')"
sealed="$(echo "$status_json" | jq -r '.sealed')"

if [[ "$initialized" != "true" ]]; then
  echo "Vault not initialized, running init (shares=${VAULT_KEY_SHARES}, threshold=${VAULT_KEY_THRESHOLD})..."
  init_json="$(kv_exec "vault operator init -key-shares=${VAULT_KEY_SHARES} -key-threshold=${VAULT_KEY_THRESHOLD} -format=json")"
  root_token="$(echo "$init_json" | jq -r '.root_token')"
  if [[ -z "$root_token" || "$root_token" == "null" ]]; then
    echo "Vault init failed, response: $init_json" >&2
    exit 1
  fi
  upsert_env "$SECRETS_FILE" "VAULT_ROOT_TOKEN" "$root_token"

  if (( VAULT_KEY_THRESHOLD > 1 )); then
    echo
    echo "Distribute these ${VAULT_KEY_SHARES} unseal shares to separate key holders now."
    echo "They are not stored anywhere; ${VAULT_KEY_THRESHOLD} of them are required for every unseal."
    echo
    echo "$init_json" | jq -r '.unseal_keys_b64[]'
    echo
  else
    unseal_key="$(echo "$init_json" | jq -r '.unseal_keys_b64[0]')"
    upsert_env "$SECRETS_FILE" "VAULT_UNSEAL_KEY" "$unseal_key"
    echo "Vault initialized. Keys saved to $SECRETS_FILE"
  fi
  sealed="true"
fi

set -a
source "$SECRETS_FILE"
set +a

if (( VAULT_KEY_THRESHOLD <= 1 )) && [[ -z "${VAULT_UNSEAL_KEY:-}" ]]; then
  echo "VAULT_UNSEAL_KEY missing in $SECRETS_FILE" >&2
  exit 1
fi

if [[ "$sealed" == "true" ]]; then
  echo "Vault is sealed, unsealing..."
  unseal_vault
fi

# compose refuses to start the identity hub while key-vault still reports the
# "unhealthy" it had while sealed, and the healthcheck only re-runs every 10s.
wait_until_healthy() {
  local container status
  container="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" ps -q key-vault)"
  for _ in $(seq 1 30); do
    status="$(docker inspect -f '{{.State.Health.Status}}' "$container" 2>/dev/null || true)"
    [[ "$status" == "healthy" ]] && return 0
    sleep 2
  done
  echo "Warning: key-vault is unsealed but its healthcheck still reports '${status}'" >&2
}

# An unseal-only run stops here: policy and service token already exist, and minting a new
# token would force a config re-render plus a connector/identity-hub restart.
if [[ "$UNSEAL_ONLY" == "true" ]]; then
  wait_until_healthy
  echo "Vault is unsealed."
  exit 0
fi

if [[ -z "${VAULT_ROOT_TOKEN:-}" ]]; then
  echo "VAULT_ROOT_TOKEN missing in $SECRETS_FILE" >&2
  exit 1
fi

# Login and create policy/token
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc "vault login '$VAULT_ROOT_TOKEN' >/dev/null"

# Ensure secret/ engine exists
mounts_json="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc 'vault secrets list -format=json')"
if ! echo "$mounts_json" | jq -e 'has("secret/")' >/dev/null; then
  docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc "vault secrets enable -path=secret kv-v2 >/dev/null"
  echo "Enabled KV v2 at secret/"
fi

# Write policy
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc "vault policy write edc-service - <<'EOF' >/dev/null
path \"secret/*\" {
  capabilities = [\"create\", \"read\", \"update\", \"delete\", \"list\"]
}
EOF"

# Periodic token: the runtimes renew it (token.scheduled-renew-enabled), so it does not expire after the default 32 days.
# Keep -period in step with edc.vault.hashicorp.token.ttl in the properties templates.
service_token_json="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc 'vault token create -policy=edc-service -orphan -period=672h -format=json')"
service_token="$(echo "$service_token_json" | jq -r '.auth.client_token')"
if [[ -z "$service_token" || "$service_token" == "null" ]]; then
  echo "Failed to create service token: $service_token_json" >&2
  exit 1
fi
upsert_env "$SECRETS_FILE" "VAULT_SERVICE_TOKEN" "$service_token"

set -a
source "$SECRETS_FILE"
set +a


# The connector reads this when delivering the transfer callback, so it must equal
# EDC_API_KEY on consumer-backend.
seed_callback_api_key() {
  local key="consumer-callback-api-key"
  local value="${CONNECTOR_API_KEY:-}"

  if [ -z "$value" ]; then
    echo "CONNECTOR_API_KEY is empty; skipping callback api key seed." >&2
    return 0
  fi

  local existing
  existing="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc "VAULT_TOKEN='$VAULT_ROOT_TOKEN' vault kv get -field=content secret/$key" 2>/dev/null || true)"

  if [ -n "$existing" ] && [ "$existing" == "$value" ]; then
    echo "Vault: callback api key '$key' already present and current." >&2
    return 0
  fi

  docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T key-vault sh -lc "VAULT_TOKEN='$VAULT_ROOT_TOKEN' vault kv put secret/$key content='$value' >/dev/null"
  echo "Vault: seeded callback api key '$key'." >&2
}

seed_callback_api_key
wait_until_healthy

echo "Vault is initialized and unsealed. Service token updated in $SECRETS_FILE"

# if [[ -n "${VAULT_ADDRESS:-}" ]]; then
#   echo "Vault external URL: ${VAULT_ADDRESS}"
#   external_health_status="$(curl -ks -o /dev/null -w "%{http_code}" "${VAULT_ADDRESS}/v1/sys/health" || true)"
#   echo "Vault health endpoint status: ${external_health_status:-n/a}"
#   if [[ "$external_health_status" =~ ^(200|429|472|473|501|503)$ ]]; then
#     echo "Vault external endpoint is reachable (HTTP ${external_health_status})"
#   else
#     echo "Warning: could not verify Vault external endpoint at ${VAULT_ADDRESS}/v1/sys/health (HTTP ${external_health_status:-n/a})" >&2
#   fi
# fi
# external_health_status="$(curl -ks --max-time 5 -w "%{http_code}" -o /tmp/vault_health_out.$$ "${VAULT_ADDRESS}/v1/sys/health" || true)"
# health_body="$(cat /tmp/vault_health_out.$$ 2>/dev/null || true)"
# rm -f /tmp/vault_health_out.$$
# if [[ "$external_health_status" =~ ^(200|429|472|473|501|503)$ ]]; then
#   echo "Vault external endpoint is reachable (HTTP ${external_health_status})"
# else
#   echo "Warning: could not verify Vault external endpoint at ${VAULT_ADDRESS}/v1/sys/health (HTTP ${external_health_status:-n/a})" >&2
#   echo "Response body: $health_body" >&2
# fi