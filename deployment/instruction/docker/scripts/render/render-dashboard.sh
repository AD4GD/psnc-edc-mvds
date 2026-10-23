#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="$ROOT_DIR/.generated/config/dashboard"
CONFIG_FILE="$OUT_DIR/app.config.json"
NGINX_CONF_TARGET="$OUT_DIR/nginx.conf"
ENV_FILE="${1:-$ROOT_DIR/.env}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing env file: $ENV_FILE" >&2
  exit 1
fi

set -a
# shellcheck source=/dev/null
source "$ENV_FILE"

mkdir -p "$OUT_DIR"

PUBLIC_SCHEME="${PUBLIC_SCHEME:-http}"
KEYCLOAK_HOST="${KEYCLOAK_HOST:-keycloak.test}"
CONNECTOR_MANAGEMENT_PATH="${CONNECTOR_MANAGEMENT_PATH:-/api/management}"
CONNECTOR_CATALOG_PROXY_PATH="${CONNECTOR_CATALOG_PROXY_PATH:-/api/catalog-proxy/}"
CONNECTOR_CATALOG_PATH="${CONNECTOR_CATALOG_PATH:-/api/catalog-proxy/catalog/request}"
CONSUMER_BACKEND_URL="http://consumer-backend:4000/edr-endpoint"
OAUTH_CLIENT_ID="${OAUTH_CLIENT_ID:-data-space-users}"
CONNECTOR_ID="${CONNECTOR_ID:-connector}"

# JSON booleans, so anything but a literal "true" is false.
if [[ "${IS_VIRTUAL_CONNECTOR:-false}" == "true" ]]; then
  IS_VIRTUAL_CONNECTOR_JSON=true
else
  IS_VIRTUAL_CONNECTOR_JSON=false
fi

# The brand is a folder under assets/brand/ in the image; without one the stock look stays.
BRAND_JSON=""
if [[ -n "${DASHBOARD_BRAND_ID:-}" ]]; then
  if [[ ! "$DASHBOARD_BRAND_ID" =~ ^[a-z0-9-]+$ ]]; then
    echo "DASHBOARD_BRAND_ID must be a brand id such as sage or ceads, got '$DASHBOARD_BRAND_ID'" >&2
    exit 1
  fi
  BRAND_JSON=$',\n  "brand": { "id": "'"$DASHBOARD_BRAND_ID"'" }'
fi

# Render app.config.json
# The API URLs are same-origin paths: the browser calls the dashboard, whose nginx
# proxies to the connector over the internal network.
echo "Rendering dashboard config..." >&2
cat > "$CONFIG_FILE" << EOF
{
  "managementApiUrl": "${CONNECTOR_MANAGEMENT_PATH}",
  "catalogUrl": "${CONNECTOR_CATALOG_PATH}",
  "theme": "theme-3",
  "backendUrl": "${CONSUMER_BACKEND_URL}",
  "oauthIssuer": "${PUBLIC_SCHEME}://${KEYCLOAK_HOST}/realms/Organizations",
  "oauthClientId": "${OAUTH_CLIENT_ID}",
  "connectorId": "${CONNECTOR_ID}",
  "isVirtualConnector": ${IS_VIRTUAL_CONNECTOR_JSON}${BRAND_JSON}
}
EOF

# Render nginx.conf
echo "Rendering nginx config..." >&2
cat > "$NGINX_CONF_TARGET" << EOF
events {}
pid /tmp/nginx.pid;
http {
  include /etc/nginx/mime.types;
  server {
    listen       80;
    server_name  localhost;

    root   /usr/share/nginx/html;
    index  index.html;

    location / {
        try_files \$uri \$uri/ /index.html;
    }

    location ${CONNECTOR_MANAGEMENT_PATH} {
    proxy_pass http://connector:8081${CONNECTOR_MANAGEMENT_PATH};
    }

    location ${CONNECTOR_CATALOG_PROXY_PATH} {
    proxy_pass http://connector:8086${CONNECTOR_CATALOG_PROXY_PATH};
    }

    location /api/catalog {
    proxy_pass http://connector:8086${CONNECTOR_CATALOG_PATH};
    }
  }
}
EOF
echo "Rendered dashboard config to: $OUT_DIR" >&2
