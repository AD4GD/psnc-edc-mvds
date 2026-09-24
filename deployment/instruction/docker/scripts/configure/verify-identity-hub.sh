#!/bin/bash

#
# Dataspace Verification Script
#
# Verifies that a dataspace initialized by init-identity-hub is healthy:
#   - Checks that the participant context exists and Verifiable Credentials are stored in it
#   - Checks that the DID document is published with valid (non-localhost) service endpoints
#     and carries the signing key held in Vault
#   - Checks what other participants call: the DSP endpoint and the iSHARE /capabilities token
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

urlencode() {
    jq -rn --arg s "$1" '$s|@uri'
}

vault_read() {
    local vault_addr="$1" vault_token="$2" alias="$3" response
    response=$(curl -sk -w "\n%{http_code}" --max-time 10 \
        "${vault_addr%/}/v1/secret/data/$(urlencode "$(urlencode "$alias")")" \
        -H "X-Vault-Token: ${vault_token}" 2>/dev/null) || return 1
    [ "$(echo "$response" | tail -1)" = "200" ] || return 1
    echo "$response" | sed '$d' | jq -r '.data.data.content // empty'
}

# x and y of a P-256 public key PEM as base64url, the form a DID document's publicKeyJwk carries.
jwk_xy_of() {
    local der
    der=$(printf '%s\n' "$1" | openssl pkey -pubin -outform DER 2>/dev/null | base64 | tr -d '\n')
    printf '%s' "$der" | base64 -d | tail -c 64 | head -c 32 | base64 | tr '+/' '-_' | tr -d '=\n'
    printf ' '
    printf '%s' "$der" | base64 -d | tail -c 32 | base64 | tr '+/' '-_' | tr -d '=\n'
}

# Payload of a JWT, decoded.
jwt_payload() {
    local p
    p=$(printf '%s' "$1" | cut -d. -f2 | tr '_-' '/+')
    while [ $(( ${#p} % 4 )) -ne 0 ]; do p="${p}="; done
    printf '%s' "$p" | base64 -d 2>/dev/null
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

    # ----- Check 0: the participant context exists -----
    # Checked on its own: for an unknown context the credentials query below answers 200 [].

    local pc_status
    pc_status=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 10 \
        "${ih_identity_url}/v1alpha/participants/${participant_context_id}" \
        -H "x-api-key: ${ih_api_key}" 2>/dev/null) || true
    case "$pc_status" in
        200) ok "${name}: participant context '${participant_context_id}' exists in the Identity Hub" ;;
        404) fail_check "${name}: participant context '${participant_context_id}' does not exist in the Identity Hub - run 'make init-identity-hub'" ;;
        401|403) fail_check "${name}: the Identity Hub refused the super-user API key (HTTP ${pc_status})" ;;
        *) fail_check "${name}: reading participant context '${participant_context_id}' answered HTTP ${pc_status:-000}" ;;
    esac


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

            # Counterparties verify STS tokens with the published key, so it must be the pair in Vault.
            local vault_addr vault_token private_alias public_alias vault_public published_xy private_status
            vault_addr=$(jq -r '.identity_hub.vault_address // empty' "$config_file")
            vault_token=$(jq -r '.identity_hub.vault_token // empty' "$config_file")
            private_alias=$(jq -r '.identity_hub.signing_key_alias // "key-1"' "$config_file")
            public_alias=$(jq -r '.identity_hub.signing_public_key_alias // "key1-public"' "$config_file")
            published_xy=$(echo "$participant_did_doc" | jq -r --arg kid "${did}#key-1" \
                '[.verificationMethod[]? | select(.id == $kid) | .publicKeyJwk] | first // empty | "\(.x) \(.y)"' 2>/dev/null || true)
            if [ -z "$published_xy" ]; then
                fail_check "${name}: DID document has no '${did}#key-1' verification method"
            elif [ -z "$vault_token" ]; then
                warn "${name}: no Vault token in the config - signing key not compared (run 'make init-vault' or 'make sync-vault')"
            else
                private_status=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 10 \
                    "${vault_addr%/}/v1/secret/metadata/$(urlencode "$(urlencode "$private_alias")")" \
                    -H "X-Vault-Token: ${vault_token}" 2>/dev/null) || true
                vault_public=$(vault_read "$vault_addr" "$vault_token" "$public_alias" || true)
                if [ "$private_status" != "200" ]; then
                    fail_check "${name}: Vault has no '${private_alias}' - the Identity Hub cannot sign STS tokens; run 'make init-identity-hub'"
                elif [ -z "$vault_public" ]; then
                    fail_check "${name}: Vault has no '${public_alias}' - transfers fail with \"No public key could be resolved for key-ID '${public_alias}'\"; run 'make init-identity-hub'"
                elif [ "$(jwk_xy_of "$vault_public")" = "$published_xy" ]; then
                    ok "${name}: the DID document publishes the signing key held in Vault ('${private_alias}' / '${public_alias}')"
                else
                    fail_check "${name}: the DID document publishes a different '#key-1' than Vault's '${public_alias}' - run 'make init-identity-hub RECREATE=true'"
                fi
            fi
        fi
    fi

    # ----- Check 3: what other participants call -----

    local dsp_url capabilities_url
    dsp_url=$(jq -r '.connector.dsp_url // empty' "$config_file")
    capabilities_url=$(jq -r '.connector.capabilities_url // empty' "$config_file")

    if [ -n "$dsp_url" ]; then
        local version_url="${dsp_url%/}/${participant_context_id}/.well-known/dspace-version"
        local version_status
        version_status=$(http_status "$version_url")
        if [ "$version_status" = "200" ]; then
            ok "${name}: DSP endpoint answers (${version_url})"
        else
            fail_check "${name}: ${version_url} answered HTTP ${version_status} - the participant context does not resolve on the connector"
        fi
    fi

    if [ -n "$capabilities_url" ]; then
        local caps token payload caps_did caps_party caps_dsp
        caps=$(curl -sk --max-time 15 "$capabilities_url" 2>/dev/null) || true
        token=$(echo "$caps" | jq -r '.capabilities_token // empty' 2>/dev/null || true)
        if [ -z "$token" ]; then
            fail_check "${name}: ${capabilities_url} returned no capabilities_token - catalogs and guards of other parties cannot resolve this connector. Check the iSHARE settings and 'make upload-ishare-identity'"
        else
            payload=$(jwt_payload "$token")
            caps_did=$(echo "$payload" | jq -r '.capabilities_info.participant_did // empty' 2>/dev/null || true)
            caps_party=$(echo "$payload" | jq -r '.capabilities_info.party_id // empty' 2>/dev/null || true)
            caps_dsp=$(echo "$payload" | jq -r '[.capabilities_info.supported_versions[]?.supported_features[]?.public[]?
                | select(.id == "connector-dsp" or .id == "dsp") | .url] | first // empty' 2>/dev/null || true)
            if [ "$caps_did" = "$did" ]; then
                ok "${name}: ${capabilities_url} advertises participant_did ${caps_did} (party ${caps_party:-?})"
            else
                fail_check "${name}: ${capabilities_url} advertises participant_did '${caps_did}', expected '${did}' - crawlers would address the wrong DID"
            fi
            if [ -n "$caps_dsp" ]; then
                ok "${name}: ${capabilities_url} advertises the DSP endpoint ${caps_dsp}"
            else
                fail_check "${name}: ${capabilities_url} publishes no 'connector-dsp' feature - the federated catalog skips this party"
            fi
            log "  capability_url to register in the Participant Registry: ${capabilities_url}"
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
