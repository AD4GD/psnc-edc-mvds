# Docker Deployment Guide

This is the only deployment instruction you need for this folder.
It covers the full flow of deployment using:

- `docker-compose.yaml`
- `.env`
- `.env.secrets`

## Introduction

This guide covers deployment and bootstrap of Data Space participant services on Linux hosts.
Recommended platform is Linux on amd64/x86_64 architecture. It does not cover VM provisioning itself, only service deployment and configuration.

### Onboarding options

| Option | You deploy | Onboarding |
| --- | --- | --- |
| **PSNC managed virtual connector** | nothing | register on the Connectors page of the Data Space Portal [Onboard to dataspace as a participant](#9-onboard-to-dataspace-as-a-participant) |
| **Your own connector** (single-tenant) | this guide, single-tenant mode | run the bootstrap steps below |
| **Your own virtual connector** | this guide, virtual mode | run the bootstrap steps below & provision each tenant |

Using our managed virtual connector means there is nothing to deploy and nothing in the rest
of this guide applies to you: you register in the Portal, the data space hub creates your
participant context, keys and dashboard user on our infrastructure, and the sign-in
credentials are emailed to the address on your Portal account. Your DID is issued under our
Identity Hub (`did:web:<psnc-identity-hub>:<your-login>`) and its signing key lives in our
Vault. You can offboard from the Portal, which frees your login for re-registration.

Follow this guide instead when you would rather run the connector yourself to keep the
data plane, keys and logs in your own infrastructure, or to reach data sources only your
network can access. You can deploy it single-tenant for yourself, or deploy your own virtual
connector and host several participants on it, for instance to share it with other
participants. Both are supported; see
[Virtual connector mode](#44-virtual-connector-mode---optional-skip-unless-you-need-it).

### Version

This deployment targets **EDC v0.17.0** and dataspace protocol **2025-1**. Images are
published as `psncedcmvds/*:<tag>`; `latest`,`v0.10.0-dcp` is the EDC 0.17.0 build this instruction uses.

| Tag | EDC version | Notes |
| --- | --- | --- |
| `latest`, `main-latest` | v0.17.0 | same as `v0.10.0-dcp` |
| `sage-latest` | v0.17.0 | same as `v0.10.0-dcp` with custom modifications for the SAGE project |
| `ceads-latest` | v0.17.0 | same as `v0.10.0-dcp` with custom modifications for the CEADS project |
| `v0.10.0-dcp` | v0.17.0 | adds virtual connector support |
| `v0.9.2-dcp` | v0.14.0 | previous major version |

Pick the tag with `IMAGE_TAG` in `.env`. Every build is also published immutably as
`<variant>-<short-commit-sha>` - use that to pin a build.

### Migration

#### Upgrading an existing EDC 0.14.0 deployment (wipes connector, identity hub databases)

If you already have an EDC v0.14.0 connector deployed.

Using the updated instruction do the following steps:

1. Update this instruction directory to the 0.17.0 version (`git pull`, or re-download it).
   The migration patches `.env` only - it does not update `docker-compose.yaml` or the
   config templates, and it refuses to run against the 0.14.0 ones.
2. `make init` - creates `.env` and `.env.secrets` if they are missing (an existing `.env` is
   left alone, so your hosts, passwords and Vault secrets are kept)
3. Set `IMAGE_TAG` in `.env` to `main-latest` (or `ceads-latest`/`sage-latest`).
4. `make migrate-edc-v0.14.0-to-v0.17.0 DRY_RUN=true` to preview, then the same without
   `DRY_RUN` to apply

It makes the adjustments for you: adds the settings 0.17.0 introduced to `.env`, re-renders
the generated config, replaces the databases, pulls the new images and recreates the stack,
and re-runs the Vault unseal and Identity Hub bootstrap.

Two important notes:

- **The result is a single-tenant connector.** The migration does not configure the
  deployment as a virtual one; that is a separate decision, see
  [Virtual connector mode](#44-virtual-connector-mode---optional-skip-unless-you-need-it).
- **There is no database migration path for connector entities.** Due to schema
  incompatibilities between EDC versions, the connector and Identity Hub database volumes
  have to be deleted and the stack recreated, which removes all added assets, policies and
  other connector entities. The script asks for typed confirmation before it does this.
  Vault and Keycloak will not be deleted, so signing keys, DIDs and users are preserved.
- **Your Verifiable Credentials are wiped with the Identity Hub database.** The participant
  context and DID are recreated, but the credentials issued to them are not. Until you
  request them again through the Data Space Portal (see
  [Onboard to dataspace as a participant](#9-onboard-to-dataspace-as-a-participant)), every
  DSP exchange fails verification and `make verify-identity-hub` reports
  "No credentials found in Identity Hub". This is expected immediately after migrating.

If you haven't already deployed an EDC connector, follow the instructions below.

## 1. Requirements

#### 1.1. Operating system and architecture

- Linux (recommended: Ubuntu 24.04+ or equivalent)
- amd64 / x86_64 CPU architecture

#### 1.2. Minimum host resources

- CPU: 4 vCPU (recommended 8 vCPU)
- RAM: 12 GB (recommended 16 GB)
- Storage: 50 GB free disk ( recommended 80 GB for logs/images growth)

#### 1.3. Tools

- Docker + Docker Compose v2
- `make`
- `openssl`
- `jq` (used by the Vault and dataspace bootstrap scripts)
- `htpasswd` (from apache2-utils / httpd-tools)
- Python 3
- `pip` (for Python dependencies used by Keycloak bootstrap scripts)

## 2. Initialize config files

```bash
make init
```

This creates:

- `.env` from `.env.example`
- `.env.secrets` from `.env.secrets.example`

Install Python dependencies for Keycloak bootstrap scripts:

```bash
make python-deps
```

## 3. Generate credentials in terminal and paste into `.env`

### 3.1 Generate strong passwords

Use this command each time you need a new random value:

```bash
openssl rand -base64 32 | head -c 32; echo
```

Generate values and paste them into `.env`, for example:

- `COMMON_DB_PASSWORD`
- `CONNECTOR_DB_PASSWORD`
- `KEYCLOAK_DB_PASSWORD`
- `KEYCLOAK_ADMIN_PASSWORD`
- `IDENTITY_HUB_DB_PASSWORD`
- `STORAGE_SECRET_KEY`
- `CONNECTOR_STS_CLIENT_SECRET_ALIAS`

For `IDENTITY_HUB_SUPERUSER_KEY`, generate value in format `base64(username).base64(secret)` with:

```bash
IH_USER="super-user"; IH_SECRET="super-secret-key"; printf "%s.%s\n" "$(printf '%s' "$IH_USER" | base64 | tr -d '\n')" "$(printf '%s' "$IH_SECRET" | base64 | tr -d '\n')"
```

For random secret (recommended), use:

```bash
IH_USER="super-user";  IH_SECRET="$(openssl rand -base64 32 | tr -d '\r\n')"; printf '%s.%s\n' \
  "$(printf '%s' "$IH_USER" | openssl base64 -A)" \
  "$(printf '%s' "$IH_SECRET" | openssl base64 -A)"
```

### 3.2 Generate Traefik basic auth value

1. Generate a random password and save it temporarily:

```bash
TRAEFIK_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)"; echo "$TRAEFIK_PASS"
```

2. Generate the value for `TRAEFIK_BASIC_AUTH`:

```bash
htpasswd -nb admin "$TRAEFIK_PASS" | sed -e 's/\$/\$\$/g'
```

3. Copy output (format: `admin:$$apr1$$...`) into `.env` as:

- `TRAEFIK_BASIC_AUTH=...`

## 4. Fill `.env` required settings

#### 4.1 Profiles

First thing is to decide what services you want to select. There are 4 possible profiles
- `connector` (mandatory). Consists of connector + db + dashboard
- `keycloak` (optional). Consists of keycloak + db
- `identity` (optional). Consists of identity hub + db + key vault
- `storage` (optional). Consists of consumer backend + storage

Examples:

- Mandatory services only:

```env
COMPOSE_PROFILES=
```

- Enable Keycloak + Identity + Storage:

```env
COMPOSE_PROFILES=keycloak,identity,storage
```
#### 4.2 Provided by a dataspace

Important placeholders to replace with real Data Space values:

- `ISSUER_DID`
- `FEDERATED_CATALOG_ADDRESS`
- `DATASPACE_HUB_URL`
- `CATALOG_API_KEY`

#### 4.3 Base configuration
At minimum, verify and set:

- Hosts:
  - `CONNECTOR_HOST`
  - `DASHBOARD_HOST`
  - `KEYCLOAK_HOST`
  - `TRAEFIK_DASHBOARD_HOST`
  - `IDENTITY_HUB_HOST`
  - `VAULT_HOST`
  - `CONSUMER_BACKEND_HOST`
  - `STORAGE_HOST`
- URLs (fill in only if you are NOT deploying these):
  - `KEYCLOAK_ADDRESS`
  - `IDENTITY_HUB_ADDRESS`
  - `VAULT_ADDRESS`
- Identity:
  - `CONNECTOR_ID`
  - `PARTICIPANT_ID` - automatically generated
  - `PARTICIPANT_CONTEXT_ID` - derived from `CONNECTOR_ID`. Must equal the last `:` segment
    of `PARTICIPANT_ID`.


Do not keep placeholders from `.env.example` in production. These two values must be provided by Data Space owners.

#### 4.4 Virtual connector mode - optional, skip unless you need it

The default is **single-tenant**: one connector, one participant. Leave
`IS_VIRTUAL_CONNECTOR=false` and go to section 5.

A **virtual** connector hosts several participants on one deployment - your own
sub-organizations, or others you agree to host. Each tenant gets its own DID
(`did:web:${IDENTITY_HUB_HOST}:<login>`) and DSP path (`/api/dsp/<login>`), and tenants are
added at runtime, one command each (section 8.3). It needs your own Keycloak, because every
tenant needs a user there to sign in to the dashboard.

To use it, change these in `.env` - everything else stays as it is:

| `.env` key | virtual value |
| --- | --- |
| `IS_VIRTUAL_CONNECTOR` | `true` |
| `PARTICIPANT_CONTEXT_ID` | a seed context id, e.g. `anonymous` |
| `PARTICIPANT_ID` | `"did:web:${IDENTITY_HUB_HOST}:anonymous"` |
| `IDENTITY_HUB_ID` | `"did:web:${IDENTITY_HUB_HOST}"` - no participant suffix, the hub serves many |
| `IDENTITY_HUB_STS_PUBLIC_KEY_ID` | `"did:web:${IDENTITY_HUB_HOST}#key-1"` |
| `CONNECTOR_STS_CLIENT_SECRET_ALIAS` | the seed context's alias, e.g. `anonymous-sts-secret` |
| `COMPOSE_PROFILES` | must include `keycloak` and `identity` |

The seed context is a placeholder the connector boots with; real tenants are added later and
do not use it.

## 5. Render generated configuration

```bash
make render
```

This creates:

- `.generated/config/connector.properties`
- `.generated/config/identity-hub.properties`
- `.generated/config/dashboard/nginx.conf`
- `.generated/config/dashboard/app.config.json`

## 6. Prepare ACME file for TLS certificates

```bash
touch acme.json && chmod 600 acme.json
```

## 7. (Optional, but required if `identity` profile is enabled) initialize Vault

```bash
make vault-init
```

This script:

- starts `key-vault`
- initializes and unseals Vault
- writes `VAULT_UNSEAL_KEY`, `VAULT_ROOT_TOKEN`, and one shared `VAULT_SERVICE_TOKEN` to `.env.secrets`
- writes snapshot to `secrets/vault.env`
- prints and checks `${VAULT_ADDRESS}/v1/sys/health` (if `VAULT_ADDRESS` is set)

Run it **once**, before the first `make up`. It is not run automatically.

Token model in this deployment:

- `VAULT_UNSEAL_KEY`: only for `vault operator unseal`
- `VAULT_ROOT_TOKEN`: admin token used by init script to configure Vault
- `VAULT_SERVICE_TOKEN`: one runtime token used by both Connector and Identity Hub

### 7.1 Unsealing after a restart

Vault seals itself every time its container restarts, and the Connector and Identity Hub
cannot read their keys until it is unsealed:

```bash
make vault-unseal
```

This only unseals; it does not re-issue the service token, so no config re-render or service
restart is needed afterwards.

### 7.2 Multi-party unseal (optional)

By default Vault is initialized with a single unseal key (`VAULT_KEY_SHARES=1`,
`VAULT_KEY_THRESHOLD=1`) kept in `.env.secrets`. To split it across several key holders, set
both values in `.env` **before** `make vault-init`:

```env
VAULT_KEY_SHARES=5
VAULT_KEY_THRESHOLD=3
```

The shares are then printed once and stored nowhere — distribute them immediately, they
cannot be recovered. `make vault-unseal` prompts for `VAULT_KEY_THRESHOLD` of them, or reads
them from `VAULT_UNSEAL_KEYS` (comma-separated) for non-interactive runs.

Do not put `VAULT_UNSEAL_KEYS` into `.env` or `.env.secrets`: that returns every share to the
Vault host and undoes the split. Changing the threshold on an existing Vault needs
`vault operator rekey`, not a re-init.

## 8. Start deployment

Use profiles from `.env`:

```bash
make up
```

Or override profiles once from CLI:

```bash
make PROFILES="identity" up
make PROFILES="keycloak identity storage" up
```

Note: if `identity` is enabled, `make up` refuses to start until `make vault-init` has been run
(it checks `VAULT_SERVICE_TOKEN` in `.env.secrets`), and expects Vault to be unsealed — run
`make vault-unseal` after a host or container restart.

## 8.1 Configure Keycloak bootstrap entities

After services are up (especially when `keycloak` profile is enabled), run:

```bash
make configure-keycloak-full
```

This runs:

- participant bootstrap (`configure_participant.py`)
- connector bootstrap (`participant_ensure_connector.py`)

Both scripts read configuration from system environment variables exported from `.env` and `.env.secrets` by Makefile.

## 8.2 Bootstrap and verify full dataspace

Config for these scripts is auto-rendered from `.env` and `.env.secrets` into:

- `.generated/dataspace-config`

Initialize the dataspace (Identity Hub super-user, AES encryption key and participant
context; Verifiable Credentials are requested through the Data Space Portal):

```bash
make init-identity-hub
```

Possible variant:

```bash
make init-identity-hub PARTICIPANT=participant
```

Verify dataspace state using the same config directory:

```bash
make verify-identity-hub
```

Verbose verification output:

```bash
make verify-identity-hub VERIFY_VERBOSE=true
```

If needed, you can still point scripts to a custom config dir:

```bash
make init-identity-hub DATASPACE_CONFIG_DIR=./scripts/configure/config
make verify-identity-hub DATASPACE_CONFIG_DIR=./scripts/configure/config
```

## 8.3 Virtual connector: adding tenants - optional, skip unless you need it

Only for `IS_VIRTUAL_CONNECTOR=true` (see [4.4](#44-virtual-connector-mode---optional-skip-unless-you-need-it)).

The connector's management API accepts Keycloak bearer tokens only (no API key) and reads three
claims from them: `participant_context_id` (the tenant), `role` (`provisioner` administers the
connector, `participant` is an ordinary tenant) and `scope` (`management-api:read`,
`management-api:write`). With `IS_VIRTUAL_CONNECTOR=true`, `make configure-keycloak-full` sets all
of that up in realm `Organizations`:

| what | why |
| --- | --- |
| user profile attributes `participant_context_id`, `edc_role` | Keycloak 26 silently drops undeclared attributes |
| mappers on `data-space-users`: `participant_context_id`, `edc_role` and `edc_role` -> `role` | the dashboard reads `participant_context_id` and `edc_role`; the connector reads `role` and fails with a 500 without it |
| default client scopes `management-api:read`, `management-api:write` on `data-space-users` | the dashboard requests them at sign-in, and the connector refuses `v5beta` calls without them |
| the dashboard sign-in (`DASHBOARD_USER_NAME` / `DASHBOARD_USER_PASS` in `.env`) as **provisioner** of the seed context | it administers the connector; `make register-virtual-participant` signs in with it |

The dashboard sign-in defaults to `test` / `edc`. As the provisioner it can create and delete
tenants, so change `DASHBOARD_USER_PASS` before your Keycloak is reachable from outside;
`make configure-keycloak-full` sets it on every run.

Run `make configure-keycloak-full` before adding tenants, and again after switching an existing
deployment to virtual mode.

Then one command per tenant:

```bash
make register-virtual-participant LOGIN=participant1
```

The login becomes the tenant's participant context id - the last segment of their DID and
the tenant segment of their DSP path. It must be 3-64 characters of `[a-zA-Z0-9._-]`:
Keycloak rejects shorter usernames, Vault rejects long key names.

It creates, per tenant: a P-256 key pair in the shared Vault, the connector participant
context and its config, the matching Identity Hub context (which generates the STS client
secret), and the tenant's Keycloak user carrying the `participant_context_id` and
`edc_role=participant` attributes. It prints a temporary password to hand over out of band;
Keycloak forces a change on first login.

A tenant can have more users: create them in the Keycloak admin console with the same
`participant_context_id` and `edc_role=participant` (both appear on the user's Details tab once
`make configure-keycloak-full` has declared them). Users created before that were stored without
the attributes; set them there the same way.

Re-running is safe - existing contexts and users are left alone. To free a login:

```bash
make register-virtual-participant LOGIN=alice REMOVE=true
```

Each tenant requests their own Verifiable Credentials through the Data Space Portal (see
[section 9](#9-onboard-to-dataspace-as-a-participant)); until then their DSP exchanges fail
verification.

## 9. Onboard to dataspace as a participant
Use Data Space Portal to register yourself as a participant to a dataspace. It consists of a few steps:
1. Sign in or sign up
2. Fill necessary information
3. Confirm your email
4. [If you deployed a connector] Request for Verifiable Credentials - fill necessary information and:
    - You can pass api_key to your identity hub so that portal injects VCs automatically straight to your identity hub
    - You can omit that and copy curl command, paste it into console, change API_KEY by yourself (identity hub's super-user key) and run the command
5. [If you decided to use PSNC managed connector] Register in the dataspace's virtual connector - click 'Register now' in the Connectors page, and provide your participant name which will be used as login
6. Check your offers in Federated Catalog browser

## 10. Verify deployment

```bash
make ps
make logs SERVICE=connector
```

Useful checks:

- Connector: `https://<CONNECTOR_HOST>/api`
- Dashboard: `https://<DASHBOARD_HOST>`
- Vault health: `${VAULT_ADDRESS}/v1/sys/health`

### API paths

- Management API: `https://<CONNECTOR_HOST>/api/management/v3/…`, or
  `…/api/management/v5beta/participants/<participant-context-id>/…` in virtual mode.
- DSP: `https://<CONNECTOR_HOST>/api/dsp/<participant-context-id>/2025-1`,
  protocol string `dataspace-protocol-http:2025-1`.
  `GET <dsp>/.well-known/dspace-version` needs no auth and is the quickest check that the
  participant context resolves.
- Federated catalog: since EDC 0.17.0 its REST API is served on the *management* context at
  `<FEDERATED_CATALOG_ADDRESS>/api/catalog`, and queries go to
  `<FEDERATED_CATALOG_ADDRESS>/api/catalog/v4/catalogs/request`.
- The connector log should show `seeded participant context configuration for
  '<participant_context_id>'` at boot. `No configuration found for participant context`
  means `PARTICIPANT_CONTEXT_ID` is missing or wrong.

## 11. Stop or clean up

Stop services:

```bash
make down
```

Stop and remove volumes (destructive):

```bash
make clean
```
