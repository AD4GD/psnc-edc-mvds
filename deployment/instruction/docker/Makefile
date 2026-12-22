%:
	@:
.PHONY: upgrade upgrade-cleanup help init generate-secrets check-env check-profile check-secrets check-shared-scripts bundle-shared-scripts render render-dataspace-config vault-init vault-unseal up down restart logs ps config validate python-venv python-deps configure-participant ensure-connector configure-management-claims configure-keycloak-full init-identity-hub verify-identity-hub set-participant-key register-virtual-participant upload-ishare-identity migrate-edc-v0.14.0-to-v0.17.0 pull clean

PROFILES ?=
# Data space profile (profiles/<name>/): default, ceads or sage. Picked by "make init".
PROFILE ?=
FORCE ?=
SERVICE ?=
PARTICIPANT ?=
LOGIN ?=
REMOVE ?=
CONFIRM ?=
OLD ?=
SKIP_PULL ?=
BACKUP ?=
DUMPS ?=
YES ?=
OFFLINE ?=
OLD_PROJECT ?=
CLUSTER ?=
KUBECONFIG_PATH ?=
DRY_RUN ?=
P12 ?=
KEY_PEM ?=
CERT_PEM ?=
PARTY_ID ?=
FORCE_SUPERUSER ?=
KEY ?=
REVOKE ?=
VERIFY_VERBOSE ?=false
DATASPACE_CONFIG_DIR ?=./.generated/dataspace-config

ENV_FILE := .env
ENV_EXAMPLE := .env.example
COMPOSE_FILE := docker-compose.yaml
ENV_PROFILES := $(shell [ -f $(ENV_FILE) ] && awk -F= '/^COMPOSE_PROFILES=/{v=$$2} END{gsub(/"/,"",v); gsub(/,/," ",v); print v}' $(ENV_FILE))
EFFECTIVE_PROFILES := $(strip $(if $(PROFILES),$(PROFILES),$(ENV_PROFILES)))
PROFILE_ARGS := $(foreach p,$(EFFECTIVE_PROFILES),--profile $(p))
# secrets/values.env is read for TRAEFIK_BASIC_AUTH, the one credential that is a
# compose label rather than container environment. A later --env-file wins.
COMPOSE := docker compose -f $(COMPOSE_FILE) --env-file $(ENV_FILE) --env-file secrets/values.env
PYTHON_VENV ?= ./venv
PYTHON_BIN := $(PYTHON_VENV)/bin/python

# The dataspace and Keycloak bootstrap scripts are shared with the kubernetes
# instruction and live once, in deployment/scripts. A bundle handed out on its own
# has no repo around it, so fall back to a copy made by "make bundle-shared-scripts".
SHARED_SCRIPTS_SRC ?= ../../scripts
SHARED_CONFIG_SRC ?= ../common/config
SHARED_SCRIPTS_DIR ?= $(firstword $(wildcard $(SHARED_SCRIPTS_SRC)) $(wildcard ./scripts/shared))
KEYCLOAK_SCRIPTS_DIR = $(SHARED_SCRIPTS_DIR)/keycloak
# Connector/Identity Hub property templates, shared with the kubernetes instruction.
SHARED_CONFIG_DIR ?= $(firstword $(wildcard $(SHARED_CONFIG_SRC)) $(wildcard ./config/shared))
PROFILES_SRC ?= ../profiles
PROFILES_DIR ?= $(firstword $(wildcard $(PROFILES_SRC)) $(wildcard ./profiles))
ISHARE_ENABLED := $(shell [ -f $(ENV_FILE) ] && awk -F= '/^ISHARE_ENABLED=/{v=$$2} END{gsub(/"/,"",v); print v}' $(ENV_FILE))

# Extra goals, absorbed by the "%:" rule above, so both of these work:
#   make init-identity-hub dry-run
#   make init-identity-hub force-superuser
# They cannot be spelled "--dry-run": make claims that as its own flag and never
# passes it on. DRY_RUN=true / FORCE_SUPERUSER=true still work too.
DRY_RUN_REQUESTED := $(if $(filter dry-run,$(MAKECMDGOALS)),true,$(DRY_RUN))
FORCE_SUPERUSER_REQUESTED := $(if $(filter force-superuser,$(MAKECMDGOALS)),true,$(FORCE_SUPERUSER))

help: ## Show help (profiles from .env: COMPOSE_PROFILES)
	@echo 'Usage: make [PROFILES="keycloak identity storage"] <target>'
	@echo ''
	@echo 'Examples:'
	@echo '  make init render up'
	@echo '  # default profiles from .env (COMPOSE_PROFILES=keycloak,identity)'
	@echo '  make up'
	@echo '  make PROFILES="keycloak" up'
	@echo '  make PROFILES="keycloak identity storage" up'
	@echo ''
	@echo 'Targets:'
	@grep -E '^[a-zA-Z0-9_.-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-30s\033[0m %s\n", $$1, $$2}'

init: ## Create .env (PROFILE=default|ceads|sage, FORCE=true to replace an existing one) and the secrets/ files
	@profile="$(or $(PROFILE),default)"; \
	src="$(PROFILES_DIR)/$$profile/profile.env"; \
	if [ -f $(ENV_FILE) ] && [ -z "$(PROFILE)" ]; then \
		echo "✓ $(ENV_FILE) already exists"; \
	elif [ -f $(ENV_FILE) ] && [ "$(FORCE)" != "true" ]; then \
		echo "❌ $(ENV_FILE) already exists; PROFILE=$(PROFILE) would replace it. Re-run with FORCE=true."; \
		exit 1; \
	elif [ ! -f "$$src" ]; then \
		echo "❌ Unknown profile '$$profile' (no $$src). Available: $$(ls $(PROFILES_DIR) 2>/dev/null | tr '\n' ' ')"; \
		exit 1; \
	else \
		cat $(ENV_EXAMPLE) > $(ENV_FILE); \
		printf '\n' >> $(ENV_FILE); \
		cat "$$src" >> $(ENV_FILE); \
		echo "✓ Created $(ENV_FILE) from $(ENV_EXAMPLE) and profile '$$profile'"; \
	fi
	@for f in values vault; do \
		if [ ! -f secrets/$$f.env ]; then \
			cp secrets/$$f.env.example secrets/$$f.env; \
			chmod 600 secrets/$$f.env; \
			echo "✓ Created secrets/$$f.env from secrets/$$f.env.example"; \
		else \
			echo "✓ secrets/$$f.env already exists"; \
		fi; \
	done

generate-secrets: check-shared-scripts ## Fill every CHANGE_ME in secrets/values.env (values already set are kept)
	@if [ ! -f secrets/values.env ]; then echo "❌ Missing secrets/values.env. Run 'make init' first."; exit 1; fi
	@bash $(SHARED_SCRIPTS_DIR)/generate-secrets secrets/values.env

check-env: ## Check required env and compose files exist
	@if [ ! -f $(ENV_FILE) ]; then \
		echo "❌ Missing $(ENV_FILE). Run 'make init' first."; \
		exit 1; \
	fi
	@if [ ! -f secrets/values.env ]; then \
		echo "❌ Missing secrets/values.env. Run 'make init' first."; \
		exit 1; \
	fi
	@if [ ! -f $(COMPOSE_FILE) ]; then \
		echo "❌ Missing $(COMPOSE_FILE)."; \
		exit 1; \
	fi

check-secrets: check-env ## Refuse placeholder values for credentials reachable over public routes
	@left=$$(grep -h -o -E '^(IDENTITY_HUB_SUPERUSER_KEY|KEYCLOAK_ADMIN_PASSWORD|DASHBOARD_USER_PASS|CATALOG_CLIENT_SECRET|CONNECTOR_CLIENT_SECRET|CONNECTOR_API_KEY|CONNECTOR_DB_PASSWORD|KEYCLOAK_DB_PASSWORD|IDENTITY_HUB_DB_PASSWORD)=.*CHANGE_ME' secrets/values.env | cut -d= -f1 | tr '\n' ' '); \
	if [ -n "$$left" ]; then echo "❌ secrets/values.env still holds placeholder values: $$left- run 'make generate-secrets' or replace them (see README \"Secrets\")"; exit 1; fi

check-profile: check-env ## Refuse CHANGE_ME values left in .env by the profile
	@left=$$(grep -E '^[A-Za-z0-9_]+=.*CHANGE_ME' $(ENV_FILE) | cut -d= -f1 | tr '\n' ' '); \
	if [ -n "$$left" ]; then echo "❌ $(ENV_FILE) still holds CHANGE_ME values: $$left- fill them in (see the profile's README: profiles/<name>/README.md)"; exit 1; fi

render: check-profile check-secrets check-shared-scripts ## Render connector/identity-hub config into .generated/config/
	bash $(SHARED_SCRIPTS_DIR)/render-service-config \
		--env ./$(ENV_FILE) \
		--secrets-dir ./secrets \
		--out ./.generated/config \
		--secrets-out ./.generated/secrets \
		--templates $(SHARED_CONFIG_DIR)
	bash ./scripts/render/render-dashboard.sh ./$(ENV_FILE)

check-shared-scripts: ## Check that the shared scripts are reachable
	@if [ -z "$(SHARED_SCRIPTS_DIR)" ] || [ -z "$(SHARED_CONFIG_DIR)" ]; then \
		echo "❌ Shared scripts or config templates not found."; \
		echo "   In a repo checkout they live in deployment/scripts and deployment/instruction/common/config."; \
		echo "   In a standalone bundle, copy them in once:"; \
		echo "     make bundle-shared-scripts SHARED_SCRIPTS_SRC=/path/to/deployment/scripts SHARED_CONFIG_SRC=/path/to/deployment/instruction/common/config"; \
		exit 1; \
	fi

bundle-shared-scripts: ## Copy the shared scripts into ./scripts/shared for standalone use
	@mkdir -p ./scripts/shared
	@cp $(SHARED_SCRIPTS_SRC)/init-identity-hub \
		$(SHARED_SCRIPTS_SRC)/verify-identity-hub \
		$(SHARED_SCRIPTS_SRC)/render-dataspace-config \
		$(SHARED_SCRIPTS_SRC)/render-service-config \
		$(SHARED_SCRIPTS_SRC)/generate-secrets \
		$(SHARED_SCRIPTS_SRC)/register-virtual-participant \
		$(SHARED_SCRIPTS_SRC)/upload-ishare-identity \
		$(SHARED_SCRIPTS_SRC)/set-participant-key \
		$(SHARED_SCRIPTS_SRC)/upgrade-deployment \
		$(SHARED_SCRIPTS_SRC)/upgrade-map.json ./scripts/shared/
	@cp -R $(SHARED_SCRIPTS_SRC)/keycloak $(SHARED_SCRIPTS_SRC)/lib ./scripts/shared/
	@mkdir -p ./config/shared
	@cp $(SHARED_CONFIG_SRC)/*.template $(SHARED_CONFIG_SRC)/secrets.env.example ./config/shared/
	@mkdir -p ./profiles
	@cp -R $(PROFILES_SRC)/. ./profiles/
	@echo "✓ Copied shared scripts into ./scripts/shared, config templates into ./config/shared and profiles into ./profiles"

render-dataspace-config: check-env check-shared-scripts ## Render init/verify dataspace config JSON from .env into .generated
	bash $(SHARED_SCRIPTS_DIR)/render-dataspace-config \
		--env ./$(ENV_FILE) \
		--secrets ./secrets/values.env \
		--secrets ./secrets/vault.env \
		--out $(DATASPACE_CONFIG_DIR)

vault-init: check-env ## Initialize/unseal local Vault for identity profile
	bash ./scripts/vault-init-unseal.sh ./$(COMPOSE_FILE) ./$(ENV_FILE) ./secrets/vault.env

vault-unseal: check-env ## Unseal an already-initialized Vault (needed after every restart)
	VAULT_UNSEAL_ONLY=true bash ./scripts/vault-init-unseal.sh ./$(COMPOSE_FILE) ./$(ENV_FILE) ./secrets/vault.env

up: check-env render ## Start required section + optional profiles (from .env COMPOSE_PROFILES or PROFILES override)
	bash ./scripts/up.sh ./$(COMPOSE_FILE) ./$(ENV_FILE) ./secrets/values.env "$(EFFECTIVE_PROFILES)"

down: check-env ## Stop services
	$(COMPOSE) down

restart: check-env ## Restart services
	$(COMPOSE) $(PROFILE_ARGS) restart

logs: check-env ## Follow logs (make logs [SERVICE] [-f] ...)
	$(COMPOSE) logs $(filter-out $@,$(MAKECMDGOALS))

ps: check-env ## Show container status
	$(COMPOSE) ps

config: check-env ## Print merged compose config for current profiles
	$(COMPOSE) $(PROFILE_ARGS) config

validate: check-env ## Validate compose and check placeholders in env files
	@echo "Validating compose: $(COMPOSE_FILE)"
	@$(COMPOSE) $(PROFILE_ARGS) config >/dev/null && echo "✓ Compose config is valid"
	@echo "Checking placeholders in $(ENV_FILE) and secrets/values.env"
	@grep -q 'change-me\|CHANGE_ME\|PROVIDED_BY_DATA_SPACE' $(ENV_FILE) secrets/values.env && echo "⚠️  Placeholder values found. Update before production." || echo "✓ No placeholder values found"

python-venv: ## Create repo Python virtualenv for Keycloak scripts
	@if [ ! -x "$(PYTHON_BIN)" ]; then \
		echo "Creating virtualenv: $(PYTHON_VENV)"; \
		python3 -m venv "$(PYTHON_VENV)"; \
	fi

python-deps: python-venv check-shared-scripts ## Install Python dependencies into repo virtualenv
	@set -e; \
	if [ "$${VIRTUAL_ENV:-}" != "$(PYTHON_VENV)" ]; then \
		. "$(PYTHON_VENV)/bin/activate"; \
	fi; \
	python -m pip install -r $(KEYCLOAK_SCRIPTS_DIR)/requirements.txt

configure-participant: check-env python-deps ## Configure participant Keycloak realm/clients/groups
	@set -a; \
	. ./$(ENV_FILE); \
	. ./secrets/values.env; \
	. ./secrets/vault.env; \
	set +a; \
	if [ "$${VIRTUAL_ENV:-}" != "$(PYTHON_VENV)" ]; then \
		. "$(PYTHON_VENV)/bin/activate"; \
	fi; \
	$(PYTHON_BIN) $(KEYCLOAK_SCRIPTS_DIR)/configure_participant.py

ensure-connector: check-env python-deps ## Ensure connector client/role/group for participant
	@set -a; \
	. ./$(ENV_FILE); \
	. ./secrets/values.env; \
	. ./secrets/vault.env; \
	set +a; \
	if [ "$${VIRTUAL_ENV:-}" != "$(PYTHON_VENV)" ]; then \
		. "$(PYTHON_VENV)/bin/activate"; \
	fi; \
	$(PYTHON_BIN) $(KEYCLOAK_SCRIPTS_DIR)/participant_ensure_connector.py

configure-management-claims: check-env python-deps ## Add the management API claims and scopes to a running Keycloak (no passwords or secrets touched)
	@set -a; \
	. ./$(ENV_FILE); \
	. ./secrets/values.env; \
	. ./secrets/vault.env; \
	set +a; \
	if [ "$${VIRTUAL_ENV:-}" != "$(PYTHON_VENV)" ]; then \
		. "$(PYTHON_VENV)/bin/activate"; \
	fi; \
	$(PYTHON_BIN) $(KEYCLOAK_SCRIPTS_DIR)/configure_management_claims.py

configure-keycloak-full: configure-participant ensure-connector ## Run full Keycloak bootstrap (participant + connector)

init-identity-hub: render-dataspace-config ## Initialize dataspace (IH + connector); add "dry-run" to preview, "force-superuser" to recreate the super-user
	@args="--config $(DATASPACE_CONFIG_DIR) --skip-vc"; \
	if [ -n "$(PARTICIPANT)" ]; then args="$$args --participant $(PARTICIPANT)"; fi; \
	if [ "$(DRY_RUN_REQUESTED)" = "true" ] || [ "$(DRY_RUN_REQUESTED)" = "1" ]; then args="$$args --dry-run"; fi; \
	if [ "$(FORCE_SUPERUSER_REQUESTED)" = "true" ] || [ "$(FORCE_SUPERUSER_REQUESTED)" = "1" ]; then args="$$args --force-superuser"; fi; \
	bash $(SHARED_SCRIPTS_DIR)/init-identity-hub $$args

verify-identity-hub: render-dataspace-config ## Verify dataspace state using same config as init-identity-hub
	@args="--config $(DATASPACE_CONFIG_DIR)"; \
	if [ -n "$(PARTICIPANT)" ]; then args="$$args --participant $(PARTICIPANT)"; fi; \
	if [ "$(VERIFY_VERBOSE)" = "true" ] || [ "$(VERIFY_VERBOSE)" = "1" ]; then args="$$args --verbose"; fi; \
	bash $(SHARED_SCRIPTS_DIR)/verify-identity-hub $$args

set-participant-key: render-dataspace-config ## Replace the participant signing key (KEY=<file> to upload one, omit to generate); add "dry-run" to preview
	@args="--config $(DATASPACE_CONFIG_DIR)"; \
	if [ -n "$(KEY)" ]; then args="$$args --key $(KEY)"; fi; \
	if [ -n "$(PARTICIPANT)" ]; then args="$$args --participant $(PARTICIPANT)"; fi; \
	if [ "$(REVOKE)" = "true" ] || [ "$(REVOKE)" = "1" ]; then args="$$args --revoke"; fi; \
	if [ "$(DRY_RUN_REQUESTED)" = "true" ] || [ "$(DRY_RUN_REQUESTED)" = "1" ]; then args="$$args --dry-run"; fi; \
	bash $(SHARED_SCRIPTS_DIR)/set-participant-key $$args

register-virtual-participant: check-env check-shared-scripts ## Provision one tenant on a virtual connector (LOGIN=<name>, REMOVE=true to undo; P12=<file> or KEY_PEM= CERT_PEM= for its own iSHARE identity)
	@if [ -z "$(LOGIN)" ]; then \
		echo "Set LOGIN=<name>, e.g. make register-virtual-participant LOGIN=participant1"; \
		exit 1; \
	fi
	@args="--login $(LOGIN) --env ./$(ENV_FILE) --secrets ./secrets/values.env --secrets ./secrets/vault.env"; \
	if [ "$(REMOVE)" = "true" ] || [ "$(REMOVE)" = "1" ]; then args="$$args --remove"; fi; \
	if [ -n "$(P12)" ]; then args="$$args --ishare-p12 $(P12)"; fi; \
	if [ -n "$(KEY_PEM)" ]; then args="$$args --ishare-key $(KEY_PEM)"; fi; \
	if [ -n "$(CERT_PEM)" ]; then args="$$args --ishare-cert $(CERT_PEM)"; fi; \
	if [ -n "$(PARTY_ID)" ]; then args="$$args --ishare-client-id $(PARTY_ID)"; fi; \
	bash $(SHARED_SCRIPTS_DIR)/register-virtual-participant $$args

upload-ishare-identity: check-env check-shared-scripts ## Validate this runtime's iSHARE key + certificate chain and store them in Vault (P12=<file>, or KEY_PEM=<pem> CERT_PEM=<pem>; DRY_RUN=true only validates)
	@[ "$(ISHARE_ENABLED)" = "true" ] || { echo "❌ iSHARE is off in this .env (ISHARE_ENABLED is not true); use a profile that enables it, e.g. make init PROFILE=sage FORCE=true"; exit 1; }; \
	args="--env ./$(ENV_FILE) --secrets ./secrets/vault.env"; \
	if [ -n "$(P12)" ]; then args="$$args --p12 $(P12)"; fi; \
	if [ -n "$(KEY_PEM)" ]; then args="$$args --key $(KEY_PEM)"; fi; \
	if [ -n "$(CERT_PEM)" ]; then args="$$args --cert $(CERT_PEM)"; fi; \
	if [ -n "$(PARTY_ID)" ]; then args="$$args --client-id $(PARTY_ID)"; fi; \
	if [ "$(DRY_RUN)" = "true" ] || [ "$(DRY_RUN)" = "1" ]; then args="$$args --dry-run"; fi; \
	bash $(SHARED_SCRIPTS_DIR)/upload-ishare-identity $$args

upgrade: check-shared-scripts ## Upgrade this deployment, or OLD=<directory> made with an older instruction, to this version (PROFILE=<name> to change the profile; DRY_RUN=true only checks; BACKUP=true dumps the databases first)
	@python3 $(SHARED_SCRIPTS_DIR)/upgrade-deployment docker --old "$(or $(OLD),.)" $(if $(PROFILE),--profile "$(PROFILE)") --profiles-dir "$(PROFILES_DIR)" \
		$(if $(IMAGE_TAG),--image-tag "$(IMAGE_TAG)") $(if $(filter true,$(DRY_RUN_REQUESTED)),--dry-run) $(if $(filter true,$(YES)),--yes) $(if $(filter true,$(OFFLINE)),--offline) $(if $(filter true,$(BACKUP)),--backup) $(if $(filter true,$(SKIP_PULL)),--skip-pull) $(if $(OLD_PROJECT),--old-project "$(OLD_PROJECT)")

upgrade-cleanup: ## Remove what make upgrade left behind: upgrade-backup-*/, upgrade-report.md, .env.old-only (DUMPS=true also the database dumps in backup/)
	@for p in upgrade-backup-*/ upgrade-report.md .env.old-only $(if $(filter true,$(DUMPS)),backup/); do \
		if [ -e "$$p" ]; then rm -rf "$$p" && echo "✓ Removed $$p"; fi; \
	done

migrate-edc-v0.14.0-to-v0.17.0: ## Migrate a deployed EDC 0.14.0 stack to 0.17.0 (DESTRUCTIVE; DRY_RUN=true to preview)
	@args=""; \
	if [ "$(CONFIRM)" = "yes" ]; then args="$$args --yes"; fi; \
	if [ "$(DRY_RUN)" = "true" ] || [ "$(DRY_RUN)" = "1" ]; then args="$$args --dry-run"; fi; \
	bash ./scripts/configure/migrate-edc-v0.14.0-to-v0.17.0.sh $$args

pull: check-env ## Pull images for selected profiles
	$(COMPOSE) $(PROFILE_ARGS) pull

clean: check-env ## Stop services and remove volumes (destructive)
	@echo "⚠️  This removes volumes. Press Ctrl+C to cancel, Enter to continue."
	@read confirmation
	$(COMPOSE) down -v
