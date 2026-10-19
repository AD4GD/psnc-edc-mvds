#!/usr/bin/env bash
# Build an iSHARE client_assertion and exchange it for an M2M access token.
# Usage: ./get-pr-token.sh <combined.pem> <client_id> [aud] [pr_url]
set -euo pipefail
PEM="${1:?need pem file}"
CLIENT_ID="${2:?need client_id}"
# aud = partyId of the server you call (app-mw-config.yaml), NOT your own client_id
AUD="${3:-did:ishare:EU.NL.NTRPL-12345678}"
PR_URL="${4:-https://pr-middleware.62.3.175.232.nip.io}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
openssl pkey -in "$PEM" -out "$TMP/key.pem" 2>/dev/null
awk -v d="$TMP" '/-----BEGIN CERTIFICATE-----/{n++; cap=1} cap{print >> (d"/c"n".pem")} /-----END CERTIFICATE-----/{cap=0}' "$PEM"
X5C=""; i=1
while [ -f "$TMP/c$i.pem" ]; do
    DER_B64="$(openssl x509 -in "$TMP/c$i.pem" -outform DER | openssl base64 -A)"
    [ -n "$X5C" ] && X5C="$X5C,"; X5C="$X5C\"$DER_B64\""; i=$((i+1))
done
NOW="$(date +%s)"; EXP="$((NOW + 30))"
JTI="$(cat /proc/sys/kernel/random/uuid 2>/dev/null || uuidgen | tr 'A-Z' 'a-z')"
HEADER="{\"alg\":\"RS256\",\"typ\":\"JWT\",\"x5c\":[$X5C]}"
PAYLOAD="{\"iss\":\"$CLIENT_ID\",\"sub\":\"$CLIENT_ID\",\"aud\":\"$AUD\",\"jti\":\"$JTI\",\"iat\":$NOW,\"exp\":$EXP}"
H="$(printf '%s' "$HEADER"  | b64url)"; P="$(printf '%s' "$PAYLOAD" | b64url)"
SIG="$(printf '%s' "$H.$P" | openssl dgst -sha256 -sign "$TMP/key.pem" -binary | b64url)"
ASSERTION="$H.$P.$SIG"
echo "== claims ==" >&2; echo "$PAYLOAD" >&2
echo "== POST $PR_URL/connect/token ==" >&2
curl -s -S -X POST "$PR_URL/connect/token" \
    -d "client_assertion_type=urn:ietf:params:oauth:client-assertion-type:jwt-bearer" \
    -d "grant_type=client_credentials" -d "scope=iSHARE" \
    --data-urlencode "client_id=$CLIENT_ID" \
    --data-urlencode "client_assertion=$ASSERTION"
echo