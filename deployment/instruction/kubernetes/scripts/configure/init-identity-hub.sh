#!/bin/bash

#
# Dataspace Bootstrap Script
#
# Initializes a DCP-based EDC dataspace by orchestrating all first-run setup
# in the correct order. Designed to be shared with partners and used in
# production deployments - all service addresses and DIDs are parameterized.
#
# Per participant it generates the signing key pair in Vault (private "key-1", public
# "key1-public", kept on re-runs) and creates the Identity Hub participant context that
# publishes it.
#
# Usage:
#   ./init-identity-hub --config <config-dir>
#   ./init-identity-hub --config <config-dir> --participant consumer
#   ./init-identity-hub --config ./.generated/dataspace-config
#   ./init-identity-hub --config ./.generated/dataspace-config --recreate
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
RECREATE=false
BOOTSTRAP_KEYS_FILE="$(mktemp -t ih-bootstrap-keys.XXXXXX)"

cleanup() {
    rm -f "$BOOTSTRAP_KEYS_FILE"
}
trap cleanup EXIT

usage() {
    echo "Usage: $0 --config <config-dir> [--participant <name>] [--recreate]"
    echo ""
    echo "Options:"
    echo "  --config <dir>          Path to config directory (required)"
    echo "  --participant <name>    Only bootstrap a single participant (matches filename without .json)"
    echo "  --recreate              Delete and recreate a participant context whose published key does not"
    echo "                          match the signing key in Vault (its stored VCs are deleted with it)"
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
        --recreate)
            RECREATE=true; shift ;;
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

urlencode() {
    jq -rn --arg s "$1" '$s|@uri'
}

# Vault url-decodes the HTTP path once and EDC stores a key under the encoded alias,
# so the segment is encoded twice to land on that logical name.
vault_secret_url() {
    local vault_addr="$1" alias="$2" api="$3"
    echo "${vault_addr%/}/v1/secret/${api}/$(urlencode "$(urlencode "$alias")")"
}

vault_read() {
    local vault_addr="$1" vault_token="$2" alias="$3" response
    response=$(curl -sk -w "\n%{http_code}" "$(vault_secret_url "$vault_addr" "$alias" data)" \
        -H "X-Vault-Token: ${vault_token}")
    [ "$(echo "$response" | tail -1)" = "200" ] || return 1
    echo "$response" | sed '$d' | jq -r '.data.data.content // empty'
}

vault_write() {
    local vault_addr="$1" vault_token="$2" alias="$3" value="$4" status
    # Piped rather than passed as an argument, so a private key never shows up in the process list.
    status=$(jq -n --arg v "$value" '{data: {content: $v}}' \
        | curl -sk -o /dev/null -w "%{http_code}" -X POST "$(vault_secret_url "$vault_addr" "$alias" data)" \
            -H "X-Vault-Token: ${vault_token}" -H "Content-Type: application/json" --data-binary @-)
    [ "$status" = "200" ] || [ "$status" = "204" ]
}

public_pem_of() {
    printf '%s\n' "$1" | openssl pkey -pubout 2>/dev/null
}

# x and y of a P-256 public key PEM as base64url, the form a DID document's publicKeyJwk carries.
jwk_xy_of() {
    local der
    der=$(printf '%s\n' "$1" | openssl pkey -pubin -outform DER 2>/dev/null | base64 | tr -d '\n')
    printf '%s' "$der" | base64 -d | tail -c 64 | head -c 32 | base64 | tr '+/' '-_' | tr -d '=\n'
    printf ' '
    printf '%s' "$der" | base64 -d | tail -c 32 | base64 | tr '+/' '-_' | tr -d '=\n'
}

# Sets SIGNING_PUBLIC_PEM. The Identity Hub signs STS tokens with the private half and publishes
# the public half in the DID document; the connector's data plane signs and verifies transfer
# tokens with the same pair. An existing pair is kept: the DID document already carries it.
provision_signing_key() {
    local config_file="$1" name="$2"
    local vault_addr vault_token private_alias public_alias existing_private existing_public derived
    vault_addr=$(jq -r '.identity_hub.vault_address // empty' "$config_file")
    vault_token=$(jq -r '.identity_hub.vault_token // empty' "$config_file")
    private_alias=$(jq -r '.identity_hub.signing_key_alias // "key-1"' "$config_file")
    public_alias=$(jq -r '.identity_hub.signing_public_key_alias // "key1-public"' "$config_file")

    [ -n "$vault_addr" ] || fail "${name}: identity_hub.vault_address is not set"
    [ -n "$vault_token" ] || fail "${name}: no Vault service token - run 'make init-vault' (or 'make sync-vault') first"

    existing_private=$(vault_read "$vault_addr" "$vault_token" "$private_alias" || true)
    existing_public=$(vault_read "$vault_addr" "$vault_token" "$public_alias" || true)

    if [ -n "$existing_private" ]; then
        derived=$(public_pem_of "$existing_private")
        [ -n "$derived" ] || fail "${name}: Vault secret '${private_alias}' is not a readable private key"
        if [ -z "$existing_public" ]; then
            vault_write "$vault_addr" "$vault_token" "$public_alias" "$derived" \
                || fail "${name}: could not store '${public_alias}' in Vault"
            ok "Stored '${public_alias}', derived from the existing '${private_alias}'"
        elif [ "$(printf '%s\n' "$existing_public" | openssl pkey -pubin 2>/dev/null)" != "$derived" ]; then
            fail "${name}: Vault holds '${private_alias}' and '${public_alias}' that are not one key pair - delete '${public_alias}' and re-run, it is derived again"
        else
            ok "Signing key pair '${private_alias}' / '${public_alias}' already in Vault, reusing it"
        fi
        SIGNING_PUBLIC_PEM="$derived"
        return 0
    fi

    if [ -n "$existing_public" ]; then
        fail "${name}: Vault holds '${public_alias}' without its private key '${private_alias}' - restore the private key, or delete '${public_alias}' to generate a new pair"
    fi

    local private_pem public_pem
    private_pem=$(openssl ecparam -name prime256v1 -genkey -noout 2>/dev/null)
    public_pem=$(public_pem_of "$private_pem")
    [ -n "$private_pem" ] && [ -n "$public_pem" ] || fail "${name}: could not generate a signing key pair"

    vault_write "$vault_addr" "$vault_token" "$private_alias" "$private_pem" \
        || fail "${name}: could not store '${private_alias}' in Vault"
    if ! vault_write "$vault_addr" "$vault_token" "$public_alias" "$public_pem"; then
        curl -sk -o /dev/null -X DELETE "$(vault_secret_url "$vault_addr" "$private_alias" metadata)" \
            -H "X-Vault-Token: ${vault_token}" || true
        fail "${name}: could not store '${public_alias}' in Vault; '${private_alias}' was removed again"
    fi
    ok "Generated a signing key pair and stored it as '${private_alias}' / '${public_alias}'"
    SIGNING_PUBLIC_PEM="$public_pem"
}

# The key the Identity Hub publishes for the participant, as "x y" of its JWK, or empty.
published_key_xy() {
    local ih_identity_url="$1" api_key="$2" participant_context_id="$3" did="$4"
    curl -sk --max-time 10 -X POST \
        "${ih_identity_url}/v1alpha/participants/${participant_context_id}/dids/query" \
        -H "x-api-key: ${api_key}" -H "Content-Type: application/json" -d '{}' 2>/dev/null \
        | jq -r --arg did "$did" --arg kid "${did}#key-1" '
            [.[]? | select(.id == $did) | .verificationMethod[]? | select(.id == $kid) | .publicKeyJwk]
            | first // empty | "\(.x) \(.y)"' 2>/dev/null || true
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
                    local api_key
                    api_key=$(echo "$response_body" | jq -r '.apiKey // empty')
                    if [ -n "$api_key" ]; then
                        printf "%s|%s\n" "$base_url" "$api_key" >> "$BOOTSTRAP_KEYS_FILE"
                    fi
                    ok "Super-user created at ${base_url}"
                elif [ "$status" = "already_exists" ]; then
                    ok "Super-user already exists at ${base_url}"
                else
                    ok "Bootstrap responded OK at ${base_url}: ${response_body}"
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
    local connector_mgmt_url connector_dsp_url signing_key_alias

    did=$(jq -r '.did' "$config_file")
    ih_base_url=$(jq -r '.identity_hub.base_url // empty' "$config_file")
    ih_identity_url=$(jq -r '.identity_hub.identity_api_url' "$config_file")
    ih_credentials_url=$(jq -r '.identity_hub.credentials_api_url' "$config_file")
    ih_api_key=$(jq -r '.identity_hub.api_key' "$config_file")
    connector_mgmt_url=$(jq -r '.connector.management_api_url' "$config_file")
    connector_dsp_url=$(jq -r '.connector.dsp_url' "$config_file")
    signing_key_alias=$(jq -r '.identity_hub.signing_key_alias // "key-1"' "$config_file")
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

    # Wait for connector management API (any HTTP response means it is up)
    wait_for_url "${name} connector" "${connector_mgmt_url%/}/" || true

    provision_signing_key "$config_file" "$name"

    # Create participant context in Identity Hub
    log "Creating participant context for ${name} (${did})..."

    local credential_service_endpoint="${ih_credentials_url}/v1/participants/${participant_context_id}"

    local body
    body=$(jq -n \
        --arg did "$did" \
        --arg participant_context_id "$participant_context_id" \
        --arg cred_endpoint "$credential_service_endpoint" \
        --arg dsp_url "$connector_dsp_url" \
        --arg pem "$SIGNING_PUBLIC_PEM" \
        --arg private_key_alias "$signing_key_alias" \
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
                    "privateKeyAlias": $private_key_alias,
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

    # A context created before its key pair existed in Vault (or with a key shipped in an earlier
    # version of this script) publishes a key nobody holds: every STS token fails verification.
    local published expected
    expected=$(jwk_xy_of "$SIGNING_PUBLIC_PEM")
    published=$(published_key_xy "$ih_identity_url" "$ih_api_key" "$participant_context_id" "$did")
    if [ "$published" = "$expected" ]; then
        ok "The DID document of ${name} publishes the signing key held in Vault"
        return 0
    fi
    if [ -z "$published" ]; then
        fail "${name}: could not read '${did}#key-1' from the Identity Hub's DID document"
    fi
    if [ "$RECREATE" != true ]; then
        fail "${name}: the DID document publishes a different '#key-1' than the signing key in Vault. Recreate the participant context with 'make init-identity-hub RECREATE=true' - it drops the stored Verifiable Credentials, request them again in the Data Space Portal afterwards"
    fi

    log "Recreating participant context ${name} with the signing key held in Vault..."
    status_code=$(curl -sk -o /dev/null -w "%{http_code}" -X DELETE \
        "${ih_identity_url}/v1alpha/participants/${participant_context_id}" \
        -H "x-api-key: ${ih_api_key}")
    case "$status_code" in
        200|204) ;;
        *) fail "${name}: deleting the participant context answered HTTP ${status_code}" ;;
    esac
    response=$(curl -sk -w "\n%{http_code}" \
        -X POST "${ih_identity_url}/v1alpha/participants" \
        -H "Content-Type: application/json" \
        -H "x-api-key: ${ih_api_key}" \
        -d "$body")
    status_code=$(echo "$response" | tail -1)
    case "$status_code" in
        200|201) ;;
        *) fail "${name}: recreating the participant context answered HTTP ${status_code} - $(echo "$response" | sed '$d')" ;;
    esac
    published=$(published_key_xy "$ih_identity_url" "$ih_api_key" "$participant_context_id" "$did")
    [ "$published" = "$expected" ] || fail "${name}: the recreated context still does not publish the signing key held in Vault"
    ok "Recreated participant ${name}; request its Verifiable Credentials again in the Data Space Portal"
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
