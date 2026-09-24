#!/bin/bash

#
# iSHARE identity upload
#
# Validates a CA-issued iSHARE private key and certificate chain and stores both in
# Vault (KV v2, {content: <pem>}), where the connector reads them.
#
# By default it stores the runtime's own identity, under the aliases the connector is
# configured with (ISHARE_VAULT_KEY_SECRET / ISHARE_VAULT_CERT_SECRET).
# register-virtual-participant.sh calls it with a tenant's aliases instead.
#
# Nothing is written unless the material would pass the Participant Registry: an RSA key
# of at least 2048 bits that belongs to the leaf certificate, a certificate that is
# currently valid, and a party id equal to the leaf's subject serialNumber - the value the
# registry compares client_id against.
#
# Usage:
#   ./upload-ishare-identity.sh --p12 cert.p12
#   ./upload-ishare-identity.sh --key key.pem --cert chain.pem
#   ./upload-ishare-identity.sh --p12 cert.p12 --dry-run
#
# Passwords come from the environment, never the command line: ISHARE_P12_PASSWORD for the
# bundle (prompted for when unset on a terminal), ISHARE_KEY_PASSWORD for an encrypted
# PEM key.
#

set -euo pipefail

# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

ENV_FILE="./.env"
VAULT_SECRETS_FILE="${VAULT_SECRETS_FILE:-./secrets/vault.secrets}"
P12=""
KEY_PEM=""
CERT_PEM=""
CLIENT_ID=""
KEY_ALIAS=""
CERT_ALIAS=""
PARTY_ID_OUT=""
DRY_RUN=false

usage() {
    echo "Usage: $0 (--p12 <file> | --key <pem> --cert <pem>) [options]"
    echo ""
    echo "Options:"
    echo "  --p12 <file>          PKCS#12 bundle (.p12 / .pfx) as issued by the CA"
    echo "  --key <pem>           private key, PEM (PKCS#1 or PKCS#8)"
    echo "  --cert <pem>          certificate chain, PEM, in any order"
    echo "  --client-id <eori>    party id - only for a certificate without a subject serialNumber"
    echo "  --key-alias <name>    Vault name for the key   (default: ISHARE_VAULT_KEY_SECRET)"
    echo "  --cert-alias <name>   Vault name for the chain (default: ISHARE_VAULT_CERT_SECRET)"
    echo "  --party-id-out <file> write the resolved party id to <file> (used by register-virtual-participant.sh)"
    echo "  --env <file>          env file (default: ./.env)"
    echo "  --dry-run             validate and report, write nothing"
    exit 1
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --p12)          P12="$2"; shift 2 ;;
        --key)          KEY_PEM="$2"; shift 2 ;;
        --cert)         CERT_PEM="$2"; shift 2 ;;
        --client-id)    CLIENT_ID="$2"; shift 2 ;;
        --key-alias)    KEY_ALIAS="$2"; shift 2 ;;
        --cert-alias)   CERT_ALIAS="$2"; shift 2 ;;
        --party-id-out) PARTY_ID_OUT="$2"; shift 2 ;;
        --env)          ENV_FILE="$2"; shift 2 ;;
        --dry-run)      DRY_RUN=true; shift ;;
        -h|--help)      usage ;;
        *)              echo "Unknown option: $1"; usage ;;
    esac
done

if [ -n "$P12" ]; then
    if [ -n "$KEY_PEM" ] || [ -n "$CERT_PEM" ]; then
        echo "Error: give either --p12 or --key and --cert, not both"
        usage
    fi
elif [ -z "$KEY_PEM" ] || [ -z "$CERT_PEM" ]; then
    echo "Error: give --p12, or both --key and --cert"
    usage
fi

if [ ! -f "$ENV_FILE" ]; then
    echo "Error: env file not found: $ENV_FILE (run 'make deploy-env' first)"
    exit 1
fi

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

log()  { echo "[upload-ishare-identity] $(date +%H:%M:%S) $*"; }
ok()   { echo "[upload-ishare-identity] $(date +%H:%M:%S) OK: $*"; }
warn() { echo "[upload-ishare-identity] $(date +%H:%M:%S) WARNING: $*"; }
fail() { echo "[upload-ishare-identity] $(date +%H:%M:%S) FAIL: $*" >&2; exit 1; }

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

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

load_dotenv_file "$ENV_FILE"
if [[ -f "$VAULT_SECRETS_FILE" ]]; then
    load_dotenv_file "$VAULT_SECRETS_FILE"
fi

VAULT_ADDRESS="$(env_value VAULT_ADDRESS)"
VAULT_SECRET_MOUNT="$(env_value VAULT_SECRET_MOUNT)"
VAULT_SECRET_MOUNT="${VAULT_SECRET_MOUNT:-secret}"
VAULT_SERVICE_TOKEN="$(env_value VAULT_SERVICE_TOKEN)"

KEY_ALIAS="${KEY_ALIAS:-$(env_value ISHARE_VAULT_KEY_SECRET)}"
KEY_ALIAS="${KEY_ALIAS:-ishare-private-key}"
CERT_ALIAS="${CERT_ALIAS:-$(env_value ISHARE_VAULT_CERT_SECRET)}"
CERT_ALIAS="${CERT_ALIAS:-ishare-certificate-chain}"
CONFIGURED_CLIENT_ID="$(env_value ISHARE_CLIENT_ID)"

umask 077
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# ---------------------------------------------------------------------------
# Material
# ---------------------------------------------------------------------------

read_p12_password() {
    if [ -z "${ISHARE_P12_PASSWORD+x}" ] && [ -t 0 ]; then
        read -r -s -p "Password for ${P12} (empty if none): " ISHARE_P12_PASSWORD
        echo
    fi
    export ISHARE_P12_PASSWORD="${ISHARE_P12_PASSWORD:-}"
}

phase_extract() {
    log "=== Reading the key and certificate chain ==="
    export ISHARE_KEY_PASSWORD="${ISHARE_KEY_PASSWORD:-}"

    local key_src chain_src
    if [ -n "$P12" ]; then
        [ -f "$P12" ] || fail "File not found: ${P12}"
        read_p12_password
        # OpenSSL 3 needs -legacy for the RC2-40 bundles most CAs still issue; 1.1 rejects the flag.
        if ! openssl pkcs12 -in "$P12" -passin env:ISHARE_P12_PASSWORD -nodes -out "$WORK/bundle.pem" 2>/dev/null \
            && ! openssl pkcs12 -legacy -in "$P12" -passin env:ISHARE_P12_PASSWORD -nodes -out "$WORK/bundle.pem" 2>/dev/null; then
            fail "Could not open ${P12} - wrong password (ISHARE_P12_PASSWORD), or not a .p12/.pfx file"
        fi
        key_src="$WORK/bundle.pem"
        chain_src="$WORK/bundle.pem"
    else
        [ -f "$KEY_PEM" ]  || fail "File not found: ${KEY_PEM}"
        [ -f "$CERT_PEM" ] || fail "File not found: ${CERT_PEM}"
        key_src="$KEY_PEM"
        chain_src="$CERT_PEM"
    fi

    # The connector parses the key with PKCS8EncodedKeySpec, so a PKCS#1 key is re-encoded
    # rather than passed through.
    openssl pkey -in "$key_src" -passin env:ISHARE_KEY_PASSWORD -out "$WORK/key.pem" 2>/dev/null \
        || fail "Could not read the private key - if it is encrypted, set ISHARE_KEY_PASSWORD"
    openssl rsa -in "$WORK/key.pem" -check -noout >/dev/null 2>&1 \
        || fail "iSHARE requires an RSA key (the client assertion is signed with RS256)"
    local bits
    bits=$(openssl rsa -in "$WORK/key.pem" -noout -text 2>/dev/null | sed -n 's/.*Private-Key: (\([0-9]*\) bit.*/\1/p' | head -1)
    [ "${bits:-0}" -ge 2048 ] || fail "The RSA key is ${bits:-?} bits; at least 2048 are required"

    CERT_COUNT=$(awk -v dir="$WORK" '
        /-----BEGIN CERTIFICATE-----/ { n++; f = dir "/cert-" n ".pem"; inside = 1 }
        inside { print > f }
        /-----END CERTIFICATE-----/ { inside = 0; close(f) }
        END { print n + 0 }' "$chain_src")
    [ "$CERT_COUNT" -gt 0 ] || fail "No PEM certificate found in the certificate chain"
    ok "RSA ${bits}-bit key, ${CERT_COUNT} certificate(s)"
}

phase_validate() {
    log "=== Validating ==="

    # x5c is leaf-first; a chain in any other order is reordered rather than rejected.
    local own i leaf=""
    own=$(openssl pkey -in "$WORK/key.pem" -pubout 2>/dev/null)
    for i in $(seq 1 "$CERT_COUNT"); do
        if [ "$(openssl x509 -in "$WORK/cert-$i.pem" -noout -pubkey 2>/dev/null)" = "$own" ]; then
            leaf="$WORK/cert-$i.pem"
            break
        fi
    done
    [ -n "$leaf" ] || fail "None of the certificates matches the private key - they are not from the same issuance"

    cat "$leaf" > "$WORK/chain.pem"
    for i in $(seq 1 "$CERT_COUNT"); do
        [ "$WORK/cert-$i.pem" = "$leaf" ] || cat "$WORK/cert-$i.pem" >> "$WORK/chain.pem"
    done

    NOT_AFTER=$(openssl x509 -in "$leaf" -noout -enddate | cut -d= -f2)
    openssl x509 -in "$leaf" -noout -checkend 0 >/dev/null || fail "The certificate expired on ${NOT_AFTER}"
    local not_before
    not_before=$(openssl x509 -in "$leaf" -noout -startdate | cut -d= -f2)
    [ "$(date -d "$not_before" +%s)" -le "$(date +%s)" ] || fail "The certificate is not valid before ${not_before}"

    SUBJECT=$(openssl x509 -in "$leaf" -noout -subject -nameopt RFC2253 | sed 's/^subject=//')
    local serial
    serial=$(openssl x509 -in "$leaf" -noout -subject -nameopt multiline \
        | sed -n 's/^[[:space:]]*serialNumber[[:space:]]*= //p' | head -1)

    # The party id is the leaf's subject serialNumber - the copy the registry verifies.
    if [ -n "$serial" ]; then
        if [ -n "$CLIENT_ID" ] && [ "$CLIENT_ID" != "$serial" ]; then
            fail "The certificate identifies party '${serial}', not '${CLIENT_ID}' - the Participant Registry checks client_id against the subject serialNumber"
        fi
        PARTY_ID="$serial"
    elif [ -n "$CLIENT_ID" ]; then
        PARTY_ID="$CLIENT_ID"
    else
        fail "The certificate carries no subject serialNumber, so the party id cannot be read from it - pass --client-id <EORI>"
    fi
    ok "Party ${PARTY_ID}, valid until ${NOT_AFTER}"
}

# ---------------------------------------------------------------------------
# Vault
# ---------------------------------------------------------------------------

vault_write() {
    local alias="$1" file="$2" response status
    # Piped rather than passed as an argument, so the key never shows up in the process list.
    response=$(jq -n --rawfile pem "$file" '{data: {content: $pem}}' \
        | curl -sk -w "\n%{http_code}" -X POST "$(vault_url "$alias" data)" \
            -H "X-Vault-Token: ${VAULT_SERVICE_TOKEN}" \
            -H "Content-Type: application/json" \
            --data-binary @-)
    status=$(http_status "$response")
    if [ "$status" != "200" ] && [ "$status" != "204" ]; then
        warn "Vault answered HTTP ${status} for '${alias}': $(http_body "$response")"
        return 1
    fi
}

vault_delete() {
    curl -sk -o /dev/null -X DELETE "$(vault_url "$1" metadata)" \
        -H "X-Vault-Token: ${VAULT_SERVICE_TOKEN}" || true
}

phase_store() {
    if [ "$DRY_RUN" = true ]; then
        log "=== Dry run: nothing written ==="
        return 0
    fi
    log "=== Storing in Vault ==="
    [ -n "$VAULT_ADDRESS" ]       || fail "VAULT_ADDRESS is not set in ${ENV_FILE}"
    [ -n "$VAULT_SERVICE_TOKEN" ] || fail "VAULT_SERVICE_TOKEN is not set - initialize Vault first"

    vault_write "$KEY_ALIAS" "$WORK/key.pem" || fail "Could not store the private key"
    # A key without its chain signs nothing the registry accepts, so a half-written pair is undone.
    if ! vault_write "$CERT_ALIAS" "$WORK/chain.pem"; then
        vault_delete "$KEY_ALIAS"
        fail "Could not store the certificate chain; the private key was removed again"
    fi
    ok "Stored '${KEY_ALIAS}' and '${CERT_ALIAS}'"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

summary() {
    echo ""
    echo "  party id      : ${PARTY_ID}"
    echo "  subject       : ${SUBJECT}"
    echo "  valid until   : ${NOT_AFTER}"
    echo "  chain         : ${CERT_COUNT} certificate(s), leaf first"
    echo "  vault aliases : ${KEY_ALIAS} (key), ${CERT_ALIAS} (chain)"
    if [ -z "$PARTY_ID_OUT" ] && [ "$PARTY_ID" != "$CONFIGURED_CLIENT_ID" ]; then
        echo ""
        echo "  The connector is configured as party '${CONFIGURED_CLIENT_ID:-unset}'. Set the iSHARE client id"
        echo "  and PR iss to ${PARTY_ID} (ISHARE_CLIENT_ID / ISHARE_PR_ISS in .env, or ishare_client_id /"
        echo "  ishare_pr_iss in vars/shared_vars.yaml) - the registry rejects any other value."
    fi
    echo ""
}

main() {
    phase_extract
    phase_validate
    phase_store
    if [ -n "$PARTY_ID_OUT" ]; then
        printf '%s' "$PARTY_ID" > "$PARTY_ID_OUT"
    fi
    summary
}

main "$@"
