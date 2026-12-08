# Helpers shared by init-identity-hub and set-participant-key. Sourced, not run;
# callers set LOG_TAG first.

log()  { echo "[${LOG_TAG}] $(date +%H:%M:%S) $*"; }
ok()   { echo "[${LOG_TAG}] $(date +%H:%M:%S) OK: $*"; }
fail() { echo "[${LOG_TAG}] $(date +%H:%M:%S) FAIL: $*" >&2; exit 1; }
plan() { echo "[${LOG_TAG}] $(date +%H:%M:%S) WOULD: $*"; }

# EDC URL-encodes a secret name and its HTTP client encodes the path again, so
# the vault holds "did%3Aweb%3A...%23key-1"; encoding twice lands on that name.
vault_encode() {
    jq -rn --arg s "$1" '$s | @uri | gsub("%2F"; "/") | @uri | gsub("%2F"; "/")'
}

# Prints the secret's content. Returns 1 when it does not exist, 2 when the vault
# could not be asked (unreachable, sealed, or the token may not read it).
vault_read_secret() {
    local vault_addr="$1" vault_token="$2" key="$3" response code
    response=$(curl -sk -w "\n%{http_code}" \
        "${vault_addr}/v1/secret/data/$(vault_encode "$key")" \
        -H "X-Vault-Token: ${vault_token}" 2>/dev/null) || return 2
    code=$(echo "$response" | tail -1)
    [ "$code" = "404" ] && return 1
    [ "$code" = "200" ] || return 2
    echo "$response" | sed '$d' | jq -r '.data.data.content // empty'
}

# For callers that write when nothing is found: a vault that cannot be asked is
# fatal, since treating it as empty would overwrite whatever is really there.
vault_read_existing() {
    local content code=0
    content=$(vault_read_secret "$@") || code=$?
    [ "$code" -ne 2 ] || fail "Could not read '$3' from the vault at $1 (check the vault token); refusing to overwrite it"
    printf '%s' "$content"
}

vault_write_secret() {
    local vault_addr="$1" vault_token="$2" key="$3" value="$4" response code
    response=$(curl -sk -w "\n%{http_code}" \
        -X POST "${vault_addr}/v1/secret/data/$(vault_encode "$key")" \
        -H "X-Vault-Token: ${vault_token}" \
        -H "Content-Type: application/json" \
        -d "$(jq -n --arg c "$value" '{data: {content: $c}}')")
    code=$(echo "$response" | tail -1)
    if [ "$code" != "200" ] && [ "$code" != "204" ]; then
        fail "Failed to store '${key}' in the vault at ${vault_addr}: HTTP ${code} - $(echo "$response" | sed '$d')"
    fi
}

# Inline identity_hub.vault_token, or the environment variable named by
# identity_hub.vault_token_env, which keeps the token out of the config file.
vault_token_of() {
    local config_file="$1" token_env
    token_env=$(jq -r '.identity_hub.vault_token_env // empty' "$config_file")
    if [ -n "$token_env" ]; then
        printf '%s' "${!token_env:-}"
    else
        jq -r '.identity_hub.vault_token // empty' "$config_file"
    fi
}

generate_private_key() {
    openssl ecparam -name prime256v1 -genkey -noout
}

public_key_of() {
    printf '%s\n' "$1" | openssl pkey -pubout 2>/dev/null
}

# Prints "x y" as they appear in a P-256 publicKeyJwk; returns 1 for any other key.
# The last 64 bytes of a P-256 SubjectPublicKeyInfo are the point's X and Y.
p256_jwk_xy_of() {
    local pem="$1" x y
    printf '%s\n' "$pem" | openssl pkey -pubin -noout -text 2>/dev/null | grep -qE 'prime256v1|P-256' || return 1
    x=$(printf '%s\n' "$pem" | openssl pkey -pubin -outform DER 2>/dev/null | tail -c 64 | head -c 32 | openssl base64 -A | tr '+/' '-_' | tr -d '=')
    y=$(printf '%s\n' "$pem" | openssl pkey -pubin -outform DER 2>/dev/null | tail -c 32 | openssl base64 -A | tr '+/' '-_' | tr -d '=')
    echo "$x $y"
}

# The last ':'-separated segment of a did:web, URL-decoded. The host:port colon
# is %3A-encoded per the spec, so a real colon only separates segments. Mirrors
# data-space-hub api/core/identifiers.py.
derive_participant_context_id() {
    local seg="${1##*:}" bs='\x'
    printf '%b' "${seg//%/$bs}"
}

# A did:web's document URL: the segments after the host become its path, none means /.well-known.
did_web_url() {
    local rest="${1#did:web:}" bs='\x' host doc_path=""
    host="${rest%%:*}"
    [[ "$rest" == *:* ]] && doc_path="/$(printf '%s' "${rest#*:}" | tr ':' '/')"
    echo "https://$(printf '%b' "${host//%/$bs}")${doc_path:-/.well-known}/did.json"
}

participant_context_id_of() {
    local config_file="$1" pcid
    pcid=$(jq -r '.participant_context_id // empty' "$config_file")
    [ -n "$pcid" ] || pcid=$(derive_participant_context_id "$(jq -r '.did' "$config_file")")
    echo "$pcid"
}
