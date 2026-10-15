#!/bin/bash

#
# EDC 0.14.0 -> 0.17.0 Deployment Migration
#
# Brings a deployed 0.14.0 stack onto the 0.17.0 instruction:
#   1. adds the settings 0.17.0 introduced to .env and moves the credentials out
#      of .env and .env.secrets into secrets/values.env and secrets/vault.env
#   2. re-renders the generated config
#   3. deletes the connector and Identity Hub database volumes - 0.17.0 aborts
#      at boot on a 0.14.0 schema, and there is no in-place schema migration
#   4. pulls the new images and recreates the stack
#   5. unseals Vault and re-runs the Identity Hub bootstrap
#
# DESTRUCTIVE. Step 3 drops every asset, policy, contract definition and
# agreement held by the connector. Vault and Keycloak are left untouched, so
# signing keys, DIDs and users survive.
#
# The result is a single-tenant connector. Virtual mode is a separate decision -
# see "Connector mode (single-tenant or virtual)" in README.md.
#
# Usage:
#   ./migrate-edc-v0.14.0-to-v0.17.0.sh --dry-run
#   ./migrate-edc-v0.14.0-to-v0.17.0.sh
#   ./migrate-edc-v0.14.0-to-v0.17.0.sh --yes
#   ./migrate-edc-v0.14.0-to-v0.17.0.sh --dir ../docker --keep-env
#
# Run it from the instruction directory (the one holding the Makefile), which is
# where "make migrate-edc-v0.14.0-to-v0.17.0" runs it from.
#

set -euo pipefail

# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

INSTRUCTION_DIR="$PWD"
ENV_FILE=".env"
COMPOSE_FILE="docker-compose.yaml"
ASSUME_YES=false
DRY_RUN=false
KEEP_ENV=false

usage() {
    echo "Usage: $0 [--dir <instruction-dir>] [--env <file>] [--yes] [--dry-run] [--keep-env]"
    echo ""
    echo "Options:"
    echo "  --dir <dir>       Instruction directory holding the Makefile (default: current)"
    echo "  --env <file>      Settings file to patch (default: .env)"
    echo "  --yes             Skip the typed confirmation of the destructive step"
    echo "  --dry-run         Print the plan and change nothing"
    echo "  --keep-env        Do not touch the settings file (it is already migrated)"
    exit 1
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --dir)
            INSTRUCTION_DIR="$2"; shift 2 ;;
        --env)
            ENV_FILE="$2"; shift 2 ;;
        --yes)
            ASSUME_YES=true; shift ;;
        --dry-run)
            DRY_RUN=true; shift ;;
        --keep-env)
            KEEP_ENV=true; shift ;;
        -h|--help)
            usage ;;
        *)
            echo "Unknown option: $1"; usage ;;
    esac
done

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

log()  { echo "[migrate-0.17] $(date +%H:%M:%S) $*"; }
ok()   { echo "[migrate-0.17] $(date +%H:%M:%S) OK: $*"; }
warn() { echo "[migrate-0.17] $(date +%H:%M:%S) WARNING: $*"; }
fail() { echo "[migrate-0.17] $(date +%H:%M:%S) FAIL: $*" >&2; exit 1; }

run() {
    if [ "$DRY_RUN" = true ]; then
        echo "[migrate-0.17] would run: $*"
        return 0
    fi
    log "running: $*"
    "$@"
}

normalize_string_value() {
    local value="$1"
    value="${value//\\\"/\"}"
    while [[ -n "$value" && ( "${value:0:1}" == '"' || "${value:0:1}" == "'" ) ]]; do
        value="${value:1}"
    done
    while [[ -n "$value" && ( "${value: -1}" == '"' || "${value: -1}" == "'" ) ]]; do
        value="${value%?}"
    done
    echo "$value"
}

env_from_file() {
    local key="$1" line
    line=$(grep -E "^${key}=" "$ENV_FILE" 2>/dev/null | tail -1 || true)
    [ -n "$line" ] || return 0
    normalize_string_value "${line#*=}"
}

# The keys 0.17.0 added to .env. Values mirror the shipped defaults; every one of
# them is templated from settings the 0.14.0 file already has.
MIGRATED_KEYS=(
    "PARTICIPANT_CONTEXT_ID"
    "DATASPACE_PROFILE"
    "IDENTITY_HUB_ID"
    "IDENTITY_HUB_STS_PUBLIC_KEY_ID"
    "IDENTITY_HUB_AES_KEY_ALIAS"
    "IS_VIRTUAL_CONNECTOR"
    "VAULT_KEY_SHARES"
    "VAULT_KEY_THRESHOLD"
)

has_key() {
    grep -qE "^${1}=" "$ENV_FILE"
}

# ---------------------------------------------------------------------------
# Phase 1: Preflight
# ---------------------------------------------------------------------------

phase_preflight() {
    log "=== Phase 1: Preflight ==="

    [ -d "$INSTRUCTION_DIR" ] || fail "--dir '${INSTRUCTION_DIR}' is not a directory"
    cd "$INSTRUCTION_DIR"

    [ -f "Makefile" ]      || fail "no Makefile in ${INSTRUCTION_DIR} - run this from the instruction directory"
    [ -f "$COMPOSE_FILE" ] || fail "no ${COMPOSE_FILE} in ${INSTRUCTION_DIR}"
    [ -f "$ENV_FILE" ]     || fail "settings file not found: ${INSTRUCTION_DIR}/${ENV_FILE} - run 'make init' first"

    docker compose version >/dev/null 2>&1 || fail "docker compose v2 not available"
    docker info >/dev/null 2>&1 \
        || fail "cannot reach the docker daemon - add yourself to the docker group (usermod -aG docker \$USER, then re-login) or run this via sudo"

    local tool
    for tool in make jq openssl; do
        command -v "$tool" >/dev/null 2>&1 || fail "${tool} not found in PATH"
    done

    # The instruction files must already be the 0.17.0 ones - this script patches
    # .env, it does not update templates or the compose file.
    local template
    template="$(ls ../common/config/connector.properties.template ./config/shared/connector.properties.template 2>/dev/null | head -1)"
    grep -q 'PARTICIPANT_CONTEXT_ID' "${template:-/dev/null}" 2>/dev/null \
        || fail "connector.properties.template is missing or still the 0.14.0 one - update the instruction (git pull, or 'make bundle-shared-scripts' for a standalone copy) before migrating"

    # Migrating while pinned to a 0.14.0 image would redeploy 0.14.0 and look like
    # it worked.
    local tag
    tag="$(env_from_file IMAGE_TAG)"
    case "$tag" in
        *0.9.2*|*v0.9*)
            fail "IMAGE_TAG is '${tag}', a 0.14.0 build. Set it to sage-latest in ${ENV_FILE} first" ;;
        sage-*) ;;
        *)
            warn "IMAGE_TAG is '${tag:-<unset>}'. On this fork only sage-latest carries the iSHARE extensions - with any other tag the connector drops out of Participant Registry based discovery" ;;
    esac

    # Pull before anything destructive. An image that no longer resolves (0.14.0
    # instructions pinned hashicorp/vault:1.16.24, which does not exist) would
    # otherwise fail in phase 5, with the databases already gone.
    if [ "$DRY_RUN" = true ]; then
        echo "[migrate-0.17] would run: make pull  (validates every image before anything is deleted)"
    else
        log "Pulling images to validate them before the destructive step..."
        make pull || fail "could not pull every image - fix the *_IMAGE / IMAGE_TAG values in ${ENV_FILE} before migrating (nothing has been changed yet)"
        ok "All images resolve"
    fi

    ok "Using settings ${ENV_FILE}, compose ${COMPOSE_FILE}, image tag ${tag:-<unset>}"
}

# ---------------------------------------------------------------------------
# Phase 2: Settings
# ---------------------------------------------------------------------------

phase_patch_env() {
    log "=== Phase 2: Adding 0.17.0 settings to ${ENV_FILE} ==="

    if [ "$KEEP_ENV" = true ]; then
        log "Skipping (--keep-env)"
        return 0
    fi

    local missing=()
    local key
    for key in "${MIGRATED_KEYS[@]}"; do
        has_key "$key" || missing+=("$key")
    done

    if [ "${#missing[@]}" -eq 0 ]; then
        ok "${ENV_FILE} already carries every 0.17.0 setting"
        return 0
    fi

    log "Missing settings: ${missing[*]}"

    if [ "$DRY_RUN" = true ]; then
        echo "[migrate-0.17] would back up ${ENV_FILE} and append the missing settings"
        return 0
    fi

    local backup="${ENV_FILE}.bak-$(date +%Y%m%dT%H%M%S)"
    cp "$ENV_FILE" "$backup"
    ok "Backed up ${ENV_FILE} to ${backup}"

    # Appended rather than merged in place: the scripts source the file top to
    # bottom and every value below references a key the 0.14.0 file already set,
    # so appending resolves correctly and cannot disturb the operator's comments.
    {
        echo ""
        echo "# --- added by migrate-edc-v0.14.0-to-v0.17.0 ---"
        for key in "${missing[@]}"; do
            case "$key" in
                PARTICIPANT_CONTEXT_ID)
                    echo "# Local context id of this runtime; must equal the last \":\" segment of PARTICIPANT_ID."
                    echo "PARTICIPANT_CONTEXT_ID=\${CONNECTOR_ID}" ;;
                DATASPACE_PROFILE)
                    echo "DATASPACE_PROFILE=http-dsp-profile-2025-1" ;;
                IDENTITY_HUB_ID)
                    echo "# Identity of the hub itself."
                    echo "IDENTITY_HUB_ID=\${PARTICIPANT_ID}" ;;
                IDENTITY_HUB_STS_PUBLIC_KEY_ID)
                    echo "IDENTITY_HUB_STS_PUBLIC_KEY_ID=\"\${PARTICIPANT_ID}#key-1\"" ;;
                IDENTITY_HUB_AES_KEY_ALIAS)
                    echo "IDENTITY_HUB_AES_KEY_ALIAS=ih-aes-key" ;;
                IS_VIRTUAL_CONNECTOR)
                    echo "# Single-tenant; see \"Connector mode\" in README.md before switching this on."
                    echo "IS_VIRTUAL_CONNECTOR=false" ;;
                VAULT_KEY_SHARES)
                    echo "VAULT_KEY_SHARES=1" ;;
                VAULT_KEY_THRESHOLD)
                    echo "VAULT_KEY_THRESHOLD=1" ;;
            esac
        done
    } >> "$ENV_FILE"
    ok "Appended ${#missing[@]} setting(s) to ${ENV_FILE}"

    # shellcheck disable=SC1090
    ( set -a; source "$ENV_FILE" ) >/dev/null 2>&1 \
        || warn "${ENV_FILE} does not source cleanly - check it before continuing"
}

# ---------------------------------------------------------------------------
# Phase 2b: Credentials
#
# 0.14.0 kept every credential in .env and the Vault material in .env.secrets.
# 0.17.0 reads them from secrets/values.env and secrets/vault.env, and Keycloak
# and Vault survive the migration, so their existing values must come along.
# ---------------------------------------------------------------------------

VALUES_FILE="secrets/values.env"
PLACEHOLDER_RE='^(CHANGE_ME|PROVIDED_BY_DATA_SPACE)'
VAULT_FILE="secrets/vault.env"
OLD_VAULT_FILE=".env.secrets"

value_in() {
    local file="$1" key="$2" line
    line=$(grep -E "^${key}=" "$file" 2>/dev/null | tail -1 || true)
    [ -n "$line" ] || return 0
    normalize_string_value "${line#*=}"
}

# The value as written, quotes and compose "$$" escapes included: bash and compose
# read values.env exactly as they read the line in .env.
raw_value_in() {
    local line
    line=$(grep -E "^${2}=" "$1" 2>/dev/null | tail -1 || true)
    printf '%s' "${line#*=}"
}

# Replaces KEY's line in FILE with KEY=RAW.
put_value() {
    local file="$1" key="$2" raw="$3"
    KEY="$key" LINE="${key}=${raw}" awk \
        'BEGIN{FS="="} $1==ENVIRON["KEY"] && !done {print ENVIRON["LINE"]; done=1; next} {print} END{if(!done) print ENVIRON["LINE"]}' \
        "$file" > "$file.tmp"
    cat "$file.tmp" > "$file"   # not mv: keeps the file's 0600
    rm -f "$file.tmp"
}

phase_move_secrets() {
    log "=== Phase 2b: Moving credentials into secrets/ ==="

    [ -f "${VALUES_FILE}.example" ] || fail "${VALUES_FILE}.example not found - update the instruction first"
    if [ ! -f "$VALUES_FILE" ]; then
        run cp "${VALUES_FILE}.example" "$VALUES_FILE"
        [ "$DRY_RUN" = true ] || chmod 600 "$VALUES_FILE"
    fi
    local source_values="$VALUES_FILE"
    [ -f "$VALUES_FILE" ] || source_values="${VALUES_FILE}.example"

    local key value moved=0 placeholders=()
    for key in $(grep -oE '^[A-Z0-9_]+=' "${VALUES_FILE}.example" | tr -d '='); do
        value="$(env_from_file "$key")"
        if [ -n "$value" ] && ! [[ "$value" =~ $PLACEHOLDER_RE ]]; then
            if [ "$(value_in "$source_values" "$key")" != "$value" ]; then
                if [ "$DRY_RUN" = true ]; then
                    echo "[migrate-0.17] would move ${key} from ${ENV_FILE} to ${VALUES_FILE}"
                else
                    put_value "$VALUES_FILE" "$key" "$(raw_value_in "$ENV_FILE" "$key")"
                fi
                moved=$((moved + 1))
            fi
        elif [[ "$(value_in "$source_values" "$key")" =~ $PLACEHOLDER_RE ]]; then
            placeholders+=("$key")
        fi
    done
    [ "$DRY_RUN" = true ] || ok "Moved ${moved} credential(s) from ${ENV_FILE} to ${VALUES_FILE}"

    if [ -f "$OLD_VAULT_FILE" ] && [ -z "$(value_in "$VAULT_FILE" VAULT_SERVICE_TOKEN)" ]; then
        if [ "$DRY_RUN" = true ]; then
            echo "[migrate-0.17] would copy the Vault keys and tokens from ${OLD_VAULT_FILE} to ${VAULT_FILE}"
        else
            [ -f "$VAULT_FILE" ] || cp "${VAULT_FILE}.example" "$VAULT_FILE"
            chmod 600 "$VAULT_FILE"
            for key in VAULT_UNSEAL_KEY VAULT_ROOT_TOKEN VAULT_SERVICE_TOKEN; do
                value="$(value_in "$OLD_VAULT_FILE" "$key")"
                [ -z "$value" ] || put_value "$VAULT_FILE" "$key" "$(raw_value_in "$OLD_VAULT_FILE" "$key")"
            done
            ok "Copied the Vault keys and tokens from ${OLD_VAULT_FILE} to ${VAULT_FILE}"
        fi
    fi

    # Before anything destructive: deploying with a placeholder password would lock
    # Keycloak out of its own, preserved, database.
    if [ "${#placeholders[@]}" -gt 0 ]; then
        if [ "$DRY_RUN" = true ]; then
            warn "still placeholders in ${VALUES_FILE}, the real run will stop here: ${placeholders[*]}"
        else
            fail "${VALUES_FILE} still has placeholders: ${placeholders[*]}. Fill them in and run again - nothing has been deleted yet"
        fi
    fi
}

# ---------------------------------------------------------------------------
# Phase 3: Re-render the generated config
# ---------------------------------------------------------------------------

phase_render_config() {
    log "=== Phase 3: Re-rendering the generated config ==="
    run make render

    if [ "$DRY_RUN" = true ]; then
        return 0
    fi

    [ -f ".generated/config/connector.properties" ] \
        || fail "connector.properties was not rendered - check the render output"
    ok "Rendered .generated/config"
}

# ---------------------------------------------------------------------------
# Phase 4: Drop the 0.14.0 databases
# ---------------------------------------------------------------------------

PROJECT=""
HAS_IDENTITY=""
DB_VOLUMES=()

compose_project_name() {
    local name
    name="$(env_from_file COMPOSE_PROJECT_NAME)"
    if [ -n "$name" ]; then
        echo "$name"
        return 0
    fi
    name="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" config --format json 2>/dev/null \
        | jq -r '.name // empty' || true)"
    if [ -n "$name" ]; then
        echo "$name"
        return 0
    fi
    # Compose's own default: the directory name, lowercased, separators stripped.
    basename "$PWD" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-'
}

# Compose labels every volume it creates, so the real name is looked up rather
# than guessed from the project prefix.
resolve_volume() {
    local short="$1" found
    found="$(docker volume ls -q \
        --filter "label=com.docker.compose.project=${PROJECT}" \
        --filter "label=com.docker.compose.volume=${short}" 2>/dev/null | head -1 || true)"
    echo "${found:-${PROJECT}_${short}}"
}

resolve_targets() {
    PROJECT="$(compose_project_name)"
    [ -n "$PROJECT" ] || fail "could not determine the compose project name"

    local profiles
    profiles="$(env_from_file COMPOSE_PROFILES)"
    case ",${profiles}," in
        *,identity,*) HAS_IDENTITY=true ;;
        *)            HAS_IDENTITY=false ;;
    esac

    DB_VOLUMES=("$(resolve_volume connector-db-data)")
    if [ "$HAS_IDENTITY" = true ]; then
        DB_VOLUMES+=("$(resolve_volume identity-hub-db-data)")
    fi
}

confirm_destructive() {
    echo ""
    echo "  About to delete in compose project '${PROJECT}':"
    local name
    for name in "${DB_VOLUMES[@]}"; do echo "    volume/${name}"; done
    echo ""
    echo "  This drops every asset, policy, contract definition and agreement in the"
    echo "  connector, and the Identity Hub's participant contexts and stored VCs."
    echo "  Vault and Keycloak are NOT touched: signing keys, DIDs and users survive."
    echo ""

    if [ "$DRY_RUN" = true ]; then
        echo "[migrate-0.17] would ask you to type the project name to confirm"
        return 0
    fi

    if [ "$ASSUME_YES" = true ]; then
        log "Proceeding without confirmation (--yes)"
        return 0
    fi

    local answer
    printf "  Type the project name '%s' to continue: " "$PROJECT"
    read -r answer
    [ "$answer" = "$PROJECT" ] || fail "confirmation did not match - nothing was deleted"
}

phase_drop_databases() {
    log "=== Phase 4: Dropping the 0.14.0 databases ==="

    resolve_targets
    confirm_destructive

    # Containers hold the volumes open, so the stack goes down first. "make down"
    # keeps volumes; only the two named below are removed.
    run make down

    local name
    for name in "${DB_VOLUMES[@]}"; do
        run docker volume rm -f "$name"
    done

    [ "$DRY_RUN" = true ] || ok "0.14.0 databases removed"
}

# ---------------------------------------------------------------------------
# Phase 5: Redeploy
# ---------------------------------------------------------------------------

# "make up" reads the current health state, and the key-vault healthcheck only
# polls every 10s, so an unseal that just happened is not visible yet.
wait_for_vault_healthy() {
    local cid elapsed=0
    if [ "$DRY_RUN" = true ]; then
        echo "[migrate-0.17] would wait for key-vault to report healthy"
        return 0
    fi
    cid=$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" ps -q key-vault 2>/dev/null)
    [ -n "$cid" ] || return 0
    while [ "$elapsed" -lt 150 ]; do
        if [ "$(docker inspect -f '{{.State.Health.Status}}' "$cid" 2>/dev/null)" = "healthy" ]; then
            ok "Vault is unsealed and healthy"
            return 0
        fi
        sleep 5
        elapsed=$((elapsed + 5))
    done
    warn "key-vault did not report healthy within 150s; 'make up' may fail on the dependency"
}

phase_redeploy() {
    log "=== Phase 5: Redeploying on 0.17.0 ==="

    # Images were already pulled and validated in phase 1.

    # Phase 4 took the stack down, so Vault is sealed again. identity-hub waits on
    # the key-vault healthcheck, which requires sealed:false - unseal before "up"
    # or the stack deadlocks for ~130s and then fails.
    if [ "$HAS_IDENTITY" = true ] || [ "$DRY_RUN" = true ]; then
        run make vault-unseal
        wait_for_vault_healthy
    fi

    run make up

    ok "Stack redeployed"
}

# ---------------------------------------------------------------------------
# Phase 6: Vault and Identity Hub
# ---------------------------------------------------------------------------

phase_rebootstrap() {
    log "=== Phase 6: Unsealing Vault and re-running the Identity Hub bootstrap ==="

    if [ "$HAS_IDENTITY" != true ] && [ "$DRY_RUN" != true ]; then
        log "Identity Hub disabled, nothing to bootstrap"
        return 0
    fi

    # No unseal here: phase 5 already did it and waited for healthy. Re-running it
    # recreates Traefik (it does "up -d key-vault traefik" with a narrower profile
    # set), and the bootstrap below then 404s while Traefik re-registers backends.
    run make init-identity-hub
    run make verify-identity-hub
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

summary() {
    echo ""
    log "=========================================="
    log "  Migration to EDC 0.17.0 complete"
    log "=========================================="
    echo "  project   : ${PROJECT}"
    echo "  connector : single-tenant"
    echo ""
    echo "  Gone with the old databases: assets, policies, contract definitions and"
    echo "  agreements. Re-add them."
    echo ""
    echo "  Kept: Vault (signing keys) and Keycloak (users, clients)."
    echo ""
    echo "  Virtual mode was not enabled. See \"Connector mode (single-tenant or"
    echo "  virtual)\" in README.md if you want it."
    echo ""
}

main() {
    log "=========================================="
    log "  EDC 0.14.0 -> 0.17.0 Deployment Migration"
    if [ "$DRY_RUN" = true ]; then
        log "  DRY RUN - nothing will be changed"
    fi
    log "=========================================="

    phase_preflight
    phase_patch_env
    phase_move_secrets
    phase_render_config
    phase_drop_databases
    phase_redeploy
    phase_rebootstrap

    if [ "$DRY_RUN" = true ]; then
        echo ""
        log "Dry run finished; nothing was changed"
        return 0
    fi

    summary
}

main "$@"
