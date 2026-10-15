#!/bin/bash

#
# Dataspace Verification Script
#
# Verifies that a dataspace initialized by init-identity-hub is healthy:
#   - Checks that Verifiable Credentials are stored in each Identity Hub
#   - Checks that the DID document is published with valid (non-localhost) service endpoints
#
# Uses the same config directory as init-identity-hub.
#
# Usage:
#   ./verify-identity-hub --config <config-dir>
#   ./verify-identity-hub --config <config-dir> --participant consumer
#   e.g. ./verify-identity-hub --config ./.generated/dataspace-config
# Config directory must contain:
#   dataspace.json      - global settings (data-space-hub URL, timeouts)
#   participants/*.json - one file per participant
#
# Every URL is used verbatim and every endpoint is called, so run this where the
# dataspace is addressed as its participants address it. Nothing to set per env.
#

set -euo pipefail

# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

CONFIG_DIR=""
SINGLE_PARTICIPANT=""
VERBOSE=false
EXIT_CODE=0

usage() {
    echo "Usage: $0 --config <config-dir> [--participant <name>] [--verbose]"
    echo ""
    echo "Options:"
    echo "  --config <dir>          Path to config directory (required, same as init-identity-hub)"
    echo "  --participant <name>    Only verify a single participant (matches filename without .json)"
    echo "  --verbose               Show full API responses"
    exit 1
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --config)
            CONFIG_DIR="$2"; shift 2 ;;
        --participant)
            SINGLE_PARTICIPANT="$2"; shift 2 ;;
        --verbose)
            VERBOSE=true; shift ;;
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
# Helpers
# ---------------------------------------------------------------------------

log()  { echo "[verify-identity-hub] $(date +%H:%M:%S) $*"; }
ok()   { echo "[verify-identity-hub] $(date +%H:%M:%S) ✅ $*"; }
warn() { echo "[verify-identity-hub] $(date +%H:%M:%S) ⚠️  $*"; }
fail_check() { echo "[verify-identity-hub] $(date +%H:%M:%S) ❌ $*"; EXIT_CODE=1; }

base64_encode() {
    # `base64 -w0` is GNU-only; this works on macOS too.
    printf '%s' "$1" | base64 | tr -d '\n'
}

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

# Service endpoints are read by *other* participants: reject a host only for what
# it can never mean to them, and settle the rest by calling it. Matching is on the
# exact host — `localhost-proxy.example.org` is a perfectly good endpoint.

# Resolves everywhere but points at the caller: the one break a call cannot catch.
is_loopback_only_host() {
    case "$1" in
        localhost|127.*|::1|\[::1\]) return 0 ;;
        *)                           return 1 ;;
    esac
}

# Single-label host = Docker service name; only a sibling container reaches it.
is_container_only_host() {
    case "$1" in
        *.*|"") return 1 ;;
        *)      return 0 ;;
    esac
}

# Any status proves the host resolved and something answered (401/404/405 are
# normal here); no answer at all — curl's 000 — is the only failure.
http_status() {
    local url="$1" code
    code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 10 "$url" 2>/dev/null) || true
    printf '%s' "${code:-000}"
}

# ---------------------------------------------------------------------------
# Global settings
# ---------------------------------------------------------------------------

DSH_URL=$(jq -r '.data_space_hub.url // empty' "$CONFIG_DIR/dataspace.json")

# ---------------------------------------------------------------------------
# Verify Data Space Hub reachability via /.well-known/did.json
# ---------------------------------------------------------------------------

verify_data_space_hub() {
    local dsh_url="$DSH_URL"

    if [ -z "$dsh_url" ] || [ "$dsh_url" = "null" ]; then
        warn "data_space_hub.url not set in dataspace.json — skipping DID document check"
        return
    fi

    log "--- Verifying Data Space Hub ---"
    log "Checking /.well-known/did.json at ${dsh_url}..."

    local did_url="${dsh_url%/}/.well-known/did.json"
    local did_response did_status did_body

    did_response=$(curl -sk -w "\n%{http_code}" \
        --max-time 10 \
        "${did_url}" 2>/dev/null) || true
    did_status=$(echo "$did_response" | tail -1)
    did_body=$(echo "$did_response" | sed '$d')

    if [ "$did_status" = "200" ]; then
        local did_id
        did_id=$(echo "$did_body" | jq -r '.id // empty' 2>/dev/null || echo "")
        if [ -n "$did_id" ]; then
            ok "Data Space Hub: DID document reachable (id: ${did_id})"
        else
            warn "Data Space Hub: /.well-known/did.json returned 200 but no 'id' field found"
        fi
        if [ "$VERBOSE" = true ]; then
            echo "$did_body" | jq '.' 2>/dev/null || echo "$did_body"
        fi
    elif [ "$did_status" = "000" ]; then
        fail_check "Data Space Hub: UNREACHABLE at ${dsh_url} — DID documents cannot be resolved, DCP auth will fail for all participants"
    else
        fail_check "Data Space Hub: /.well-known/did.json returned HTTP ${did_status} (expected 200)"
        if [ "$VERBOSE" = true ]; then
            echo "$did_body"
        fi
    fi

    echo ""
}

# ---------------------------------------------------------------------------
# Verify the connector's catalog proxy can query the Federated Catalog
# ---------------------------------------------------------------------------

FC_URL=$(jq -r '.federated_catalog.url // empty' "$CONFIG_DIR/dataspace.json")
FC_API_KEY=$(jq -r '.federated_catalog.api_key // empty' "$CONFIG_DIR/dataspace.json")

# The connector forwards the dashboard's catalog requests with CATALOG_API_KEY; a refused key
# surfaces in the dashboard only as "Insufficient permissions".
verify_federated_catalog() {
    if [ -z "$FC_URL" ] || [[ "$FC_URL" == *example.org* ]] || [[ "$FC_URL" == *"<"* ]]; then
        warn "federated_catalog_address not set — skipping the catalog check"
        return
    fi

    log "--- Verifying Federated Catalog access ---"
    local fc_status
    fc_status=$(curl -sk -o /dev/null -w "%{http_code}" --max-time 15 \
        -X POST "${FC_URL%/}/api/catalog/v4/catalogs/request" \
        -H "Content-Type: application/json" \
        -H "x-api-key: ${FC_API_KEY}" \
        -d '{"@context":{"@vocab":"https://w3id.org/edc/v0.0.1/ns/"},"@type":"QuerySpec","limit":1}' 2>/dev/null) || true

    case "$fc_status" in
        200) ok "Federated Catalog: accepts CATALOG_API_KEY" ;;
        401|403)
            if [ -z "$FC_API_KEY" ] || [[ "$FC_API_KEY" == CHANGE_ME* || "$FC_API_KEY" == PROVIDED_BY_DATA_SPACE ]]; then
                fail_check "Federated Catalog: catalog_api_key is not set (HTTP ${fc_status}) — the dashboard's catalog browser shows 'Insufficient permissions' until it is set; the key is provided by the data space"
            else
                fail_check "Federated Catalog: refused CATALOG_API_KEY (HTTP ${fc_status}) — ask the data space for the current key"
            fi ;;
        000) fail_check "Federated Catalog: UNREACHABLE at ${FC_URL}" ;;
        *)   fail_check "Federated Catalog: catalog query returned HTTP ${fc_status} (expected 200)" ;;
    esac

    echo ""
}

# ---------------------------------------------------------------------------
# Verify a single participant
# ---------------------------------------------------------------------------

verify_participant() {
    local config_file="$1"
    local name
    name=$(basename "$config_file" .json)

    log "--- Verifying participant: ${name} ---"

    # Read participant config
    local did participant_context_id ih_identity_url ih_api_key

    did=$(jq -r '.did' "$config_file")
    participant_context_id=$(jq -r '.participant_context_id' "$config_file")
    if [ -z "$participant_context_id" ] || [ "$participant_context_id" = "null" ]; then
        fail_check "${name}: participant_context_id is required in ${config_file}"
        return
    fi
    ih_identity_url=$(jq -r '.identity_hub.identity_api_url' "$config_file")
    ih_api_key=$(jq -r '.identity_hub.api_key' "$config_file")


    # ----- Check 1: Verifiable Credentials in Identity Hub -----

    log "Checking VCs for ${name} in Identity Hub..."

    local vc_response vc_status vc_body
    vc_response=$(curl -sk -w "\n%{http_code}" \
        --max-time 10 \
        "${ih_identity_url}/v1alpha/participants/${participant_context_id}/credentials" \
        -H "x-api-key: ${ih_api_key}" 2>/dev/null) || true
    vc_status=$(echo "$vc_response" | tail -1)
    vc_body=$(echo "$vc_response" | sed '$d')

    if [ "$vc_status" = "200" ]; then
        local vc_count
        vc_count=$(echo "$vc_body" | jq 'if type == "array" then length else 0 end' 2>/dev/null || echo "0")

        if [ "$vc_count" -gt 0 ]; then
            ok "${name}: Found ${vc_count} credential(s) in Identity Hub"

            # List credential types
            local vc_types
            vc_types=$(echo "$vc_body" | jq -r '
                if type == "array" then
                    [.[] | .verifiableCredential.credential.type // .credentialStatus // "unknown"] | flatten | unique | join(", ")
                else
                    "unknown"
                end' 2>/dev/null || echo "unknown")
            log "  Credential types: ${vc_types}"

            if [ "$VERBOSE" = true ]; then
                echo "$vc_body" | jq '.' 2>/dev/null || echo "$vc_body"
            fi
        elif [ "$(jq -r '.credentials_expected' "$config_file")" = "false" ]; then
            ok "${name}: no credentials, as expected - the seed context of a virtual connector is a placeholder; each tenant requests its own"
        else
            fail_check "${name}: No credentials found in Identity Hub (empty response)"
        fi
    elif [ "$vc_status" = "000" ]; then
        fail_check "${name}: Identity Hub identity API unreachable at ${ih_identity_url}"
    else
        fail_check "${name}: Identity Hub credentials query failed (HTTP ${vc_status})"
        if [ "$VERBOSE" = true ]; then
            echo "$vc_body"
        fi
    fi

    # ----- Check 2: DID document published and service endpoints valid -----

    log "Checking DID document for ${name} in Identity Hub..."

    local did_response did_status did_body
    did_response=$(curl -sk -w "\n%{http_code}" \
        --max-time 10 \
        "${ih_identity_url}/v1alpha/participants/${participant_context_id}/dids/query" \
        -H "x-api-key: ${ih_api_key}" \
        -H "Content-Type: application/json" \
        -d '{}' 2>/dev/null) || true
    did_status=$(echo "$did_response" | tail -1)
    did_body=$(echo "$did_response" | sed '$d')

    if [ "$did_status" = "000" ]; then
        fail_check "${name}: Identity Hub identity API unreachable at ${ih_identity_url}"
    elif [ "$did_status" != "200" ]; then
        fail_check "${name}: DID document query failed (HTTP ${did_status})"
    else
        # Find the DID document matching the participant's DID (skip super-user etc.)
        local participant_did_doc
        participant_did_doc=$(echo "$did_body" | jq -r --arg did "$did" '.[] | select(.id == $did)' 2>/dev/null || echo "")

        if [ -z "$participant_did_doc" ]; then
            fail_check "${name}: DID document for '${did}' not found in Identity Hub"
        else
            ok "${name}: DID document found in Identity Hub"

            if [ "$VERBOSE" = true ]; then
                echo "$participant_did_doc" | jq '.' 2>/dev/null || echo "$participant_did_doc"
            fi

            # The two rules are not redundant with the call: a loopback or
            # container-only endpoint answers it too, just for the wrong caller.
            local svc_id svc_url svc_host svc_status
            while IFS=$'\t' read -r svc_id svc_url; do
                [ -n "$svc_url" ] || continue
                svc_host=$(url_host "$svc_url")

                if is_loopback_only_host "$svc_host"; then
                    fail_check "${name}: ${svc_id} → ${svc_url} — a loopback host points every counterparty back at itself"
                    continue
                fi

                if is_container_only_host "$svc_host"; then
                    fail_check "${name}: ${svc_id} → ${svc_url} — '${svc_host}' is a bare container name, reachable only from a sibling container"
                    continue
                fi

                svc_status=$(http_status "$svc_url")
                if [ "$svc_status" = "000" ]; then
                    fail_check "${name}: ${svc_id} → ${svc_url} — no answer: the host does not resolve, or nothing is listening on it"
                else
                    ok "${name}: ${svc_id} → ${svc_url} answers (HTTP ${svc_status})"
                fi
            done <<< "$(echo "$participant_did_doc" | jq -r '.service[]? | "\(.id)\t\(.serviceEndpoint)"' 2>/dev/null || echo "")"

            # Check there is at least a CredentialService and a ProtocolEndpoint
            local cred_svc
            cred_svc=$(echo "$participant_did_doc" | jq -r '.service[]? | select(.type == "CredentialService") | .serviceEndpoint' 2>/dev/null || echo "")
            local dsp_svc
            dsp_svc=$(echo "$participant_did_doc" | jq -r '.service[]? | select(.type == "ProtocolEndpoint") | .serviceEndpoint' 2>/dev/null || echo "")

            if [ -z "$cred_svc" ]; then
                fail_check "${name}: DID document is missing a 'CredentialService' endpoint"
            else
                log "  CredentialService: ${cred_svc}"
            fi

            if [ -z "$dsp_svc" ]; then
                warn "${name}: DID document has no 'ProtocolEndpoint' (DSP) — may be intentional for this participant"
            else
                log "  ProtocolEndpoint:  ${dsp_svc}"
            fi
        fi
    fi

    echo ""
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
    log "=========================================="
    log "  Dataspace Verification"
    log "  Config: ${CONFIG_DIR}"
    if [ -n "$SINGLE_PARTICIPANT" ]; then
        log "  Participant: ${SINGLE_PARTICIPANT}"
    fi
    log "=========================================="
    echo ""

    verify_data_space_hub
    verify_federated_catalog

    if [ -n "$SINGLE_PARTICIPANT" ]; then
        local config_file="$CONFIG_DIR/participants/${SINGLE_PARTICIPANT}.json"
        if [ ! -f "$config_file" ]; then
            echo "Error: Participant config not found: $config_file"
            exit 1
        fi
        verify_participant "$config_file"
    else
        for config_file in "$CONFIG_DIR"/participants/*.json; do
            [ -f "$config_file" ] || continue
            verify_participant "$config_file"
        done
    fi

    log "=========================================="
    if [ "$EXIT_CODE" -eq 0 ]; then
        log "  ✅ All checks passed!"
    else
        log "  ❌ Some checks failed — review output above"
    fi
    log "=========================================="

    exit "$EXIT_CODE"
}

main "$@"
