#!/bin/bash

#
# Dataspace Bootstrap Script
#
# Initializes a DCP-based EDC dataspace by orchestrating all first-run setup
# in the correct order. Designed to be shared with partners and used in
# production deployments - all service addresses and DIDs are parameterized.
#
# Usage:
#   ./init-identity-hub --config <config-dir>
#   ./init-identity-hub --config <config-dir> --participant consumer
#   ./init-identity-hub --config ./.generated/dataspace-config
#
# Config directory must contain:
#   dataspace.json      - global settings (data-space-hub URL, timeouts)
#   participants/*.json - one file per participant (consumer.json, provider.json, etc.)
#
# "make render-dataspace-config" generates this directory from .env into ./.generated/dataspace-config.
#
# Every URL is used verbatim, so it must be reachable from wherever this runs;
# since DEM-675 a service's routed hostname resolves the same way for everyone.
#

set -euo pipefail

# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

CONFIG_DIR=""
SINGLE_PARTICIPANT=""
BOOTSTRAP_KEYS_FILE="$(mktemp -t ih-bootstrap-keys.XXXXXX)"

cleanup() {
    rm -f "$BOOTSTRAP_KEYS_FILE"
}
trap cleanup EXIT

usage() {
    echo "Usage: $0 --config <config-dir> [--participant <name>]"
    echo ""
    echo "Options:"
    echo "  --config <dir>          Path to config directory (required)"
    echo "  --participant <name>    Only bootstrap a single participant (matches filename without .json)"
    echo ""
    echo "Config directory structure:"
    echo "  dataspace.json          Global settings"
    echo "  participants/*.json     One file per participant"
    exit 1
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --config)
            CONFIG_DIR="$2"; shift 2 ;;
        --participant)
            SINGLE_PARTICIPANT="$2"; shift 2 ;;
        -h|--help)
            usage ;;
        *)
            echo "Unknown option: $1"; usage ;;
    esac
done

if [ -z "$CONFIG_DIR" ]; then
    echo "Error: --config is required"
    usage
fi

if [ ! -f "$CONFIG_DIR/dataspace.json" ]; then
    echo "Error: $CONFIG_DIR/dataspace.json not found"
    exit 1
fi

# ---------------------------------------------------------------------------
# Read global config
# ---------------------------------------------------------------------------

DATASPACE_CONFIG="$CONFIG_DIR/dataspace.json"

MAX_WAIT_SECONDS=$(jq -r '.timeouts.max_wait_seconds // 120' "$DATASPACE_CONFIG")
POLL_INTERVAL=$(jq -r '.timeouts.poll_interval_seconds // 3' "$DATASPACE_CONFIG")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

log()  { echo "[init-identity-hub] $(date +%H:%M:%S) $*"; }
ok()   { echo "[init-identity-hub] $(date +%H:%M:%S) OK: $*"; }
fail() { echo "[init-identity-hub] $(date +%H:%M:%S) FAIL: $*" >&2; exit 1; }

# Host component of a URL: scheme://[user@]host[:port]/path -> host
url_host() {
    local url="$1"
    url="${url#*://}"
    url="${url%%/*}"
    url="${url##*@}"
    case "$url" in
        \[*\]*) url="${url%%\]*}]" ;;   # IPv6 literal, keep the brackets
        *:*)    url="${url%%:*}" ;;
    esac
    printf '%s' "$url" | tr '[:upper:]' '[:lower:]'
}

# Reject hosts nobody else can address: loopback points at the caller, a
# single-label host is a Docker service name only a sibling container reaches.
is_loopback_only_host() {
    case "$1" in
        localhost|127.*|::1|\[::1\]) return 0 ;;
        *)                           return 1 ;;
    esac
}

is_container_only_host() {
    case "$1" in
        *.*|"") return 1 ;;
        *)      return 0 ;;
    esac
}

require_addressable_host() {
    local label="$1" url="$2" host
    host=$(url_host "$url")
    if is_loopback_only_host "$host" || is_container_only_host "$host"; then
        fail "${label} is '${url}' — '${host}' cannot be addressed by other participants. Use the service's routed hostname, e.g. http://consumer.ih.localhost/api/identity"
    fi
}

wait_for_url() {
    local name="$1" url="$2" elapsed=0
    log "Waiting for ${name} (${url})..."
    while true; do
        local http_code
        http_code=$(curl -sk -o /dev/null -w "%{http_code}" --max-time 3 "${url}" 2>/dev/null) || true
        if [ -n "$http_code" ] && [ "$http_code" != "000" ] && [ "$http_code" -ge 200 ] && [ "$http_code" -lt 500 ]; then
            ok "${name} is ready (HTTP ${http_code})"
            return 0
        fi
        elapsed=$((elapsed + POLL_INTERVAL))
        if [ "$elapsed" -ge "$MAX_WAIT_SECONDS" ]; then
            fail "${name} did not become ready within ${MAX_WAIT_SECONDS}s"
        fi
        sleep "$POLL_INTERVAL"
    done
}

wait_for_vault_unsealed() {
    local name="$1" vault_addr="$2" elapsed=0
    log "Waiting for ${name} to be initialized and unsealed..."
    while true; do
        local health
        health=$(curl -sk --max-time 3 "${vault_addr}/v1/sys/health" 2>/dev/null) || true
        if [ -n "$health" ]; then
            local initialized sealed
            initialized=$(echo "$health" | jq -r 'if .initialized == null then "false" else (.initialized | tostring) end')
            sealed=$(echo "$health" | jq -r 'if .sealed == null then "true" else (.sealed | tostring) end')
            log "  ${name}: initialized=${initialized}, sealed=${sealed}"
            if [ "$initialized" = "true" ] && [ "$sealed" = "false" ]; then
                ok "${name} is initialized and unsealed"
                return 0
            fi
        else
            log "  ${name}: no response (retrying...)"
        fi
        elapsed=$((elapsed + POLL_INTERVAL))
        if [ "$elapsed" -ge "$MAX_WAIT_SECONDS" ]; then
            fail "${name} not ready within ${MAX_WAIT_SECONDS}s (initialized=${initialized:-?}, sealed=${sealed:-?})"
        fi
        sleep "$POLL_INTERVAL"
    done
}

read_pem() {
    local pem_file="$1"
    if [ ! -f "$pem_file" ]; then
        fail "PEM file not found: $pem_file"
    fi
    cat "$pem_file"
}

# Derive the Identity Hub participantContextId from a did:web when the config
# does not set one explicitly: the last ':'-separated segment, URL-decoded.
# Per the did:web spec the host/port colon is percent-encoded (%3A), so real
# colons only separate segments. Mirrors data-space-hub api/core/identifiers.py.
derive_participant_context_id() {
    local did="$1"
    local seg="${did##*:}"
    local bs='\x'   # via a var so the replacement yields \xHH (not a mangled literal)
    printf '%b' "${seg//%/$bs}"
}

# Read participant_context_id from a config file, deriving from the DID when absent.
resolve_participant_context_id() {
    local config_file="$1" did="$2" pcid
    pcid=$(jq -r '.participant_context_id // empty' "$config_file")
    if [ -z "$pcid" ] || [ "$pcid" = "null" ]; then
        pcid=$(derive_participant_context_id "$did")
        log "participant_context_id not set in $(basename "$config_file"); derived '${pcid}' from DID"
    fi
    echo "$pcid"
}

# ---------------------------------------------------------------------------
# Resolve participant config files respecting --participant filter
# ---------------------------------------------------------------------------

participant_config_files() {
    if [ -n "$SINGLE_PARTICIPANT" ]; then
        local f="$CONFIG_DIR/participants/${SINGLE_PARTICIPANT}.json"
        if [ ! -f "$f" ]; then
            fail "Participant config not found: $f"
        fi
        echo "$f"
    else
        for f in "$CONFIG_DIR"/participants/*.json; do
            [ -f "$f" ] && echo "$f"
        done
    fi
}

# ---------------------------------------------------------------------------
# Phase 1: Wait for Vaults
# ---------------------------------------------------------------------------

phase_wait_for_vaults() {
    log "=== Phase 1: Waiting for Vaults ==="

    # Collect unique vault addresses from selected participant configs
    local vault_addresses
    vault_addresses=$(participant_config_files | xargs jq -r '.identity_hub.vault_address // empty' 2>/dev/null | sort -u)

    for addr in $vault_addresses; do
        wait_for_vault_unsealed "Vault at ${addr}" "$addr"
    done

    ok "All Vaults are ready"
}

# ---------------------------------------------------------------------------
# Phase 2: Bootstrap Identity Hubs (create super-users)
# ---------------------------------------------------------------------------

phase_bootstrap_identity_hubs() {
    log "=== Phase 2: Bootstrapping Identity Hubs (super-user creation) ==="

    # Seed AES encryption keys into each IH vault before bootstrapping
    local seeded_vaults=""
    while IFS= read -r config_file; do
        local vault_addr vault_token aes_alias
        vault_addr=$(jq -r '.identity_hub.vault_address // empty' "$config_file")
        vault_token=$(jq -r '.identity_hub.vault_token // empty' "$config_file")
        aes_alias=$(jq -r '.identity_hub.aes_key_alias // empty' "$config_file")
        if [ -n "$vault_addr" ] && [ -n "$vault_token" ] && [ -n "$aes_alias" ]; then
            local vault_key="${vault_addr}/${aes_alias}"
            if echo "$seeded_vaults" | grep -qF "$vault_key"; then
                continue  # already seeded for this vault+alias
            fi
            seeded_vaults="${seeded_vaults} ${vault_key}"
            # Generate a 256-bit AES key (base64-encoded)
            local aes_key
            aes_key=$(openssl rand -base64 32)
            log "Seeding AES key '${aes_alias}' into vault at ${vault_addr}..."
            local seed_resp seed_status
            seed_resp=$(curl -sk -w "\n%{http_code}" \
                -X POST "${vault_addr}/v1/secret/data/${aes_alias}" \
                -H "X-Vault-Token: ${vault_token}" \
                -H "Content-Type: application/json" \
                -d "{\"data\":{\"content\":\"${aes_key}\"}}")
            seed_status=$(echo "$seed_resp" | tail -1)
            if [ "$seed_status" = "200" ] || [ "$seed_status" = "204" ]; then
                ok "AES key '${aes_alias}' seeded into vault at ${vault_addr}"
            else
                log "WARNING: Failed to seed AES key (HTTP ${seed_status}) - may already exist"
            fi
        fi
    done < <(participant_config_files)

    # Collect unique IH bootstrap URLs from selected participant configs
    local ih_configs
    ih_configs=$(participant_config_files | xargs jq -r '.identity_hub.base_url // empty' 2>/dev/null | sort -u)

    for base_url in $ih_configs; do
        local bootstrap_url="${base_url}/api/bootstrap"
        local health_url="${base_url}/api/check/health"
        local elapsed=0

        wait_for_url "Identity Hub at ${base_url}" "${health_url}" || true

        while true; do
            log "Calling bootstrap endpoint: ${bootstrap_url}..."
            local response status_code response_body
            response=$(curl -sk -w "\n%{http_code}" \
                -X POST "${bootstrap_url}" \
                -H "Content-Type: application/json" 2>/dev/null || true)
            status_code=$(echo "$response" | tail -1)
            # local response_body
            response_body=$(echo "$response" | sed '$d')

            if [ "$status_code" = "200" ]; then
                local status
                status=$(echo "$response_body" | jq -r '.status // "unknown"')
                if [ "$status" = "created" ]; then
                    local api_key configured_key
                    api_key=$(echo "$response_body" | jq -r '.apiKey // empty')
                    if [ -n "$api_key" ]; then
                        printf "%s|%s\n" "$base_url" "$api_key" >> "$BOOTSTRAP_KEYS_FILE"
                    fi
                    # The key is a credential: say which one is in use instead of printing it.
                    configured_key=$(participant_config_files | xargs jq -r --arg b "$base_url" \
                        'select(.identity_hub.base_url == $b) | .identity_hub.api_key // empty' | head -1)
                    if [ -n "$api_key" ] && [ "$api_key" = "$configured_key" ]; then
                        ok "Super-user created at ${base_url} with the configured IDENTITY_HUB_SUPERUSER_KEY"
                    else
                        ok "Super-user created at ${base_url}"
                        log "WARNING: the Identity Hub created the super-user with a different API key than the configured IDENTITY_HUB_SUPERUSER_KEY - it was not restarted with the new key. This run continues with the returned key; later runs use the configured key and get 401."
                    fi
                elif [ "$status" = "already_exists" ]; then
                    ok "Super-user already exists at ${base_url}"
                else
                    ok "Bootstrap responded OK at ${base_url}: $(echo "$response_body" | jq -c 'del(.apiKey)' 2>/dev/null || echo "status ${status}")"
                fi
                break
            elif [ "$status_code" = "502" ] || [ "$status_code" = "503" ] || [ "$status_code" = "000" ]; then
                log "  Bootstrap temporary failure at ${base_url}: HTTP ${status_code} (retrying...)"
            else
                fail "Bootstrap failed at ${base_url}: HTTP ${status_code} - ${response_body}"
            fi

            elapsed=$((elapsed + POLL_INTERVAL))
            if [ "$elapsed" -ge "$MAX_WAIT_SECONDS" ]; then
                fail "Bootstrap did not stabilize at ${base_url} within ${MAX_WAIT_SECONDS}s (last HTTP ${status_code})"
            fi
            sleep "$POLL_INTERVAL"
        done
    done

    ok "All Identity Hubs bootstrapped"
}

# ---------------------------------------------------------------------------
# Phase 3: Create participant contexts
# ---------------------------------------------------------------------------

process_participant() {
    local config_file="$1"
    local name
    name=$(basename "$config_file" .json)

    log "--- Processing participant: ${name} ---"

    # Read participant config
    local did participant_context_id ih_base_url ih_identity_url ih_credentials_url ih_api_key
    local connector_mgmt_url connector_dsp_url
    local public_key_pem_path

    did=$(jq -r '.did' "$config_file")
    ih_base_url=$(jq -r '.identity_hub.base_url // empty' "$config_file")
    ih_identity_url=$(jq -r '.identity_hub.identity_api_url' "$config_file")
    ih_credentials_url=$(jq -r '.identity_hub.credentials_api_url' "$config_file")
    ih_api_key=$(jq -r '.identity_hub.api_key' "$config_file")
    connector_mgmt_url=$(jq -r '.connector.management_api_url' "$config_file")
    connector_dsp_url=$(jq -r '.connector.dsp_url' "$config_file")
    public_key_pem_path=$(jq -r '.identity_hub.public_key_pem_path' "$config_file")
    participant_context_id=$(resolve_participant_context_id "$config_file" "$did")

    # If bootstrap generated a fresh API key in this run, prefer it over static config.
    if [ -n "$ih_base_url" ] && [ -f "$BOOTSTRAP_KEYS_FILE" ]; then
        local runtime_api_key
        runtime_api_key=$(awk -F'|' -v base="$ih_base_url" '$1 == base {k=$2} END {print k}' "$BOOTSTRAP_KEYS_FILE")
        if [ -n "$runtime_api_key" ]; then
            ih_api_key="$runtime_api_key"
        fi
    fi

    # Read optional short secret alias (avoids vault URL length issues in K8s)
    # Falls back to the EDC default: <did>-sts-client-secret
    local sts_client_secret_alias
    sts_client_secret_alias=$(jq -r '.sts_client_secret_alias // empty' "$config_file")
    if [ -z "$sts_client_secret_alias" ]; then
        sts_client_secret_alias="${did}-sts-client-secret"
    fi

    # credentials_api_url and dsp_url land in the DID document; the other two
    # this script calls itself.
    require_addressable_host "${name} identity_api_url" "$ih_identity_url"
    require_addressable_host "${name} credentials_api_url" "$ih_credentials_url"
    require_addressable_host "${name} management_api_url" "$connector_mgmt_url"
    require_addressable_host "${name} dsp_url" "$connector_dsp_url"

    # Resolve relative PEM paths against config dir
    if [[ "$public_key_pem_path" != /* ]]; then
        public_key_pem_path="${CONFIG_DIR}/${public_key_pem_path}"
    fi

    # Wait for connector management API (any HTTP response means it is up)
    wait_for_url "${name} connector" "${connector_mgmt_url%/}/" || true

    # Create participant context in Identity Hub
    log "Creating participant context for ${name} (${did})..."

    local pem_value
    pem_value=$(read_pem "$public_key_pem_path")
    local pem_escaped
    pem_escaped=$(printf '%s' "$pem_value" | awk 'BEGIN{first=1} {sub(/\r$/, ""); if (!first) printf "\\n"; printf "%s", $0; first=0}')

    local credential_service_endpoint="${ih_credentials_url}/v1/participants/${participant_context_id}"

    local body
    body=$(jq -n \
        --arg did "$did" \
        --arg participant_context_id "$participant_context_id" \
        --arg cred_endpoint "$credential_service_endpoint" \
        --arg dsp_url "$connector_dsp_url" \
        --arg pem "$pem_escaped" \
        --arg secret_alias "$sts_client_secret_alias" \
        '{
            "roles": [],
            "serviceEndpoints": [
                {
                    "type": "CredentialService",
                    "serviceEndpoint": $cred_endpoint,
                    "id": "credentialservice-1"
                },
                {
                    "type": "ProtocolEndpoint",
                    "serviceEndpoint": ($dsp_url + "/" + $participant_context_id),
                    "id": "dsp"
                }
            ],
            "active": true,
            "participantContextId": $participant_context_id,
            "did": $did,
            "keys": [
                {
                    "keyId": ($did + "#key-1"),
                    "privateKeyAlias": "key-1",
                    "publicKeyPem": $pem
                }
            ],
            "additionalProperties": {
                "clientSecret": $secret_alias
            }
        }')

    local response status_code response_body
    response=$(curl -sk -w "\n%{http_code}" \
        -X POST "${ih_identity_url}/v1alpha/participants" \
        -H "Content-Type: application/json" \
        -H "x-api-key: ${ih_api_key}" \
        -d "$body")
    status_code=$(echo "$response" | tail -1)
    response_body=$(echo "$response" | sed '$d')

    if [ "$status_code" = "200" ] || [ "$status_code" = "201" ]; then
        ok "Created participant ${name}"
    elif [ "$status_code" = "409" ]; then
        log "Participant ${name} already exists (409), skipping"
    else
        fail "Failed to create participant ${name}: HTTP ${status_code} - ${response_body}"
    fi

}

phase_create_participants() {
    log "=== Phase 3: Creating participant contexts ==="

    local files
    files=$(participant_config_files)
    if [ -z "$files" ]; then
        fail "No participant config files found${SINGLE_PARTICIPANT:+ for '$SINGLE_PARTICIPANT'}"
    fi

    while IFS= read -r config_file; do
        process_participant "$config_file"
    done <<< "$files"

    ok "All participant contexts created"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
    log "=========================================="
    log "  Dataspace Bootstrap"
    log "  Config: ${CONFIG_DIR}"
    if [ -n "$SINGLE_PARTICIPANT" ]; then
        log "  Participant: ${SINGLE_PARTICIPANT}"
    fi
    log "=========================================="

    phase_wait_for_vaults
    phase_bootstrap_identity_hubs
    phase_create_participants

    log "=========================================="
    log "  Dataspace initialization complete!"
    log "=========================================="
}

main "$@"
