#!/usr/bin/env bash
# Fetch an M2M token and call a PR endpoint with it.
# Usage: [PEM=...] [CLIENT_ID=...] [AUD=...] [PR=...] ./call-pr.sh [/endpoint]
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PR="${PR:-https://pr-middleware.62.3.175.232.nip.io}"
PEM="${PEM:-pcss-combined.pem}"
CLIENT_ID="${CLIENT_ID:-EU.EORI.PL12345678}"
AUD="${AUD:-did:ishare:EU.NL.NTRPL-12345678}"
TOKEN="$("$SCRIPT_DIR/get-pr-token.sh" "$PEM" "$CLIENT_ID" "$AUD" "$PR" 2>/dev/null | grep -o '"access_token":"[^"]*"' | cut -d'"' -f4)"
echo "token length: ${#TOKEN}"
EP="${1:-/parties}"
echo "=== GET ${PR}${EP} ==="
curl -sS -D - -o /tmp/pr.body -w $'\nHTTP %{http_code} ct=%{content_type} size=%{size_download}\n' -H "Authorization: Bearer ${TOKEN}" "${PR}${EP}"
echo "--- body (800B) ---"; head -c 800 /tmp/pr.body; echo
