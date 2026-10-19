#!/bin/bash

#
# EDC 0.14.0 -> 0.17.0 Deployment Migration
#
# Brings a deployed 0.14.0 stack onto the 0.17.0 instruction:
#   1. adds the settings 0.17.0 introduced to vars/shared_vars.yaml
#   2. re-renders the env files from vars/
#   3. deletes the connector and Identity Hub databases - 0.17.0 aborts at boot
#      on a 0.14.0 schema, and there is no in-place schema migration
#   4. redeploys the stack and restarts the workloads onto the new images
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
#   ./migrate-edc-v0.14.0-to-v0.17.0.sh --dir ../kubernetes --keep-vars
#
# Run it from the instruction directory (the one holding the Makefile), which is
# where "make migrate-edc-v0.14.0-to-v0.17.0" runs it from.
#

set -euo pipefail

# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

INSTRUCTION_DIR="$PWD"
VARS_FILE="vars/shared_vars.yaml"
ENV_FILE=".env"
ASSUME_YES=false
DRY_RUN=false
KEEP_VARS=false

usage() {
    echo "Usage: $0 [--dir <instruction-dir>] [--vars <file>] [--yes] [--dry-run] [--keep-vars]"
    echo ""
    echo "Options:"
    echo "  --dir <dir>       Instruction directory holding the Makefile (default: current)"
    echo "  --vars <file>     Settings file to patch (default: vars/shared_vars.yaml)"
    echo "  --yes             Skip the typed confirmation of the destructive step"
    echo "  --dry-run         Print the plan and change nothing"
    echo "  --keep-vars       Do not touch the settings file (it is already migrated)"
    exit 1
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --dir)
            INSTRUCTION_DIR="$2"; shift 2 ;;
        --vars)
            VARS_FILE="$2"; shift 2 ;;
        --yes)
            ASSUME_YES=true; shift ;;
        --dry-run)
            DRY_RUN=true; shift ;;
        --keep-vars)
            KEEP_VARS=true; shift ;;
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
        value="${value::-1}"
    done
    echo "$value"
}

env_from_file() {
    local key="$1" line
    line=$(grep -E "^${key}=" "$ENV_FILE" 2>/dev/null | tail -1 || true)
    [ -n "$line" ] || return 0
    normalize_string_value "${line#*=}"
}

# The keys 0.17.0 added to shared_vars.yaml. Values mirror the shipped defaults;
# every one of them is templated from settings the 0.14.0 file already has.
MIGRATED_KEYS=(
    "participant_context_id"
    "dataspace_profile"
    "identity_hub_id"
    "identity_hub_sts_public_key_id"
    "identity_hub_aes_key_alias"
    "is_virtual_connector"
    "vault_key_shares"
    "vault_key_threshold"
)

has_key() {
    grep -qE "^${1}:" "$VARS_FILE"
}

# ---------------------------------------------------------------------------
# Phase 1: Preflight
# ---------------------------------------------------------------------------

KUBECTL=""

phase_preflight() {
    log "=== Phase 1: Preflight ==="

    [ -d "$INSTRUCTION_DIR" ] || fail "--dir '${INSTRUCTION_DIR}' is not a directory"
    cd "$INSTRUCTION_DIR"

    [ -f "Makefile" ]   || fail "no Makefile in ${INSTRUCTION_DIR} - run this from the instruction directory"
    [ -f "$VARS_FILE" ] || fail "settings file not found: ${INSTRUCTION_DIR}/${VARS_FILE}"

    if command -v kubectl >/dev/null 2>&1; then
        KUBECTL="kubectl"
    elif command -v oc >/dev/null 2>&1; then
        KUBECTL="oc"
    else
        fail "neither kubectl nor oc found in PATH"
    fi

    local tool
    for tool in make ansible-playbook jq; do
        command -v "$tool" >/dev/null 2>&1 || fail "${tool} not found in PATH"
    done

    # Migrating while pinned to a 0.14.0 image would redeploy 0.14.0 and look like
    # it worked. image_tag lives in the vars file, not the rendered .env.
    local tag
    tag=$(grep -E '^image_tag:' "$VARS_FILE" 2>/dev/null | head -1 | sed -e 's/^image_tag:[[:space:]]*//' -e 's/^["'"'"']//' -e 's/["'"'"']$//')
    case "$tag" in
        *0.9.2*|*v0.9*)
            fail "image_tag is '${tag}', a 0.14.0 build. Set it to sage-latest in ${VARS_FILE} first" ;;
        sage-*) ;;
        *)
            warn "image_tag is '${tag:-<unset>}'. On this fork only sage-latest carries the iSHARE extensions - with any other tag the connector drops out of Participant Registry based discovery" ;;
    esac

    ok "Using ${KUBECTL}, settings ${VARS_FILE}, image tag ${tag:-<unset>}"
}

# ---------------------------------------------------------------------------
# Phase 2: Settings
# ---------------------------------------------------------------------------

phase_patch_vars() {
    log "=== Phase 2: Adding 0.17.0 settings to ${VARS_FILE} ==="

    if [ "$KEEP_VARS" = true ]; then
        log "Skipping (--keep-vars)"
        return 0
    fi

    local missing=()
    local key
    for key in "${MIGRATED_KEYS[@]}"; do
        has_key "$key" || missing+=("$key")
    done

    if [ "${#missing[@]}" -eq 0 ]; then
        ok "${VARS_FILE} already carries every 0.17.0 setting"
        return 0
    fi

    log "Missing settings: ${missing[*]}"

    if [ "$DRY_RUN" = true ]; then
        echo "[migrate-0.17] would back up ${VARS_FILE} and append the missing settings"
        return 0
    fi

    local backup="${VARS_FILE}.bak-$(date +%Y%m%dT%H%M%S)"
    cp "$VARS_FILE" "$backup"
    ok "Backed up ${VARS_FILE} to ${backup}"

    # Appended rather than merged in place: these are top-level keys, so order is
    # irrelevant to Ansible and appending cannot disturb the operator's comments.
    {
        echo ""
        echo "# --- added by migrate-edc-v0.14.0-to-v0.17.0 ---"
        for key in "${missing[@]}"; do
            case "$key" in
                participant_context_id)
                    echo "# Local context id of this runtime; must equal the last \":\" segment of participant_id."
                    echo "participant_context_id: \"{{ connector_id }}\"" ;;
                dataspace_profile)
                    echo "dataspace_profile: \"http-dsp-profile-2025-1\"" ;;
                identity_hub_id)
                    echo "# Identity of the hub itself, and the key id it signs STS tokens with."
                    echo "identity_hub_id: \"{{ participant_id }}\"" ;;
                identity_hub_sts_public_key_id)
                    echo "identity_hub_sts_public_key_id: \"{{ participant_id }}#key-1\"" ;;
                identity_hub_aes_key_alias)
                    echo "identity_hub_aes_key_alias: \"ih-aes-key\"" ;;
                is_virtual_connector)
                    echo "# Single-tenant; see \"Connector mode\" in README.md before switching this on."
                    echo "is_virtual_connector: false" ;;
                vault_key_shares)
                    echo "vault_key_shares: 1" ;;
                vault_key_threshold)
                    echo "vault_key_threshold: 1" ;;
            esac
        done
    } >> "$VARS_FILE"
    ok "Appended ${#missing[@]} setting(s) to ${VARS_FILE}"

    python3 -c "import yaml,sys; yaml.safe_load(open('${VARS_FILE}'))" 2>/dev/null \
        || warn "could not YAML-validate ${VARS_FILE} (python3/pyyaml missing?) - check it before continuing"
}

# ---------------------------------------------------------------------------
# Phase 3: Re-render env files
# ---------------------------------------------------------------------------

phase_render_env() {
    log "=== Phase 3: Re-rendering env files ==="
    run make deploy-env

    if [ "$DRY_RUN" = true ]; then
        if [ ! -f "$ENV_FILE" ]; then
            warn "no ${ENV_FILE} yet - names below cannot be resolved in a dry run"
        fi
        return 0
    fi

    [ -f "$ENV_FILE" ] || fail "${ENV_FILE} was not rendered - check the deploy-env output"
    ok "Rendered ${ENV_FILE}"
}

# ---------------------------------------------------------------------------
# Phase 4: Drop the 0.14.0 databases
# ---------------------------------------------------------------------------

APPLICATION=""
NAMESPACE=""
ENABLE_IDENTITY_HUB=""
STATEFULSETS=()
PVCS=()
DEPLOYMENTS=()

resolve_targets() {
    APPLICATION="$(env_from_file APPLICATION)"
    NAMESPACE="$(env_from_file K8S_NAMESPACE)"
    ENABLE_IDENTITY_HUB="$(env_from_file ENABLE_IDENTITY_HUB)"

    if [ -z "$APPLICATION" ] || [ -z "$NAMESPACE" ]; then
        if [ "$DRY_RUN" = true ]; then
            # No rendered .env yet; show the shape of the plan with placeholders.
            APPLICATION="${APPLICATION:-<application>}"
            NAMESPACE="${NAMESPACE:-<namespace>}"
            ENABLE_IDENTITY_HUB="${ENABLE_IDENTITY_HUB:-true}"
            warn "names below are placeholders - re-run the dry run after 'make deploy-env'"
        else
            fail "APPLICATION/K8S_NAMESPACE missing from ${ENV_FILE}"
        fi
    fi

    STATEFULSETS=("${APPLICATION}-connector-db")
    PVCS=("data-${APPLICATION}-connector-db-0")
    DEPLOYMENTS=("${APPLICATION}-connector" "${APPLICATION}-dashboard")

    if [ "$ENABLE_IDENTITY_HUB" = "true" ]; then
        STATEFULSETS+=("${APPLICATION}-identity-hub-db")
        PVCS+=("data-${APPLICATION}-identity-hub-db-0")
        DEPLOYMENTS+=("${APPLICATION}-identity-hub")
    fi
}

confirm_destructive() {
    echo ""
    echo "  About to delete in namespace '${NAMESPACE}':"
    local name
    for name in "${STATEFULSETS[@]}"; do echo "    statefulset/${name}"; done
    for name in "${PVCS[@]}";        do echo "    pvc/${name}"; done
    echo ""
    echo "  This drops every asset, policy, contract definition and agreement in the"
    echo "  connector, and the Identity Hub's participant contexts and stored VCs."
    echo "  Vault and Keycloak are NOT touched: signing keys, DIDs and users survive."
    echo ""

    if [ "$DRY_RUN" = true ]; then
        echo "[migrate-0.17] would ask you to type the namespace to confirm"
        return 0
    fi

    if [ "$ASSUME_YES" = true ]; then
        log "Proceeding without confirmation (--yes)"
        return 0
    fi

    local answer
    printf "  Type the namespace '%s' to continue: " "$NAMESPACE"
    read -r answer
    [ "$answer" = "$NAMESPACE" ] || fail "confirmation did not match - nothing was deleted"
}

phase_drop_databases() {
    log "=== Phase 4: Dropping the 0.14.0 databases ==="

    resolve_targets

    if [ "$DRY_RUN" = true ]; then
        confirm_destructive
        local name
        for name in "${STATEFULSETS[@]}"; do
            echo "[migrate-0.17] would run: ${KUBECTL} -n ${NAMESPACE} delete statefulset ${name} --ignore-not-found"
        done
        for name in "${PVCS[@]}"; do
            echo "[migrate-0.17] would run: ${KUBECTL} -n ${NAMESPACE} delete pvc ${name} --ignore-not-found"
        done
        return 0
    fi

    confirm_destructive

    local name
    for name in "${STATEFULSETS[@]}"; do
        run "$KUBECTL" -n "$NAMESPACE" delete statefulset "$name" --ignore-not-found
    done
    # PVCs outlive their StatefulSet, so they are deleted explicitly and only
    # after it is gone - otherwise the pod would recreate the claim.
    for name in "${PVCS[@]}"; do
        run "$KUBECTL" -n "$NAMESPACE" delete pvc "$name" --ignore-not-found
    done

    ok "0.14.0 databases removed"
}

# ---------------------------------------------------------------------------
# Phase 5: Redeploy
# ---------------------------------------------------------------------------

phase_redeploy() {
    log "=== Phase 5: Redeploying on 0.17.0 ==="

    run make deploy

    # If the apply recreated the Vault pod (an image or spec change does that) it
    # comes back sealed, and the Identity Hub never becomes ready - the rollout
    # wait below would then burn its full timeout. Unsealing is idempotent.
    if [ "$ENABLE_IDENTITY_HUB" = "true" ] || [ "$DRY_RUN" = true ]; then
        run make unseal-vault
    fi

    # A Deployment whose spec did not change is not rolled by an apply, so the
    # pods would keep the 0.14.0 image and the old config. Restart them.
    local name
    for name in "${DEPLOYMENTS[@]}"; do
        run "$KUBECTL" -n "$NAMESPACE" rollout restart "deployment/${name}"
    done
    for name in "${DEPLOYMENTS[@]}"; do
        run "$KUBECTL" -n "$NAMESPACE" rollout status "deployment/${name}" --timeout=300s
    done

    ok "Stack redeployed"
}

# ---------------------------------------------------------------------------
# Phase 6: Vault and Identity Hub
# ---------------------------------------------------------------------------

phase_rebootstrap() {
    log "=== Phase 6: Unsealing Vault and re-running the Identity Hub bootstrap ==="

    if [ "$ENABLE_IDENTITY_HUB" != "true" ] && [ "$DRY_RUN" != true ]; then
        log "Identity Hub disabled, nothing to bootstrap"
        return 0
    fi

    # Vault is sealed after any pod restart; unseal-vault never re-initializes,
    # so the existing keys are safe.
    run make unseal-vault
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
    echo "  namespace : ${NAMESPACE}"
    echo "  connector : single-tenant"
    echo ""
    echo "  Gone with the old databases: assets, policies, contract definitions and"
    echo "  agreements. Re-add them, or load a 0.14.0 dump into the fresh schema with"
    echo "  deployment/scripts/migrate-connector-data."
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
    phase_patch_vars
    phase_render_env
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
