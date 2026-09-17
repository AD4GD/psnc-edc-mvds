#!/usr/bin/env bash
# Print only the client_assertion JWT (valid 30s) — for pasting into an HTTP client.
# Usage: ./gen-assertion.sh <combined.pem> <client_id> [aud]
set -euo pipefail
PEM="${1:?pem}"; CLIENT_ID="${2:?client_id}"; # aud = partyId of the target server (see token-creation.md 3.2)
AUD="${3:-did:ishare:EU.NL.NTRPL-12345678}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
b64url(){ openssl base64 -A | tr '+/' '-_' | tr -d '='; }
openssl pkey -in "$PEM" -out "$TMP/key.pem" 2>/dev/null
awk -v d="$TMP" '/-----BEGIN CERTIFICATE-----/{n++;cap=1} cap{print >> (d"/c"n".pem")} /-----END CERTIFICATE-----/{cap=0}' "$PEM"
X5C="";i=1
while [ -f "$TMP/c$i.pem" ]; do D="$(openssl x509 -in "$TMP/c$i.pem" -outform DER|openssl base64 -A)"; [ -n "$X5C" ]&&X5C="$X5C,";
X5C="$X5C\"$D\""; i=$((i+1)); done
NOW="$(date +%s)";EXP="$((NOW+30))";JTI="$(cat /proc/sys/kernel/random/uuid 2>/dev/null||uuidgen|tr 'A-Z' 'a-z')"
H="$(printf '%s' "{\"alg\":\"RS256\",\"typ\":\"JWT\",\"x5c\":[$X5C]}"|b64url)"
P="$(printf '%s' "{\"iss\":\"$CLIENT_ID\",\"sub\":\"$CLIENT_ID\",\"aud\":\"$AUD\",\"jti\":\"$JTI\",\"iat\":$NOW,\"exp\":$EXP}"|b64url)"
S="$(printf '%s' "$H.$P"|openssl dgst -sha256 -sign "$TMP/key.pem" -binary|b64url)"
printf '%s.%s.%s\n' "$H" "$P" "$S"