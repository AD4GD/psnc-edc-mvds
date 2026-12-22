%:
	@:
.PHONY: upgrade upgrade-cleanup help init shared-vars check-vars generate-secrets check-env check-shared-scripts bundle-shared-scripts deploy-env deploy deploy-vault deploy-all deploy-all-with-init-vault init-vault unseal-vault sync-vault python-venv python-deps configure-participant ensure-connector configure-management-claims configure-keycloak render-dataspace-config init-identity-hub verify-identity-hub set-participant-key register-virtual-participant upload-ishare-identity migrate-edc-v0.14.0-to-v0.17.0 bootstrap-all

ANSIBLE_PLAYBOOK ?= ansible-playbook
ANSIBLE_ARGS ?=

ENV_FILE := .env
VAULT_SECRETS_FILE := ./secrets/vault.secrets
DATASPACE_CONFIG_DIR ?= ./.generated/dataspace-config
PARTICIPANT ?=
VERIFY_VERBOSE ?= false
LOGIN ?=
REMOVE ?= false
CONFIRM ?=
OLD ?=
BACKUP ?=
DUMPS ?=
YES ?=
OFFLINE ?=
OLD_PROJECT ?=
CLUSTER ?=
KUBECONFIG_PATH ?=
DRY_RUN ?= false
P12 ?=
KEY_PEM ?=
CERT_PEM ?=
PARTY_ID ?=
FORCE_SUPERUSER ?= false
KEY ?=
REVOKE ?=
# Data space profile (profiles/<name>/): default, ceads or sage. Picked by "make init".
PROFILE ?=
FORCE ?=

PYTHON_VENV ?= ./venv
PYTHON_BIN := $(PYTHON_VENV)/bin/python

SCRIPTS_ROOT := $(if $(wildcard ./scripts),./scripts,../kubernetes/scripts)
VAULT_SCRIPT := $(SCRIPTS_ROOT)/vault-init-unseal.sh
CONFIGURE_SCRIPTS_DIR := $(SCRIPTS_ROOT)/configure

# The dataspace and Keycloak bootstrap scripts are shared with the docker
# instruction and live once, in deployment/scripts. A bundle handed out on its own
# has no repo around it, so fall back to a copy made by "make bundle-shared-scripts".
SHARED_SCRIPTS_SRC ?= ../../scripts
SHARED_CONFIG_SRC ?= ../common/config
SHARED_SCRIPTS_DIR ?= $(firstword $(wildcard $(SHARED_SCRIPTS_SRC)) $(wildcard ./scripts/shared))
KEYCLOAK_SCRIPTS_DIR = $(SHARED_SCRIPTS_DIR)/keycloak
# Connector/Identity Hub property templates, shared with the docker instruction.
SHARED_CONFIG_DIR ?= $(firstword $(wildcard $(SHARED_CONFIG_SRC)) $(wildcard ./config/shared))
PROFILES_SRC ?= ../profiles
PROFILES_DIR ?= $(firstword $(wildcard $(PROFILES_SRC)) $(wildcard ./profiles))
# deploy.yaml re-imports deploy-env.yaml, so every playbook run needs the paths.
ANSIBLE = $(ANSIBLE_PLAYBOOK) $(ANSIBLE_ARGS) \
	-e shared_scripts_dir=$(abspath $(SHARED_SCRIPTS_DIR)) \
	-e shared_config_dir=$(abspath $(SHARED_CONFIG_DIR))

# Extra goals, absorbed by the "%:" rule above, so both of these work:
#   make init-identity-hub dry-run
#   make init-identity-hub force-superuser
# They cannot be spelled "--dry-run": make claims that as its own flag and never
# passes it on. DRY_RUN=true / FORCE_SUPERUSER=true still work too.
DRY_RUN_REQUESTED := $(if $(filter dry-run,$(MAKECMDGOALS)),true,$(DRY_RUN))
FORCE_SUPERUSER_REQUESTED := $(if $(filter force-superuser,$(MAKECMDGOALS)),true,$(FORCE_SUPERUSER))

help: ## Show available targets
	@echo 'Usage: make <target>'
	@echo ''
	@echo 'Common flows:'
	@echo '  make deploy-vault init-vault'
	@echo '  make deploy-all-with-init-vault'
	@echo '  make bootstrap-all'
	@echo ''
	@echo 'Targets:'
	@grep -E '^[a-zA-Z0-9_.-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-30s\033[0m %s\n", $$1, $$2}'

init: shared-vars ## Create vars/shared_vars.yaml from a profile (PROFILE=default|ceads|sage) and vars/secrets.yaml; next: fill them in, make generate-secrets, make deploy-env
	@if [ -f vars/secrets.yaml ]; then \
		echo "✓ vars/secrets.yaml already exists"; \
	else \
		cp vars/secrets.yaml.example vars/secrets.yaml; \
		chmod 600 vars/secrets.yaml; \
		echo "✓ Created vars/secrets.yaml from vars/secrets.yaml.example"; \
	fi

shared-vars: ## Create vars/shared_vars.yaml from shared_vars.base.yaml + a profile (FORCE=true replaces an existing file)
	@profile="$(or $(PROFILE),default)"; \
	src="$(PROFILES_DIR)/$$profile/shared_vars.yaml"; \
	if [ -f vars/shared_vars.yaml ] && [ -z "$(PROFILE)" ]; then \
		echo "✓ vars/shared_vars.yaml already exists"; \
	elif [ -f vars/shared_vars.yaml ] && [ "$(FORCE)" != "true" ]; then \
		echo "❌ vars/shared_vars.yaml already exists; PROFILE=$(PROFILE) would replace it. Re-run with FORCE=true."; \
		exit 1; \
	elif [ ! -f "$$src" ]; then \
		echo "❌ Unknown profile '$$profile' (no $$src). Available: $$(ls $(PROFILES_DIR) 2>/dev/null | tr '\n' ' ')"; \
		exit 1; \
	else \
		cat vars/shared_vars.base.yaml > vars/shared_vars.yaml; \
		printf '\n' >> vars/shared_vars.yaml; \
		cat "$$src" >> vars/shared_vars.yaml; \
		echo "✓ Created vars/shared_vars.yaml from shared_vars.base.yaml and profile '$$profile'"; \
	fi

check-vars: ## Ensure vars/shared_vars.yaml and vars/secrets.yaml exist
	@for f in vars/shared_vars.yaml vars/secrets.yaml; do \
		if [ ! -f $$f ]; then \
			echo "Missing $$f. Run 'make init PROFILE=<default|ceads|sage>' first."; \
			exit 1; \
		fi; \
	done

generate-secrets: check-shared-scripts check-vars ## Fill every "change-me-..." in vars/secrets.yaml (values already set are kept)
	@bash $(SHARED_SCRIPTS_DIR)/generate-secrets vars/secrets.yaml

deploy-env: check-shared-scripts check-vars ## Render environment files from vars/*.yaml
	$(ANSIBLE) deploy-env.yaml

check-env: ## Ensure generated env files exist
	@if [ ! -f $(ENV_FILE) ]; then \
		echo "Missing $(ENV_FILE). Run 'make deploy-env' first."; \
		exit 1; \
	fi
	@if [ ! -f $(VAULT_SECRETS_FILE) ]; then \
		echo "Missing $(VAULT_SECRETS_FILE). Run 'make deploy-env' first."; \
		exit 1; \
	fi

deploy-vault: deploy-env ## Deploy only standalone Vault resources
	$(ANSIBLE) deploy-vault.yaml

init-vault: check-env ## Initialize/unseal Vault and propagate generated token to connector/identity-hub secrets
	bash $(VAULT_SCRIPT) ./$(ENV_FILE) $(VAULT_SECRETS_FILE)

unseal-vault: check-env ## Unseal an already-initialized Vault (needed after every pod restart)
	VAULT_UNSEAL_ONLY=true bash $(VAULT_SCRIPT) ./$(ENV_FILE) $(VAULT_SECRETS_FILE)

deploy: deploy-all ## Alias for full deploy

deploy-all: deploy-env ## Deploy full stack (includes deploy-vault)
	$(ANSIBLE) deploy.yaml

sync-vault: init-vault ## Re-run Vault token sync to Kubernetes secrets

deploy-all-with-init-vault: deploy-all init-vault ## Full deploy and then Vault init/unseal + token sync

python-venv: ## Create Python virtualenv used by keycloak scripts
	@if [ ! -x "$(PYTHON_BIN)" ]; then \
		echo "Creating virtualenv: $(PYTHON_VENV)"; \
		python3 -m venv "$(PYTHON_VENV)"; \
	fi

python-deps: python-venv check-shared-scripts ## Install Python dependencies for keycloak scripts
	@set -e; \
	if [ "$${VIRTUAL_ENV:-}" != "$(PYTHON_VENV)" ]; then \
		. "$(PYTHON_VENV)/bin/activate"; \
	fi; \
	python -m pip install -r $(KEYCLOAK_SCRIPTS_DIR)/requirements.txt

configure-participant: check-env python-deps ## Configure participant realm/clients/groups in Keycloak
	@set -a; \
	. ./$(ENV_FILE); \
	set +a; \
	if [ "$${VIRTUAL_ENV:-}" != "$(PYTHON_VENV)" ]; then \
		. "$(PYTHON_VENV)/bin/activate"; \
	fi; \
	$(PYTHON_BIN) $(KEYCLOAK_SCRIPTS_DIR)/configure_participant.py

ensure-connector: check-env python-deps ## Ensure connector client/role/group in Keycloak
	@set -a; \
	. ./$(ENV_FILE); \
	set +a; \
	if [ "$${VIRTUAL_ENV:-}" != "$(PYTHON_VENV)" ]; then \
		. "$(PYTHON_VENV)/bin/activate"; \
	fi; \
	$(PYTHON_BIN) $(KEYCLOAK_SCRIPTS_DIR)/participant_ensure_connector.py

configure-management-claims: check-env python-deps ## Add the management API claims and scopes to a running Keycloak (no passwords or secrets touched)
	@set -a; \
	. ./$(ENV_FILE); \
	set +a; \
	if [ "$${VIRTUAL_ENV:-}" != "$(PYTHON_VENV)" ]; then \
		. "$(PYTHON_VENV)/bin/activate"; \
	fi; \
	$(PYTHON_BIN) $(KEYCLOAK_SCRIPTS_DIR)/configure_management_claims.py

configure-keycloak: configure-participant ensure-connector ## Run full Keycloak bootstrap

check-shared-scripts: ## Check that the shared scripts are reachable
	@if [ -z "$(SHARED_SCRIPTS_DIR)" ] || [ -z "$(SHARED_CONFIG_DIR)" ]; then \
		echo "Shared scripts or config templates not found."; \
		echo "  In a repo checkout they live in deployment/scripts and deployment/instruction/common/config."; \
		echo "  In a standalone bundle, copy them in once:"; \
		echo "    make bundle-shared-scripts SHARED_SCRIPTS_SRC=/path/to/deployment/scripts SHARED_CONFIG_SRC=/path/to/deployment/instruction/common/config"; \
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
	@echo "Copied shared scripts into ./scripts/shared, config templates into ./config/shared and profiles into ./profiles"

render-dataspace-config: check-env check-shared-scripts ## Render dataspace JSON config based on generated env files
	bash $(SHARED_SCRIPTS_DIR)/render-dataspace-config \
		--env ./$(ENV_FILE) \
		--secrets $(VAULT_SECRETS_FILE) \
		--out $(DATASPACE_CONFIG_DIR)

init-identity-hub: render-dataspace-config ## Initialize dataspace objects in IH and connector; add "dry-run" to preview, "force-superuser" to recreate the super-user
	@args="--config $(DATASPACE_CONFIG_DIR) --skip-vc"; \
	if [ -n "$(PARTICIPANT)" ]; then args="$$args --participant $(PARTICIPANT)"; fi; \
	if [ "$(DRY_RUN_REQUESTED)" = "true" ] || [ "$(DRY_RUN_REQUESTED)" = "1" ]; then args="$$args --dry-run"; fi; \
	if [ "$(FORCE_SUPERUSER_REQUESTED)" = "true" ] || [ "$(FORCE_SUPERUSER_REQUESTED)" = "1" ]; then args="$$args --force-superuser"; fi; \
	bash $(SHARED_SCRIPTS_DIR)/init-identity-hub $$args

verify-identity-hub: render-dataspace-config ## Verify dataspace state using the same generated config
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

register-virtual-participant: check-env check-shared-scripts ## Provision one tenant on a virtual connector (LOGIN=<name>, REMOVE=true to undo)
	@if [ -z "$(LOGIN)" ]; then \
		echo "Set LOGIN=<name>, e.g. make register-virtual-participant LOGIN=alice"; \
		exit 1; \
	fi
	@args="--login $(LOGIN) --env ./$(ENV_FILE) --secrets $(VAULT_SECRETS_FILE)"; \
	if [ "$(REMOVE)" = "true" ] || [ "$(REMOVE)" = "1" ]; then args="$$args --remove"; fi; \
	if [ -n "$(P12)" ]; then args="$$args --ishare-p12 $(P12)"; fi; \
	if [ -n "$(KEY_PEM)" ]; then args="$$args --ishare-key $(KEY_PEM)"; fi; \
	if [ -n "$(CERT_PEM)" ]; then args="$$args --ishare-cert $(CERT_PEM)"; fi; \
	if [ -n "$(PARTY_ID)" ]; then args="$$args --ishare-client-id $(PARTY_ID)"; fi; \
	bash $(SHARED_SCRIPTS_DIR)/register-virtual-participant $$args

upload-ishare-identity: check-env check-shared-scripts ## Validate this runtime's iSHARE key + certificate chain and store them in Vault (P12=<file>, or KEY_PEM=<pem> CERT_PEM=<pem>; DRY_RUN=true only validates)
	@grep -q '^ISHARE_ENABLED="true"' $(ENV_FILE) || { echo "❌ iSHARE is off in this deployment (ishare_enabled is not true); use a profile that enables it, e.g. make init PROFILE=sage FORCE=true"; exit 1; }; \
	args="--env ./$(ENV_FILE) --secrets $(VAULT_SECRETS_FILE)"; \
	if [ -n "$(P12)" ]; then args="$$args --p12 $(P12)"; fi; \
	if [ -n "$(KEY_PEM)" ]; then args="$$args --key $(KEY_PEM)"; fi; \
	if [ -n "$(CERT_PEM)" ]; then args="$$args --cert $(CERT_PEM)"; fi; \
	if [ -n "$(PARTY_ID)" ]; then args="$$args --client-id $(PARTY_ID)"; fi; \
	if [ "$(DRY_RUN)" = "true" ] || [ "$(DRY_RUN)" = "1" ]; then args="$$args --dry-run"; fi; \
	bash $(SHARED_SCRIPTS_DIR)/upload-ishare-identity $$args

upgrade: check-shared-scripts ## Upgrade this deployment, or OLD=<directory> made with an older instruction, to this version (PROFILE=<name> to change the profile; DRY_RUN=true only checks; CLUSTER=true also reads the running deployment; BACKUP=true dumps the databases first)
	@python3 $(SHARED_SCRIPTS_DIR)/upgrade-deployment kubernetes --old "$(or $(OLD),.)" $(if $(PROFILE),--profile "$(PROFILE)") --profiles-dir "$(PROFILES_DIR)" \
		$(if $(IMAGE_TAG),--image-tag "$(IMAGE_TAG)") $(if $(filter true,$(DRY_RUN_REQUESTED)),--dry-run) $(if $(filter true,$(YES)),--yes) $(if $(filter true,$(OFFLINE)),--offline) $(if $(filter true,$(BACKUP)),--backup) $(if $(filter true,$(CLUSTER)),--cluster) $(if $(KUBECONFIG_PATH),--kubeconfig "$(KUBECONFIG_PATH)")

upgrade-cleanup: ## Remove what make upgrade left behind: upgrade-backup-*/, upgrade-report.md, vars/old-only.txt (DUMPS=true also the database dumps in backup/)
	@for p in upgrade-backup-*/ upgrade-report.md vars/old-only.txt $(if $(filter true,$(DUMPS)),backup/); do \
		if [ -e "$$p" ]; then rm -rf "$$p" && echo "✓ Removed $$p"; fi; \
	done

migrate-edc-v0.14.0-to-v0.17.0: ## Migrate a deployed EDC 0.14.0 stack to 0.17.0 (DESTRUCTIVE; DRY_RUN=true to preview)
	@args=""; \
	if [ "$(CONFIRM)" = "yes" ]; then args="$$args --yes"; fi; \
	if [ "$(DRY_RUN)" = "true" ] || [ "$(DRY_RUN)" = "1" ]; then args="$$args --dry-run"; fi; \
	bash $(CONFIGURE_SCRIPTS_DIR)/migrate-edc-v0.14.0-to-v0.17.0.sh $$args

bootstrap-all: export CREATE_DASHBOARD_USER = true
bootstrap-all: deploy-all-with-init-vault configure-keycloak init-identity-hub verify-identity-hub ## Full end-to-end deploy + init + keycloak + dataspace config
