#!/bin/bash

#
# Virtual Connector Participant Registration
#
# Provisions one participant (tenant) on a virtual connector deployment:
#   1. a per-tenant signing key pair in the shared Vault
#   2. the connector participant context and its config (management API v5beta)
#   3. the matching Identity Hub participant context
#   4. the tenant's Keycloak user, carrying the participant_context_id attribute
#   5. optionally the tenant's own iSHARE identity: its key and certificate chain in
#      Vault (via upload-ishare-identity.sh) and its party id in the context config
#
# Running a virtual connector means running your own Keycloak: every tenant needs
# a user there, and only its admin can create one. The deployment's Keycloak
# admin credentials are therefore required, not optional.
#
# Run once per tenant, after "make init-identity-hub" has bootstrapped the
# Identity Hub super-user and its AES key.
#
# Usage:
#   ./register-virtual-participant.sh --login alice
#   ./register-virtual-participant.sh --login alice --env ./.env
#   ./register-virtual-participant.sh --login alice --remove
#   ./register-virtual-participant.sh --login alice --ishare-p12 alice.p12
#
# Reads the generated .env used by the other configure scripts, plus
# secrets/vault.secrets for VAULT_SERVICE_TOKEN.
#
# Verifiable Credentials are NOT issued here - the tenant requests them through
# the Data Space Portal (see README, "Onboard to dataspace as a participant").
#
# Mirrors what the data space hub does for portal self-registration
# (src/data-space-hub/api/services/app/virtual_registration_service.py).
#

set -euo pipefail

# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

LOGIN=""
ENV_FILE="./.env"
VAULT_SECRETS_FILE="${VAULT_SECRETS_FILE:-./secrets/vault.secrets}"
REMOVE=false
# Not ISHARE_*: those names belong to the runtime's own identity in the env file.
TENANT_ISHARE_P12=""
TENANT_ISHARE_KEY=""
TENANT_ISHARE_CERT=""
TENANT_ISHARE_CLIENT_ID=""

usage() {
    echo "Usage: $0 --login <name> [--env <file>] [--remove] [iSHARE options]"
    echo ""
    echo "Options:"
    echo "  --login <name>      Tenant login; becomes the participant context id (required)"
    echo "  --env <file>        Generated env file (default: ./.env)"
    echo "  --remove            Remove everything this script creates for <name>"
    echo ""
    echo "The tenant's own iSHARE identity (optional; kept on re-runs that omit it):"
    echo "  --ishare-p12 <file>        PKCS#12 bundle; password from ISHARE_P12_PASSWORD or a prompt"
    echo "  --ishare-key <pem>         private key, together with --ishare-cert"
    echo "  --ishare-cert <pem>        certificate chain"
    echo "  --ishare-client-id <eori>  only for a certificate without a subject serialNumber"
    exit 1
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --login)
            LOGIN="$2"; shift 2 ;;
        --env)
            ENV_FILE="$2"; shift 2 ;;
        --remove)
            REMOVE=true; shift ;;
        --ishare-p12)
            TENANT_ISHARE_P12="$2"; shift 2 ;;
        --ishare-key)
            TENANT_ISHARE_KEY="$2"; shift 2 ;;
        --ishare-cert)
            TENANT_ISHARE_CERT="$2"; shift 2 ;;
        --ishare-client-id)
            TENANT_ISHARE_CLIENT_ID="$2"; shift 2 ;;
        -h|--help)
            usage ;;
        *)
            echo "Unknown option: $1"; usage ;;
    esac
done

if [ -z "$LOGIN" ]; then
    echo "Error: --login is required"
    usage
fi

if [ ! -f "$ENV_FILE" ]; then
    echo "Error: env file not found: $ENV_FILE (run 'make deploy-env' first)"
    exit 1
fi

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

log()  { echo "[register-virtual-participant] $(date +%H:%M:%S) $*"; }
ok()   { echo "[register-virtual-participant] $(date +%H:%M:%S) OK: $*"; }
warn() { echo "[register-virtual-participant] $(date +%H:%M:%S) WARNING: $*"; }
fail() { echo "[register-virtual-participant] $(date +%H:%M:%S) FAIL: $*" >&2; exit 1; }

# Expands ${VAR} references the way the shell does when it sources the file, without
# evaluating anything else.
expand_refs() {
    local rest="$1" out="" name
    local re='^([^$]*)\$\{([A-Za-z_][A-Za-z0-9_]*)\}(.*)$'
    while [[ "$rest" =~ $re ]]; do
        name="${BASH_REMATCH[2]}"
        out+="${BASH_REMATCH[1]}${!name:-}"
        rest="${BASH_REMATCH[3]}"
    done
    printf '%s' "${out}${rest}"
}

# The docker .env references earlier keys (${VAR}) and carries trailing "# comments", so both
# are resolved as the shell would; single-quoted values stay literal.
load_dotenv_file() {
    local file="$1" line key value
    while IFS= read -r line || [[ -n "$line" ]]; do
        line="${line%$'\r'}"
        [[ -z "$line" ]] && continue
        [[ "$line" =~ ^[[:space:]]*# ]] && continue
        [[ "$line" != *"="* ]] && continue
        key="${line%%=*}"
        value="${line#*=}"
        key="$(echo "$key" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
        value="$(echo "$value" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
        if [[ "${value:0:1}" != "'" ]]; then
            [[ "${value:0:1}" == '"' ]] || value="${value%%[[:space:]]#*}"
            value="$(expand_refs "$value")"
        fi
        export "$key=$value"
    done < "$file"
}

normalize_string_value() {
    local value="$1"
    value="${value//\\\"/\"}"
    while [[ -n "$value" && ( "${value:0:1}" == '"' || "${value:0:1}" == "'" ) ]]; do
        value="${value:1}"
    done
    while [[ -n "$value" && ( "${value: -1}" == '"' || "${value: -1}" == "'" ) ]]; do
        value="${value::-1}"
    done
    echo "$value"
}

env_value() {
    normalize_string_value "${!1:-}"
}

urlencode() {
    jq -rn --arg s "$1" '$s|@uri'
}

# Vault url-decodes the HTTP path once and EDC stores the key under the encoded
# alias, so the segment has to be encoded twice to land on that logical name.
vault_url() {
    local alias="$1" api="$2"
    echo "${VAULT_ADDRESS%/}/v1/${VAULT_SECRET_MOUNT}/${api}/$(urlencode "$(urlencode "$alias")")"
}

http_status() { echo "$1" | tail -1; }
http_body()   { echo "$1" | sed '$d'; }

wait_for_url() {
    local name="$1" url="$2" elapsed=0 http_code
    log "Waiting for ${name} (${url})..."
    while true; do
        http_code=$(curl -sk -o /dev/null -w "%{http_code}" --max-time 3 "${url}" 2>/dev/null) || true
        if [ -n "$http_code" ] && [ "$http_code" != "000" ] && [ "$http_code" -lt 500 ]; then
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

# ---------------------------------------------------------------------------
# Configuration from the generated env files
# ---------------------------------------------------------------------------

load_dotenv_file "$ENV_FILE"
if [[ -f "$VAULT_SECRETS_FILE" ]]; then
    load_dotenv_file "$VAULT_SECRETS_FILE"
fi

PUBLIC_SCHEME="$(env_value PUBLIC_SCHEME)"
PUBLIC_SCHEME="${PUBLIC_SCHEME:-https}"
CONNECTOR_HOST="$(env_value CONNECTOR_HOST)"
IDENTITY_HUB_HOST="$(env_value IDENTITY_HUB_HOST)"
DASHBOARD_HOST="$(env_value DASHBOARD_HOST)"
IDENTITY_HUB_ADDRESS="$(env_value IDENTITY_HUB_ADDRESS)"
IDENTITY_HUB_ADDRESS="${IDENTITY_HUB_ADDRESS:-${PUBLIC_SCHEME}://${IDENTITY_HUB_HOST}}"
VAULT_ADDRESS="$(env_value VAULT_ADDRESS)"
VAULT_SECRET_MOUNT="$(env_value VAULT_SECRET_MOUNT)"
VAULT_SECRET_MOUNT="${VAULT_SECRET_MOUNT:-secret}"
VAULT_SERVICE_TOKEN="$(env_value VAULT_SERVICE_TOKEN)"
IDENTITY_HUB_SUPERUSER_KEY="$(env_value IDENTITY_HUB_SUPERUSER_KEY)"
# The management API takes Keycloak bearer tokens only; the provisioner signs in as the dashboard user.
PROVISIONER_USER="$(env_value DASHBOARD_USER_NAME)"
PROVISIONER_PASS="$(env_value DASHBOARD_USER_PASS)"
USER_CLIENT_ID="$(env_value USER_CLIENT_ID)"
USER_CLIENT_ID="${USER_CLIENT_ID:-data-space-users}"
DATASPACE_PROFILE="$(env_value DATASPACE_PROFILE)"
DATASPACE_PROFILE="${DATASPACE_PROFILE:-http-dsp-profile-2025-1}"
IS_VIRTUAL_CONNECTOR="$(env_value IS_VIRTUAL_CONNECTOR)"
KEYCLOAK_ADDRESS="$(env_value KEYCLOAK_ADDRESS)"
KEYCLOAK_ADMIN_USER="$(env_value KEYCLOAK_ADMIN_USER)"
KEYCLOAK_ADMIN_PASSWORD="$(env_value KEYCLOAK_ADMIN_PASSWORD)"
REALM_NAME="$(env_value REALM_NAME)"
REALM_NAME="${REALM_NAME:-Organizations}"
MAX_WAIT_SECONDS="$(env_value DATASPACE_MAX_WAIT_SECONDS)"
MAX_WAIT_SECONDS="${MAX_WAIT_SECONDS:-120}"
POLL_INTERVAL="$(env_value DATASPACE_POLL_INTERVAL_SECONDS)"
POLL_INTERVAL="${POLL_INTERVAL:-3}"

CONNECTOR_MGMT_URL="${PUBLIC_SCHEME}://${CONNECTOR_HOST}/api/management"
CONNECTOR_DSP_URL="${PUBLIC_SCHEME}://${CONNECTOR_HOST}/api/dsp"
IH_IDENTITY_URL="${IDENTITY_HUB_ADDRESS%/}/api/identity"
IH_CREDENTIALS_URL="${IDENTITY_HUB_ADDRESS%/}/api/credentials"
IH_STS_TOKEN_URL="${IDENTITY_HUB_ADDRESS%/}/api/sts/token"

DID="did:web:${IDENTITY_HUB_HOST}:${LOGIN}"
KEY_ID="${DID}#key-1"
STS_SECRET_ALIAS="${LOGIN}-sts-secret"
# Vault rejects the long DID-derived name, so key aliases use the login instead.
PUBLIC_KEY_ALIAS="${LOGIN}#key-1"
PRIVATE_KEY_ALIAS="${LOGIN}#key-1-private"
# The same vault names the data space hub gives portal-registered tenants.
TENANT_ISHARE_KEY_ALIAS="ishare-key-${LOGIN}"
TENANT_ISHARE_CERT_ALIAS="ishare-cert-${LOGIN}"
TENANT_ISHARE_PARTY_ID=""
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MGMT_CONTEXT='["https://w3id.org/edc/connector/management/v2"]'

# ---------------------------------------------------------------------------
# Management API token
# ---------------------------------------------------------------------------

# A provisioner token: the connector reads role=provisioner and the management-api:read /
# management-api:write scopes from it, which make configure-keycloak sets up in virtual mode.
management_token() {
    local response status token
    response=$(curl -sk -w "\n%{http_code}" \
        -X POST "${KEYCLOAK_ADDRESS%/}/realms/${REALM_NAME}/protocol/openid-connect/token" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        --data-urlencode "grant_type=password" \
        --data-urlencode "client_id=${USER_CLIENT_ID}" \
        --data-urlencode "username=${PROVISIONER_USER}" \
        --data-urlencode "password=${PROVISIONER_PASS}")
    status=$(http_status "$response")
    [ "$status" = "200" ] || fail "Provisioner sign-in as '${PROVISIONER_USER}' failed: HTTP ${status} - $(http_body "$response")"
    token=$(http_body "$response" | jq -r '.access_token // empty')
    [ -n "$token" ] || fail "Keycloak returned no access token for '${PROVISIONER_USER}'"
    local claims
    claims=$(printf '%s' "$token" | cut -d. -f2 | tr '_-' '/+' | awk '{ while (length($0) % 4) $0 = $0 "="; print }' | base64 -d 2>/dev/null)
    if [ "$(echo "$claims" | jq -r '.role // empty')" != "provisioner" ] \
        || ! echo "$claims" | jq -e '(.scope // "") | split(" ") | index("management-api:write")' >/dev/null; then
        fail "The token of '${PROVISIONER_USER}' carries no role=provisioner or no management-api:write scope - run 'make configure-keycloak' with is_virtual_connector: true"
    fi
    printf '%s' "$token"
}

# ---------------------------------------------------------------------------
# Preflight
# ---------------------------------------------------------------------------

phase_preflight() {
    log "=== Preflight ==="

    # Keycloak refuses usernames shorter than 3; the upper bound keeps the derived
    # vault aliases within what the vault accepts.
    if [ "${#LOGIN}" -lt 3 ] || [ "${#LOGIN}" -gt 64 ]; then
        fail "--login must be between 3 and 64 characters (got ${#LOGIN})"
    fi
    if ! [[ "$LOGIN" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]; then
        fail "--login '${LOGIN}' is not usable as a DID segment, vault key name and URL path segment"
    fi

    if [ -n "$TENANT_ISHARE_P12" ] && [ -n "$TENANT_ISHARE_KEY$TENANT_ISHARE_CERT" ]; then
        fail "Give --ishare-p12 or --ishare-key with --ishare-cert, not both"
    fi
    if [ -n "$TENANT_ISHARE_KEY$TENANT_ISHARE_CERT" ] && { [ -z "$TENANT_ISHARE_KEY" ] || [ -z "$TENANT_ISHARE_CERT" ]; }; then
        fail "--ishare-key and --ishare-cert go together"
    fi

    if [ "$IS_VIRTUAL_CONNECTOR" != "true" ]; then
        warn "IS_VIRTUAL_CONNECTOR is '${IS_VIRTUAL_CONNECTOR:-unset}' - this script provisions tenants on a virtual connector"
    fi

    [ -n "$CONNECTOR_HOST" ]             || fail "CONNECTOR_HOST is not set in ${ENV_FILE}"
    [ -n "$IDENTITY_HUB_HOST" ]          || fail "IDENTITY_HUB_HOST is not set in ${ENV_FILE}"
    [ -n "$VAULT_ADDRESS" ]              || fail "VAULT_ADDRESS is not set in ${ENV_FILE}"
    [ -n "$IDENTITY_HUB_SUPERUSER_KEY" ] || fail "IDENTITY_HUB_SUPERUSER_KEY is not set in ${ENV_FILE}"
    [ -n "$VAULT_SERVICE_TOKEN" ]        || fail "VAULT_SERVICE_TOKEN is not set - run 'make init-vault' (or 'make sync-vault') first"

    # A tenant without a Keycloak user cannot sign in to the dashboard at all, so
    # a virtual connector needs its own Keycloak - hence enable_identity_provider.
    if [ -z "$KEYCLOAK_ADDRESS" ] || [ -z "$KEYCLOAK_ADMIN_USER" ] || [ -z "$KEYCLOAK_ADMIN_PASSWORD" ]; then
        fail "Keycloak admin credentials missing from ${ENV_FILE}. Running a virtual connector requires your own Keycloak (enable_identity_provider: true) - each tenant needs a user there to sign in to the dashboard."
    fi
    [ -n "$PROVISIONER_USER" ] && [ -n "$PROVISIONER_PASS" ] \
        || fail "DASHBOARD_USER_NAME / DASHBOARD_USER_PASS missing from ${ENV_FILE} - the provisioner signs in with them"

    wait_for_url "connector management API" "${CONNECTOR_MGMT_URL%/}/"
    wait_for_url "Identity Hub" "${IDENTITY_HUB_ADDRESS%/}/api/check/health"

    MGMT_TOKEN=$(management_token)

    ok "Preflight passed for '${LOGIN}' (${DID})"
}

# ---------------------------------------------------------------------------
# Vault: per-tenant signing key pair
# ---------------------------------------------------------------------------

vault_read_key() {
    local alias="$1" response status
    response=$(curl -sk -w "\n%{http_code}" \
        "$(vault_url "$alias" data)" \
        -H "X-Vault-Token: ${VAULT_SERVICE_TOKEN}")
    status=$(http_status "$response")
    [ "$status" = "200" ] || return 1
    http_body "$response" | jq -r '.data.data.content // empty'
}

phase_provision_keys() {
    log "=== Provisioning key pair in Vault ==="

    # Re-runs must keep the existing pair: the Identity Hub already published the
    # matching public key, so overwriting the private key would break signing.
    local existing_public existing_private
    existing_public=$(vault_read_key "$PUBLIC_KEY_ALIAS" || true)
    existing_private=$(vault_read_key "$PRIVATE_KEY_ALIAS" || true)
    if [ -n "$existing_public" ] && [ -n "$existing_private" ]; then
        ok "Key pair for '${LOGIN}' already in Vault, reusing it"
        IH_PUBLIC_KEY_PEM="$existing_public"
        return 0
    fi

    local private_pem public_pem
    private_pem=$(openssl ecparam -name prime256v1 -genkey -noout)
    public_pem=$(printf '%s\n' "$private_pem" | openssl ec -pubout 2>/dev/null)
    [ -n "$private_pem" ] && [ -n "$public_pem" ] || fail "Failed to generate a key pair for '${LOGIN}'"

    local alias pem response status
    for alias in "$PUBLIC_KEY_ALIAS" "$PRIVATE_KEY_ALIAS"; do
        if [ "$alias" = "$PUBLIC_KEY_ALIAS" ]; then
            pem="$public_pem"
        else
            pem="$private_pem"
        fi
        response=$(curl -sk -w "\n%{http_code}" \
            -X POST "$(vault_url "$alias" data)" \
            -H "X-Vault-Token: ${VAULT_SERVICE_TOKEN}" \
            -H "Content-Type: application/json" \
            -d "$(jq -n --arg pem "$pem" '{data: {content: $pem}}')")
        status=$(http_status "$response")
        if [ "$status" = "200" ] || [ "$status" = "204" ]; then
            ok "Stored '${alias}' in Vault"
        else
            fail "Failed to store '${alias}' in Vault: HTTP ${status} - $(http_body "$response")"
        fi
    done

    IH_PUBLIC_KEY_PEM="$public_pem"
}

# ---------------------------------------------------------------------------
# iSHARE: the tenant's own identity (optional)
# ---------------------------------------------------------------------------

# The config PUT replaces the whole config, so a re-run without iSHARE options carries an
# identity stored earlier over instead of silently dropping it.
keep_existing_ishare_identity() {
    local response entries
    response=$(curl -sk -w "\n%{http_code}" \
        "${CONNECTOR_MGMT_URL}/v5beta/participants/${LOGIN}/config" \
        -H "Authorization: Bearer ${MGMT_TOKEN}")
    [ "$(http_status "$response")" = "200" ] || return 0
    # Entries arrive as a JSON-LD @json literal, bare or wrapped in @value.
    entries=$(http_body "$response" | jq -c '(.entries["@value"] // .entries // {})')
    TENANT_ISHARE_PARTY_ID=$(echo "$entries" | jq -r '.["ishare.client.id"] // empty')
    [ -n "$TENANT_ISHARE_PARTY_ID" ] || return 0
    TENANT_ISHARE_KEY_ALIAS=$(echo "$entries" | jq -r --arg d "$TENANT_ISHARE_KEY_ALIAS" '.["ishare.vault.key.secret"] // $d')
    TENANT_ISHARE_CERT_ALIAS=$(echo "$entries" | jq -r --arg d "$TENANT_ISHARE_CERT_ALIAS" '.["ishare.vault.cert.secret"] // $d')
    log "Keeping the existing iSHARE identity of '${LOGIN}' (party ${TENANT_ISHARE_PARTY_ID})"
}

phase_provision_ishare() {
    if [ -z "$TENANT_ISHARE_P12$TENANT_ISHARE_KEY" ]; then
        keep_existing_ishare_identity
        return 0
    fi
    log "=== Storing the tenant's iSHARE identity ==="

    local party_file args
    party_file=$(mktemp)
    args=(--env "$ENV_FILE" --key-alias "$TENANT_ISHARE_KEY_ALIAS" --cert-alias "$TENANT_ISHARE_CERT_ALIAS" --party-id-out "$party_file")
    if [ -n "$TENANT_ISHARE_P12" ]; then
        args+=(--p12 "$TENANT_ISHARE_P12")
    else
        args+=(--key "$TENANT_ISHARE_KEY" --cert "$TENANT_ISHARE_CERT")
    fi
    [ -z "$TENANT_ISHARE_CLIENT_ID" ] || args+=(--client-id "$TENANT_ISHARE_CLIENT_ID")

    if ! VAULT_SECRETS_FILE="$VAULT_SECRETS_FILE" bash "${SCRIPT_DIR}/upload-ishare-identity.sh" "${args[@]}"; then
        rm -f "$party_file"
        fail "The iSHARE identity for '${LOGIN}' was not stored - nothing else was changed"
    fi
    TENANT_ISHARE_PARTY_ID=$(cat "$party_file")
    rm -f "$party_file"
}

# ---------------------------------------------------------------------------
# Connector: participant context + config
# ---------------------------------------------------------------------------

phase_connector_context() {
    log "=== Creating connector participant context ==="

    # The connector auto-generates a GUID @id and 500s when both @id and
    # participantContextId are sent, so @id alone pins the context id.
    local body response status
    body=$(jq -n \
        --argjson context "$MGMT_CONTEXT" \
        --arg login "$LOGIN" \
        --arg did "$DID" \
        '{
            "@context": $context,
            "@type": "ParticipantContext",
            "@id": $login,
            "identity": $did,
            "properties": { "name": $did }
        }')

    response=$(curl -sk -w "\n%{http_code}" \
        -X POST "${CONNECTOR_MGMT_URL}/v5beta/participants" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer ${MGMT_TOKEN}" \
        -d "$body")
    status=$(http_status "$response")

    case "$status" in
        200|201|204) ok "Created connector participant context '${LOGIN}'" ;;
        409)         log "Connector participant context '${LOGIN}' already exists (409), skipping" ;;
        *)           fail "Failed to create connector participant context: HTTP ${status} - $(http_body "$response")" ;;
    esac

    log "Applying participant context config..."
    body=$(jq -n \
        --argjson context "$MGMT_CONTEXT" \
        --arg profile "$DATASPACE_PROFILE" \
        --arg did "$DID" \
        --arg sts_token_url "$IH_STS_TOKEN_URL" \
        --arg sts_secret_alias "$STS_SECRET_ALIAS" \
        --arg public_key_alias "$PUBLIC_KEY_ALIAS" \
        --arg private_key_alias "$PRIVATE_KEY_ALIAS" \
        --arg ishare_client_id "$TENANT_ISHARE_PARTY_ID" \
        --arg ishare_key_alias "$TENANT_ISHARE_KEY_ALIAS" \
        --arg ishare_cert_alias "$TENANT_ISHARE_CERT_ALIAS" \
        '{
            "@context": $context,
            "@type": "ParticipantContextConfig",
            "entries": ({
                "edc.dataspace.profiles": $profile,
                "edc.participant.id": $did,
                "edc.iam.sts.oauth.token.url": $sts_token_url,
                "edc.iam.sts.oauth.client.id": $did,
                "edc.iam.sts.oauth.client.secret.alias": $sts_secret_alias,
                "edc.transfer.proxy.token.verifier.publickey.alias": $public_key_alias,
                "edc.transfer.proxy.token.signer.privatekey.alias": $private_key_alias
            }
            # Public entries on purpose: they are vault names, not secrets, and privateEntries
            # need an AES key alias that a runtime without one answers with a 500.
            + (if $ishare_client_id == "" then {} else {
                "ishare.client.id": $ishare_client_id,
                "ishare.vault.key.secret": $ishare_key_alias,
                "ishare.vault.cert.secret": $ishare_cert_alias
            } end)),
            "privateEntries": {}
        }')

    response=$(curl -sk -w "\n%{http_code}" \
        -X PUT "${CONNECTOR_MGMT_URL}/v5beta/participants/${LOGIN}/config" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer ${MGMT_TOKEN}" \
        -d "$body")
    status=$(http_status "$response")

    case "$status" in
        200|201|204) ok "Applied config for '${LOGIN}'" ;;
        *)           fail "Failed to apply config for '${LOGIN}': HTTP ${status} - $(http_body "$response")" ;;
    esac
}

# ---------------------------------------------------------------------------
# Identity Hub: participant context
# ---------------------------------------------------------------------------

phase_identity_hub_context() {
    log "=== Creating Identity Hub participant context ==="

    # keyId must stay a DID URL - verifiers reject a token kid that is not one.
    # privateKeyAlias is a vault name. The hub generates the STS client secret
    # itself under the alias passed in additionalProperties.
    local body response status
    body=$(jq -n \
        --arg login "$LOGIN" \
        --arg did "$DID" \
        --arg key_id "$KEY_ID" \
        --arg private_key_alias "$PRIVATE_KEY_ALIAS" \
        --arg pem "$IH_PUBLIC_KEY_PEM" \
        --arg cred_endpoint "${IH_CREDENTIALS_URL}/v1/participants/${LOGIN}" \
        --arg dsp_endpoint "${CONNECTOR_DSP_URL%/}/${LOGIN}" \
        --arg sts_secret_alias "$STS_SECRET_ALIAS" \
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
                    "serviceEndpoint": $dsp_endpoint,
                    "id": "dsp"
                }
            ],
            "active": true,
            "participantContextId": $login,
            "did": $did,
            "keys": [
                {
                    "keyId": $key_id,
                    "privateKeyAlias": $private_key_alias,
                    "publicKeyPem": $pem
                }
            ],
            "additionalProperties": { "clientSecret": $sts_secret_alias }
        }')

    response=$(curl -sk -w "\n%{http_code}" \
        -X POST "${IH_IDENTITY_URL}/v1alpha/participants" \
        -H "Content-Type: application/json" \
        -H "x-api-key: ${IDENTITY_HUB_SUPERUSER_KEY}" \
        -d "$body")
    status=$(http_status "$response")

    case "$status" in
        200|201|204) ok "Created Identity Hub participant context '${LOGIN}'" ;;
        409)         log "Identity Hub participant context '${LOGIN}' already exists (409), skipping" ;;
        *)           fail "Failed to create Identity Hub participant context: HTTP ${status} - $(http_body "$response")" ;;
    esac
}

# ---------------------------------------------------------------------------
# Keycloak: tenant user
# ---------------------------------------------------------------------------

keycloak_admin_token() {
    local response status
    response=$(curl -sk -w "\n%{http_code}" \
        -X POST "${KEYCLOAK_ADDRESS%/}/realms/master/protocol/openid-connect/token" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        --data-urlencode "grant_type=password" \
        --data-urlencode "client_id=admin-cli" \
        --data-urlencode "username=${KEYCLOAK_ADMIN_USER}" \
        --data-urlencode "password=${KEYCLOAK_ADMIN_PASSWORD}")
    status=$(http_status "$response")
    if [ "$status" != "200" ]; then
        fail "Keycloak admin login failed: HTTP ${status} - $(http_body "$response")"
    fi
    http_body "$response" | jq -r '.access_token'
}

keycloak_user_id() {
    local token="$1"
    curl -sk -G "${KEYCLOAK_ADDRESS%/}/admin/realms/${REALM_NAME}/users" \
        --data-urlencode "username=${LOGIN}" \
        --data-urlencode "exact=true" \
        -H "Authorization: Bearer ${token}" | jq -r '.[0].id // empty'
}

phase_keycloak_user() {
    log "=== Creating Keycloak user (dashboard sign-in) ==="

    local token user_id
    token=$(keycloak_admin_token)
    user_id=$(keycloak_user_id "$token")
    if [ -n "$user_id" ]; then
        log "Keycloak user '${LOGIN}' already exists (${user_id}), skipping"
        return 0
    fi

    # This is the user the tenant signs in to the dashboard with. The dashboard
    # takes their context from the participant_context_id attribute; a token
    # without it cannot address the virtual connector's management paths.
    local body response status
    body=$(jq -n --arg login "$LOGIN" \
        '{
            username: $login,
            email: ($login + "@virtual-connector.local"),
            firstName: $login,
            lastName: "virtual-connector",
            enabled: true,
            emailVerified: true,
            attributes: { participant_context_id: [$login], edc_role: ["participant"] },
            requiredActions: ["UPDATE_PASSWORD"]
        }')

    response=$(curl -sk -w "\n%{http_code}" \
        -X POST "${KEYCLOAK_ADDRESS%/}/admin/realms/${REALM_NAME}/users" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer ${token}" \
        -d "$body")
    status=$(http_status "$response")
    case "$status" in
        200|201|204) ok "Created Keycloak user '${LOGIN}'" ;;
        409)         log "Keycloak user '${LOGIN}' already exists (409), skipping"; return 0 ;;
        *)           fail "Failed to create Keycloak user: HTTP ${status} - $(http_body "$response")" ;;
    esac

    user_id=$(keycloak_user_id "$token")
    [ -n "$user_id" ] || fail "Created Keycloak user '${LOGIN}' but could not read its id back"

    TEMP_PASSWORD=$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9')
    TEMP_PASSWORD="${TEMP_PASSWORD:0:20}"
    response=$(curl -sk -w "\n%{http_code}" \
        -X PUT "${KEYCLOAK_ADDRESS%/}/admin/realms/${REALM_NAME}/users/${user_id}/reset-password" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer ${token}" \
        -d "$(jq -n --arg p "$TEMP_PASSWORD" '{type: "password", value: $p, temporary: true}')")
    status=$(http_status "$response")
    case "$status" in
        200|204) ok "Set temporary password for '${LOGIN}'" ;;
        *)       fail "Failed to set password for '${LOGIN}': HTTP ${status} - $(http_body "$response")" ;;
    esac
}

# ---------------------------------------------------------------------------
# Removal
# ---------------------------------------------------------------------------

phase_remove() {
    log "=== Removing '${LOGIN}' ==="

    # Keycloak being unreachable must not strand the rest of the cleanup.
    local token user_id
    token=$( (keycloak_admin_token) || true )
    if [ -z "$token" ]; then
        warn "Could not authenticate against Keycloak - skipping user deletion"
    else
        user_id=$(keycloak_user_id "$token" || true)
        if [ -n "$user_id" ]; then
            curl -sk -o /dev/null -X DELETE \
                "${KEYCLOAK_ADDRESS%/}/admin/realms/${REALM_NAME}/users/${user_id}" \
                -H "Authorization: Bearer ${token}" || warn "Failed to delete Keycloak user ${user_id}"
            ok "Deleted Keycloak user '${LOGIN}'"
        else
            log "No Keycloak user '${LOGIN}' to delete"
        fi
    fi

    # Deleting the Identity Hub participant context drops its stored VCs too.
    curl -sk -o /dev/null -X DELETE \
        "${IH_IDENTITY_URL}/v1alpha/participants/${LOGIN}" \
        -H "x-api-key: ${IDENTITY_HUB_SUPERUSER_KEY}" || warn "Failed to delete Identity Hub participant context"
    ok "Deleted Identity Hub participant context '${LOGIN}'"

    local alias
    for alias in "$PUBLIC_KEY_ALIAS" "$PRIVATE_KEY_ALIAS"; do
        curl -sk -o /dev/null -X DELETE \
            "$(vault_url "$alias" metadata)" \
            -H "X-Vault-Token: ${VAULT_SERVICE_TOKEN}" || warn "Failed to delete vault key '${alias}'"
    done
    ok "Deleted vault key pair for '${LOGIN}'"

    for alias in "$TENANT_ISHARE_KEY_ALIAS" "$TENANT_ISHARE_CERT_ALIAS"; do
        curl -sk -o /dev/null -X DELETE \
            "$(vault_url "$alias" metadata)" \
            -H "X-Vault-Token: ${VAULT_SERVICE_TOKEN}" || warn "Failed to delete vault secret '${alias}'"
    done
    ok "Deleted any iSHARE identity stored for '${LOGIN}'"

    curl -sk -o /dev/null -X DELETE \
        "${CONNECTOR_MGMT_URL}/v5beta/participants/${LOGIN}" \
        -H "Authorization: Bearer ${MGMT_TOKEN}" || warn "Failed to delete connector participant context"
    ok "Deleted connector participant context '${LOGIN}'"

    log "'${LOGIN}' removed; the login is free to reuse"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

summary() {
    echo ""
    log "=========================================="
    log "  Participant '${LOGIN}' registered"
    log "=========================================="
    echo "  DID                    : ${DID}"
    echo "  participant context id : ${LOGIN}"
    echo "  DSP endpoint           : ${CONNECTOR_DSP_URL%/}/${LOGIN}/2025-1"
    echo "  STS secret alias       : ${STS_SECRET_ALIAS}"
    echo "  vault key aliases      : ${PUBLIC_KEY_ALIAS} , ${PRIVATE_KEY_ALIAS}"
    if [ -n "$TENANT_ISHARE_PARTY_ID" ]; then
        echo "  iSHARE party           : ${TENANT_ISHARE_PARTY_ID}"
        echo "  capability_url         : ${PUBLIC_SCHEME}://${CONNECTOR_HOST}/capabilities/${LOGIN}"
        echo "                           register this for the party in the Participant Registry"
    fi
    if [ -n "$DASHBOARD_HOST" ]; then
        echo "  dashboard              : ${PUBLIC_SCHEME}://${DASHBOARD_HOST}"
    fi
    if [ -n "${TEMP_PASSWORD:-}" ]; then
        echo ""
        echo "  Dashboard sign-in for this tenant (Keycloak realm ${REALM_NAME}):"
        echo "    username             : ${LOGIN}"
        echo "    temporary password   : ${TEMP_PASSWORD}"
        echo "  Hand these over out of band; Keycloak forces a change on first login."
    else
        echo ""
        echo "  The Keycloak user '${LOGIN}' already existed - the tenant signs in to the"
        echo "  dashboard with its existing password."
    fi
    echo ""
    echo "  Next: the participant requests Verifiable Credentials through the Data Space"
    echo "  Portal. Until those are issued, DSP requests for this context fail verification."
    echo ""
}

main() {
    log "=========================================="
    log "  Virtual Connector Participant Registration"
    log "  Login: ${LOGIN}"
    log "  Env:   ${ENV_FILE}"
    log "=========================================="

    phase_preflight

    if [ "$REMOVE" = true ]; then
        phase_remove
        return 0
    fi

    phase_provision_keys
    phase_provision_ishare
    phase_connector_context
    phase_identity_hub_context
    phase_keycloak_user
    summary
}

main "$@"
