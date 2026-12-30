# Docker Deployment Guide

This is the only deployment instruction you need for this folder.
It covers the full flow of deployment using:

- `docker-compose.yaml`
- `.env`
- `secrets/` (one authored file of credentials, plus the Vault tokens)

## Introduction

This guide covers deployment and bootstrap of Data Space participant services on Linux hosts.
Recommended platform is Linux on amd64/x86_64 architecture. It does not cover VM provisioning itself, only service deployment and configuration.

### Profiles

The connector, Identity Hub and dashboard are the same for every data space. What differs is the
data space's addresses, the image tag and, for SAGE, the iSHARE integration. A profile
(`../profiles/<name>/`) carries those values and `make init PROFILE=<name>` writes them into `.env`:

| Profile | Data space | Image tag | iSHARE |
| --- | --- | --- | --- |
| `default` | any: you fill in the data space addresses | `latest` | no |
| `ceads` | CEADS | `latest` | no |
| `sage` | SAGE | `latest` | yes, see [profiles/sage/README.md](../profiles/sage/README.md) |

Without `PROFILE`, `make init` uses `default`. To switch an existing deployment to another
profile run `make init PROFILE=<name> FORCE=true`: it replaces `.env`, so re-apply your own edits afterwards.

### Onboarding options

| Option | You deploy | Onboarding |
| --- | --- | --- |
| **PSNC managed virtual connector** | nothing | register on the Connectors page of the Data Space Portal [Onboard to dataspace as a participant](#9-onboard-to-dataspace-as-a-participant) |
| **Your own connector** (single-tenant) | this guide, single-tenant mode | run the bootstrap steps below |
| **Your own virtual connector** | this guide, virtual mode | run the bootstrap steps below & provision each tenant |

#### Running your own connector

Follow this guide instead when you would rather run the connector yourself to keep the
data plane, keys and logs in your own infrastructure, or to reach data sources only your
network can access. You can deploy it single-tenant for yourself, or deploy your own virtual
connector and host several participants on it, for instance to share it with other
participants. Both are supported; see
[Virtual connector mode](#44-virtual-connector-mode---optional-skip-unless-you-need-it).

A data space can ask for more than a running connector; for SAGE that is a registration in the iSHARE
Participant Registry, see [Profiles](#profiles).

### Version

This deployment targets **EDC v0.17.0** and dataspace protocol **2025-1**. Images are
published as `psncedcmvds/*:<tag>`; the profile you pick in `make init` sets the tag.

| Tag | EDC version | Notes |
| --- | --- | --- |
| `latest` | v0.17.0 | newest stable release; all profiles use it by default |
| `v0.10.0-dcp` | v0.17.0 | adds virtual connector support |
| `v0.9.2-dcp` | v0.14.0 | previous major version |

The profile sets `IMAGE_TAG` in `.env`; change it there to pin a build. Every publish also gets
an immutable `sha-<short-commit-sha>` tag; use that, or a release tag such as `v0.11.0`, to pin one.

### Migration

#### Upgrading an existing EDC 0.14.0 deployment (wipes connector, identity hub databases)

If you already have an EDC v0.14.0 connector deployed.

Using the updated instruction do the following steps:

1. Update this instruction directory to the 0.17.0 version (`git pull`, or re-download it).
   The migration patches `.env` only - it does not update `docker-compose.yaml` or the
   config templates, and it refuses to run against the 0.14.0 ones.
2. `make init PROFILE=<name>` - creates `.env`, `secrets/values.env` and `secrets/vault.env` if
   they are missing; an existing `.env` is left alone (see [Profiles](#profiles))
3. Set `IMAGE_TAG` in `.env` to `latest` (or a version tag, see [Version](#version)); a `.env`
   carried over from 0.14.0 still names the old one.
4. `make migrate-edc-v0.14.0-to-v0.17.0 DRY_RUN=true` to preview, then the same without
   `DRY_RUN` to apply

It makes the adjustments for you: adds the settings 0.17.0 introduced to `.env`, moves your
passwords and keys from `.env` into `secrets/values.env` and the Vault keys from
`.env.secrets` into `secrets/vault.env` (it stops, before deleting anything, if a credential
is still a placeholder there), re-renders the generated config, replaces the databases,
pulls the new images and recreates the stack, and re-runs the Vault unseal and Identity Hub
bootstrap.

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
- **Deployments bootstrapped by an earlier version of this guide publish a shared signing
  key.** Earlier versions created the Identity Hub participant context with a public key
  checked into this repository, whose private half is not yours. Replace it with
  `make set-participant-key REVOKE=true`: it generates a key pair of your own and drops the
  old key from the DID document; the stored VCs stay. `make verify-identity-hub` reports a
  DID document whose key does not match the Vault. See
  [The participant's signing key](#the-participants-signing-key).
- **Earlier versions also created the dashboard user `test` with the password `edc`**, which
  can manage your connector. Set `DASHBOARD_USER_PASS` in `secrets/values.env` and
  re-run `CREATE_DASHBOARD_USER=true RESET_PASSWORDS=true make configure-keycloak-full`: without
  `RESET_PASSWORDS`, the password of an existing user is left as it is. The Keycloak service now
  needs the Keycloak 26 settings of this `docker-compose.yaml` (`KC_REALM_PROFILE`, and
  `KC_BOOTSTRAP_ADMIN_*` in the `keycloak.env` that `make render` generates), so update it
  together with this guide.

#### Upgrading a deployment made with an older instruction

For a deployment made with an earlier version of this instruction, and for one made from the
`SAGE-related` or `CEADS-related` instruction or from the `develop` instruction before the profiles
(images tagged `sage-latest`, `ceads-latest`, `main-latest`). All data spaces now run one image
set (`vX.Y.Z` and `latest`) and differ only in profile. Your values, secrets, Vault, databases and
Keycloak data stay: the upgrade reads your old files, builds the new `.env` and `secrets/*.env` from the new templates with your values,
and recreates the containers on the same volumes. Connector nodes use the plain
`identity-provider` Keycloak image in every profile.

1. Update this directory to the new version (`git pull`, or unpack the new release over it); the
   upgrade then works in place, and the files it replaces are saved in `upgrade-backup-<time>/`.
   You can also check the new version out into another directory and pass the old one as
   `OLD=/path/to/old/docker`.
2. Check what would happen. Nothing is changed:

   ```bash
   make upgrade DRY_RUN=true
   ```

   Without `PROFILE` the upgrade keeps the profile the deployment was made from: the one
   `make init` recorded (`DEPLOYMENT_PROFILE` in `.env`) or, for a deployment made before that,
   the profile with the same `ISSUER_DID`. If neither matches, it uses `default` and says so in
   the report. `PROFILE=<name>` picks another profile, and the report shows the change.

   The report names the layout it recognised, every value it keeps, forces or finds new, values
   that exist only in your old files (custom edits), whether the volumes of the old stack exist,
   whether `docker compose config` accepts the new files, whether the new images exist and what
   changes in the rendered service config. Any blocking problem ends with a non-zero exit code;
   fix it and run again.
3. Upgrade:

   ```bash
   make upgrade IMAGE_TAG=v0.11.0 BACKUP=true
   ```

   It asks before it deploys. `BACKUP=true` first dumps the three databases to `./backup`. Then it
   writes the new files (previous ones are saved in `upgrade-backup-<time>/`), renders, pulls the
   images, unseals Vault, runs `make up`, waits for the containers to be healthy and runs
   `make verify-identity-hub`. `SKIP_PULL=true` uses images that are already present, `YES=true`
   skips the question, `OLD_PROJECT=<name>` is for a stack that did not run under its directory
   name.
4. Read `upgrade-report.md`. Values that are new and secret (nothing existed before) are generated
   by `make generate-secrets`; for a database credential of an existing volume set the existing
   value instead. Keys only your old files had are saved in `.env.old-only` and are not used.
5. Once the new version works, `make upgrade-cleanup` removes `upgrade-backup-*/`,
   `upgrade-report.md` and `.env.old-only`. The database dumps in `./backup` stay unless you add
   `DUMPS=true`.

Notes: the new `.env` gets `COMPOSE_PROJECT_NAME` of the old stack when the directory name differs,
so the volumes are reused; never run `make clean` or `docker compose down -v`, which delete them.
`IMAGE_TAG` is replaced by the profile's tag (or the one you pass); pin a release such as
`v0.11.0` rather than `latest`.

The Vault service token is carried over unchanged. It has no period and expires 32 days after it was
made: after the upgrade run `make vault-init` and `make up` once, see
[7.3](#73-service-token-renewal).

Rollback: the data is in the same volumes and the images did not migrate it. In place:
`git checkout <your old version>`, copy the files from `upgrade-backup-<time>/` back and run
`make up`. With `OLD=` the old directory is untouched: run `make up` there with the old `IMAGE_TAG`.

Deployments that were not made from this instruction: change the image names and tags to
`psncedcmvds/<image>:v0.11.0` (the Keycloak image is `identity-provider`), add the new settings
(`ISHARE_ENABLED`, `ISHARE_VC_ISSUER_DID`, `CREDENTIAL_*`, `DASHBOARD_BRAND_ID`, `CAPABILITIES_ROUTE_PATH`, listed in the profile),
keep your secrets as they are and recreate the containers.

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
- `htpasswd` (from apache2-utils / httpd-tools; used by `make generate-secrets`)
- Python 3
- `pip` (for Python dependencies used by Keycloak bootstrap scripts)

## 2. Initialize config files

```bash
make init PROFILE=<default|ceads|sage>
```

This creates:

- `.env` from `.env.example` plus the profile's `profile.env`, see [Profiles](#profiles). Without `PROFILE` it is the `default` profile
- `secrets/values.env` from `secrets/values.env.example` - every credential, in one place
- `secrets/vault.env` from `secrets/vault.env.example` - filled in by the Vault init step

Install Python dependencies for Keycloak bootstrap scripts:

```bash
make python-deps
```

## 3. Generate credentials

```bash
make generate-secrets
```

This fills every `CHANGE_ME` in `secrets/values.env` with the commands listed below and
leaves values you already set alone, so it is safe to run again. It needs `openssl` and
`htpasswd` (package `apache2-utils` on Debian/Ubuntu, `httpd-tools` on RHEL/Fedora).

At the end it prints the Traefik dashboard password - only its hash is stored, so save it
then. `DSH_API_KEY`, if the data space hub requires one, comes from your data space
operator: fill it in by hand.

To set a value yourself, replace its `CHANGE_ME` before running the target, or edit the
file afterwards - the commands below generate the same kinds of values. The file is read
by bash, so single-quote any value that contains `$`, spaces or quotes.

### 3.1 Strong passwords (by hand)

`make generate-secrets` uses this for every password and key:

```bash
openssl rand -base64 32 | head -c 32; echo
```

For `IDENTITY_HUB_SUPERUSER_KEY`, generate value in format `base64(username).base64(secret)` with:

```bash
IH_USER="super-user"; IH_SECRET="super-secret-key"; printf "%s.%s\n" "$(printf '%s' "$IH_USER" | base64 | tr -d '\n')" "$(printf '%s' "$IH_SECRET" | base64 | tr -d '\n')"
```

For random secret (recommended, and what `make generate-secrets` does), use:

```bash
IH_USER="super-user";  IH_SECRET="$(openssl rand -base64 32 | tr -d '\r\n')"; printf '%s.%s\n' \
  "$(printf '%s' "$IH_USER" | openssl base64 -A)" \
  "$(printf '%s' "$IH_SECRET" | openssl base64 -A)"
```

### 3.2 Traefik basic auth value (by hand)

1. Generate a random password and save it temporarily:

```bash
TRAEFIK_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)"; echo "$TRAEFIK_PASS"
```

2. Generate the value for `TRAEFIK_BASIC_AUTH`:

```bash
htpasswd -nb admin "$TRAEFIK_PASS" | sed -e 's/\$/\$\$/g'
```

3. Copy output (format: `admin:$$apr1$$...`) into `secrets/values.env` as:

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
#### 4.2 Provided by the dataspace

The profile fills in `ISSUER_DID` (it must equal the Data Space Hub's issuer DID, or every
credential from the hub is rejected), `FEDERATED_CATALOG_ADDRESS` (the catalog publishes its DID itself)
and `DATASPACE_HUB_URL`. The SAGE profile also sets `ISHARE_VC_ISSUER_DID=did:web:vc-issuer.gdds.eu`;
that issuer is trusted only for `PartyIdCredential`, `FrameworkComplianceCredential`, `TrustedParticipantCredential` and `DataspaceParticipantCredential`.
The `default` profile leaves placeholders to replace; for SAGE and CEADS they are set, see
[profiles/](../profiles/). `DSH_API_KEY` is in `secrets/values.env`.

`TRUSTED_ISSUER_LIST_URL` is set where the data space publishes a signed trusted issuer list, which is then the only source of
trusted issuers. The connector stops accepting credentials if it cannot refresh the list for 24 hours.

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

- Images:
  - `IMAGE_TAG` - tag for connector dashboard, keycloak, identity-hub, consumer-backend (the
    profile sets it; the default is `latest`)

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
| `CONNECTOR_STS_CLIENT_SECRET_ALIAS` | the seed context's alias, e.g. `anonymous-sts-secret` |
| `COMPOSE_PROFILES` | must include `keycloak` and `identity` |

The seed context is a placeholder the connector boots with; real tenants are added later and
do not use it. Never make a tenant's login the seed context: at every boot the connector
rewrites the seed context's stored configuration from its global settings, which would replace
the tenant's own keys and STS client. The bare `/capabilities` answers for the seed context;
tenants register `/capabilities/<login>`.

With the `sage` profile the runtime needs an iSHARE identity of its own too, even when no
tenant has one, see [profiles/sage/docker.md](../profiles/sage/docker.md).

#### 4.5 Profile-specific settings

Some profiles add their own settings and steps. The `sage` profile requires the iSHARE integration,
see [profiles/sage/docker.md](../profiles/sage/docker.md). `default` and `ceads` need nothing here.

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
- writes `VAULT_UNSEAL_KEY`, `VAULT_ROOT_TOKEN`, and one shared `VAULT_SERVICE_TOKEN` to `secrets/vault.env`
- **seeds the transfer-callback API key** (`consumer-callback-api-key`, value = `CONNECTOR_API_KEY`): the connector sends `X-Api-Key` on the transfer callback, resolving this value from the vault; consumer-backend verifies the same key (`EDC_API_KEY`)
- writes snapshot to `secrets/vault.env`
- prints and checks `${VAULT_ADDRESS}/v1/sys/health` (if `VAULT_ADDRESS` is set)

Run it before the first `make up`. It is not run automatically. Running it again on an initialized
Vault is safe and mints a new service token, see [7.3](#73-service-token-renewal).

Token model in this deployment:

- `VAULT_UNSEAL_KEY`: only for `vault operator unseal`
- `VAULT_ROOT_TOKEN`: admin token used by init script to configure Vault
- `VAULT_SERVICE_TOKEN`: one runtime token used by both Connector and Identity Hub, with a period of
  28 days that the runtimes renew themselves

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
`VAULT_KEY_THRESHOLD=1`) kept in `secrets/vault.env`. To split it across several key holders, set
both values in `.env` **before** `make vault-init`:

```env
VAULT_KEY_SHARES=5
VAULT_KEY_THRESHOLD=3
```

The shares are then printed once and stored nowhere — distribute them immediately, they
cannot be recovered. `make vault-unseal` prompts for `VAULT_KEY_THRESHOLD` of them, or reads
them from `VAULT_UNSEAL_KEYS` (comma-separated) for non-interactive runs.

Do not put `VAULT_UNSEAL_KEYS` into `.env` or `secrets/vault.env`: that returns every share to the
Vault host and undoes the split. Changing the threshold on an existing Vault needs
`vault operator rekey`, not a re-init.

### 7.3 Service token renewal

`make vault-init` creates the service token with a period of 28 days. The Connector and Identity Hub
renew it themselves (`edc.vault.hashicorp.token.scheduled-renew-enabled=true` in the properties
templates): at every start and once more 24 hours before the period ends. A renewal extends the same
token, so nothing is re-rendered and no restart is needed.

A token made without a period (every token made by `make vault-init` before this version) expires 32
days after it was made. Then the Identity Hub cannot read the Vault ("invalid token"), every call with
the super-user key answers 500, `make verify-identity-hub` fails, and DCP signing and data source
secrets stop working.

**After upgrading, run once:**

```bash
make vault-init
make up
```

`make vault-init` mints a new token and writes it to `secrets/vault.env` (it needs `VAULT_ROOT_TOKEN`
there); `make up` renders it into the configuration and recreates the Connector and Identity Hub.
`make upgrade` carries the old token over unchanged, so run both after the upgrade too.

If a renewal fails (for example the Vault is sealed or unreachable at that moment) the runtime logs
`Scheduled token renewal failed` and does not try again. Restart the Connector and Identity Hub within
24 hours (`docker compose restart connector identity-hub`; not `make restart`, which also restarts
the Vault and leaves it sealed): a start renews the token. A token that expired anyway (both stopped for
longer than 28 days, or a failed renewal nobody noticed) needs `make vault-init` and `make up` again.
Do not use the root token as `VAULT_SERVICE_TOKEN`. It cannot be renewed, and the runtime then logs a
warning at every start that contains the token itself. If you do, set
`edc.vault.hashicorp.token.scheduled-renew-enabled=false` in `common/config/connector.properties.template`
and `identity-hub.properties.template`.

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
(it checks `VAULT_SERVICE_TOKEN` in `secrets/vault.env`), and expects Vault to be unsealed — run
`make vault-unseal` after a host or container restart.

## 8.1 Configure Keycloak bootstrap entities

After services are up (especially when `keycloak` profile is enabled), run:

```bash
make configure-keycloak-full CREATE_DASHBOARD_USER=true
```

`CREATE_DASHBOARD_USER=true` makes it create the dashboard user (`DASHBOARD_USER_NAME`,
`DASHBOARD_USER_PASS`); without it no user is created, and an existing one only gets its
management API claims. This runs:

- participant bootstrap (`configure_participant.py`)
- connector bootstrap (`participant_ensure_connector.py`)

Both scripts read configuration from system environment variables exported from `.env` and `secrets/` by Makefile.

## Where the credentials live

Every credential is authored once, in `secrets/values.env`. `make render` fans that out
into one file per service under `.generated/secrets/`, and docker-compose gives each
container only its own file:

```
secrets/values.env          you edit this        (git-ignored)
secrets/vault.env           the Vault init step writes this
        |
        |  make render
        v
.generated/secrets/connector.env          -> connector
.generated/secrets/connector-db.env       -> connector-db
.generated/secrets/identity-hub.env       -> identity-hub
.generated/secrets/keycloak.env           -> keycloak
.generated/secrets/consumer-backend.env   -> consumer-backend
...
```

This is the same two-layer split the Kubernetes instruction uses in
`vars/secrets.yaml`: a value two services must agree on — a database password, the
connector API key shared with the consumer backend — is written once and appears in both
generated files. No credential is written twice by hand, and none of them sit in
`docker-compose.yaml` or in `.env`.

The generated files are `0600` and the directory is git-ignored. `secrets/values.env.example`
and `secrets/vault.env.example` are the committed templates; they carry placeholders only.

One exception: `TRAEFIK_BASIC_AUTH` is a compose label rather than container
environment, so it cannot come from a per-service file and stays in `secrets/values.env`,
which compose reads directly.

## Where the configuration lives

The connector and Identity Hub settings are one source for both instructions:

| path | what it holds |
| --- | --- |
| `deployment/instruction/common/config/connector.properties.template` | connector settings, non-secret |
| `deployment/instruction/common/config/identity-hub.properties.template` | Identity Hub settings, non-secret |
| `deployment/instruction/common/config/secrets.env.example` | the reference list of credentials, with placeholder values |
| `deployment/scripts/render-service-config` | fills the templates from your env file |

After changing `.env` or `secrets/`, run `make up`: it re-renders and recreates exactly the
services whose configuration changed. `docker compose restart` would keep their old
environment.

**Settings go in the properties files, credentials go in the environment.** EDC reads the
properties file first and then the environment, and the environment wins, so a credential
never has to appear in the file. That split is also why the same templates work for both
deployments: only the way secrets are delivered differs (per-service env files here, a `Secret`
object on Kubernetes).

`secrets.env.example` is the model for every place these values are kept — this
deployment, the Kubernetes one, and the private inventory repository. It lists each
credential with the EDC property it maps to, and carries placeholders only.

Settings whose names contain a hyphen, such as
`edc.vault.hashicorp.token.renew-buffer`, can only be expressed in the properties file;
environment variables cannot represent them. They used to be smuggled in through
`JAVA_TOOL_OPTIONS`, which is no longer needed.

## 8.2 Bootstrap and verify full dataspace

### Where these scripts live

The dataspace and Keycloak bootstrap scripts are shared with the Kubernetes
instruction and are kept in one place only:

| script | purpose |
| --- | --- |
| `deployment/scripts/render-dataspace-config` | turns `.env` + `secrets/` into the config directory below |
| `deployment/scripts/init-identity-hub` | creates the super-user, AES key and participant context |
| `deployment/scripts/verify-identity-hub` | checks the resulting state |
| `deployment/scripts/register-virtual-participant` | provisions one tenant on a virtual connector |
| `deployment/scripts/set-participant-key` | uploads or rotates the participant signing key |
| `deployment/scripts/keycloak/` | Keycloak bootstrap (`configure_participant.py`, `participant_ensure_connector.py`) |

Use them through `make` — the Makefile locates them, passes the right paths for this
deployment and renders their config first. Call them directly only if you need a flag
the Makefile does not expose.

If you received this directory on its own, without the repository around it, copy the
scripts in once:

```bash
make bundle-shared-scripts SHARED_SCRIPTS_SRC=/path/to/deployment/scripts
```

That places them in `./scripts/shared/`, where every target below picks them up
automatically. `make` tells you to do this if it cannot find them.

### Running them

Config for these scripts is auto-rendered from `.env` and `secrets/` into:

- `.generated/dataspace-config`

Initialize the dataspace (Identity Hub super-user, AES encryption key, your signing key pair and
the participant context; Verifiable Credentials are requested through the Data Space Portal):

```bash
make init-identity-hub
```

Preview it first — this reports every call it would make and changes nothing:

```bash
make init-identity-hub dry-run
```

Write it as a bare word, not `--dry-run`: `make` claims `--dry-run` as its own flag
and would only print the recipe. The same applies to `force-superuser` below.

Possible variant:

```bash
make init-identity-hub PARTICIPANT=participant
```

Verify dataspace state using the same config directory:

```bash
make verify-identity-hub
```

It checks the Identity Hub participant context, the stored Verifiable Credentials, the DID
document and its service endpoints, that the DID document publishes the signing key held in
Vault, that the DSP endpoint answers, and that `/capabilities` returns a token advertising your
DID and DSP endpoint. It ends by printing the `capability_url` to register in the Participant
Registry.

Verbose verification output:

```bash
make verify-identity-hub VERIFY_VERBOSE=true
```

The make targets re-render that directory from `.env` on every run. To use a config
directory you maintain by hand - several participants, for instance - call the scripts
directly (`../../scripts/` in a repo checkout, `./scripts/shared/` in a standalone bundle):

```bash
bash ../../scripts/init-identity-hub --config ./my-dataspace-config
bash ../../scripts/verify-identity-hub --config ./my-dataspace-config
```

### The Vault gate

`init-identity-hub` refuses to run when the Vault is sealed or uninitialized, and stops
before creating anything:

```
FAIL: Vault at https://vault.example.com is SEALED. Unseal it first ('make vault-unseal' ...)
```

Every phase after that writes secrets to the Vault, so continuing would create the
super-user and then fail — leaving a half-initialized Identity Hub that used to require
wiping the database volume. Run `make vault-unseal` (or `make vault-init` on a fresh
deployment) and start again.

### The participant's signing key

`init-identity-hub` generates a P-256 signing key pair on its first run and stores both
halves in your Vault, under the alias `key-1` (`identity_hub.private_key_alias`), and
registers it as the participant's key pair. The public half goes into the DID document. There is nothing to
prepare and no key material in this repository.

Re-runs reuse whatever is already in the Vault, so the key survives a repeated
`make init-identity-hub`.

**To use your own key**, put the private half in the Vault *before* the first run — the
script picks it up instead of generating one, and derives the public half from it:

```bash
vault kv put secret/key-1 content=@my-private-key.pem
```

Set `identity_hub.private_key_alias` in the rendered participant file if you use a
different alias.

**To replace the key on a running deployment**, use the dedicated target — it uploads the
pair to the Vault *and* publishes the new public half, which has to happen together:

```bash
make set-participant-key KEY=./my-key.pem   # upload your own
make set-participant-key                    # rotate to a freshly generated one
make set-participant-key dry-run            # preview either of the above
```

It takes the Identity Hub address, the API key and the Vault from the same rendered
config the other targets use, so there is nothing else to pass; `PARTICIPANT=<name>` picks
one when the config holds several. The Identity Hub deletes the old private key from the
Vault, but keeps the old public key in the DID document so that what it already signed
still verifies. If the old key leaked, add `REVOKE=true` to drop it from the DID document
at once.

Counterparties cache DID documents (five minutes by default in EDC,
`edc.did.resolver.cache.expiry`), and the old private key is gone, so for up to that long
after a replacement they reject this participant's requests. Plan it like a short outage.

The connector's data plane signs and verifies transfer (EDR) tokens with its own pair of
Vault entries, `key-1` and `<your-did>#key-1`. The first run stores the DID key there, which
the Identity Hub deletes when it is replaced, so `set-participant-key` then stores a new,
separate pair under those names. Nothing verifies EDR tokens against the DID document, so
the connector needs no change or restart; transfers started before the replacement have to
be started again.

Overwriting the Vault entry by hand is not enough and fails silently: the DID document
keeps advertising the old public key, so every counterparty rejects your signatures.
`make verify-identity-hub` compares the two and reports such a mismatch.

### Recreating the super-user

If a previous run left a super-user you need to replace, recreate it instead of wiping
the database volume.

The bootstrap endpoint is unauthenticated, so this destructive path is off by default
and has to be enabled on the Identity Hub itself. In `.env`:

```bash
IDENTITY_HUB_SUPERUSER_OVERWRITE_ENABLED=true
```

To give the super-user a new API key at the same time, set `IDENTITY_HUB_SUPERUSER_KEY` in
`secrets/values.env`, or set it to `CHANGE_ME` and run `make generate-secrets`. Then:

```bash
make up
make init-identity-hub force-superuser
```

`make up` re-renders the config and recreates the Identity Hub with it; a plain
`docker compose restart` is not enough, because it keeps the container's old environment and
with it the old key.

This deletes the existing super-user participant context together with its keys and
creates it again, so the API key from `IDENTITY_HUB_SUPERUSER_KEY` takes effect. It only
touches the super-user — other participant contexts are left alone. Preview it with
`dry-run` first.

Set `IDENTITY_HUB_SUPERUSER_OVERWRITE_ENABLED` back to `false` and run `make up` once you
are done. Without it, `force-superuser` is refused with HTTP 403 and nothing changes.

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
| the dashboard sign-in (`DASHBOARD_USER_NAME` in `.env`, `DASHBOARD_USER_PASS` in `secrets/values.env`) as **provisioner** of the seed context | it administers the connector; `make register-virtual-participant` signs in with it |

Run `make configure-keycloak-full CREATE_DASHBOARD_USER=true` before adding tenants, and again
after switching an existing deployment to virtual mode. On a deployment whose Keycloak is already in use, `make
configure-management-claims` adds just this part (attributes, mappers, scopes, the dashboard
user's claims) and touches no password, client secret or client definition. It sets the claims on the existing
`DASHBOARD_USER_NAME` user and creates none. An ordinary (single-tenant) connector gets the same attributes,
mappers and scopes, and the command gives the dashboard user
`participant_context_id=$PARTICIPANT_CONTEXT_ID` and `edc_role=$DASHBOARD_USER_ROLE` (default
`participant`); set both attributes in Keycloak on every other user that should reach the
management API.

Then one command per tenant:

```bash
make register-virtual-participant LOGIN=participant1
```

The login becomes the tenant's participant context id - the last segment of their DID and
the tenant segment of their DSP path. It must be 3-64 characters of `[a-zA-Z0-9._-]`:
Keycloak rejects shorter usernames, Vault rejects long key names.

It creates, per tenant: a P-256 key pair in the shared Vault, the connector participant
context and its config, the matching Identity Hub context (which generates the STS client
secret), and the tenant's Keycloak user carrying the `participant_context_id` and `edc_role=participant` attributes.
It prints a temporary password to hand over out of band; Keycloak forces a change on first
login.

A tenant can have more users: create them in the Keycloak admin console with the same
`participant_context_id` and `edc_role=participant` (both appear on the user's Details tab once
`make configure-keycloak-full` has declared them). Users created before that were stored without
the attributes; set them there the same way.

With the `sage` profile, a tenant that is a party in the iSHARE Participant Registry brings its own CA-issued
certificate. Pass it at registration, or re-run later to add or replace it:

```bash
make register-virtual-participant LOGIN=participant1 P12=./participant1.p12
```

The bundle is validated as in [iSHARE integration](../profiles/sage/docker.md#ishare-integration), stored as
`ishare-key-<login>` / `ishare-cert-<login>`, and the party id read from it goes into the
tenant's participant context config. The command then prints the tenant's `capability_url`,
`https://<CONNECTOR_HOST>/capabilities/<login>` - what the party registers in the PR. A
re-run without `P12` keeps an identity stored earlier; `REMOVE=true` deletes it with the rest.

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
4. [If you deployed a connector] Request your Verifiable Credentials: Connectors page, 'Credentials' next to your connector
    - Give the Identity Hub URL and its super-user key, click 'Check credentials', then 'Request'. The portal stores the credentials straight in your Identity Hub; the key is never saved
    - Or, without giving the key, click 'Get curl commands instead', copy each command, replace API_KEY and run it yourself
    - Request the membership credential: the others refuse your connector until it holds one. With the `sage` profile the membership credential is `TrustedParticipantCredential`; it comes from iSHARE and needs your DID in the Participant Registry first, see [Credentials](../profiles/sage/README.md#credentials)
    - The screen also shows when they expire. Request them again before that

    With the `sage` profile, also set the `capability_url` of your party in the Participant
    Registry to your own connector's `/capabilities`, see
    [Participant Registry registration](../profiles/sage/docker.md#participant-registry-registration).
5. [If you decided to use PSNC managed connector] Register in the dataspace's virtual connector - click 'Register now' in the Connectors page, and provide your participant name which will be used as login
    - With the `sage` profile: if your organisation is a party in the iSHARE Participant Registry, tick "I am a party in the iSHARE Participant Registry" and upload your `.p12` (or certificate chain and private key as PEM), at registration or later from the Connectors page. The party id is read from the certificate, and the key is stored in the managed connector's vault
    - With the `sage` profile, set the `capability_url` of your party in the Participant Registry
      to your participant on the managed connector, see
      [profiles/sage/README.md](../profiles/sage/README.md#using-the-psnc-managed-virtual-connector).
6. Check your offers in Federated Catalog browser
7. [Optional] The profile already names the issuers your connector trusts. When the data space changes them, import the new list in the dashboard under Settings, Data space, from `<DATASPACE_HUB_URL>/api/v1/dataspace/credentials`; no restart is needed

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

- Management API: `https://<CONNECTOR_HOST>/api/management/v5beta/participants/<participant-context-id>/…`,
  in single-tenant and virtual mode alike (the single-tenant context is `PARTICIPANT_CONTEXT_ID`). It accepts
  Keycloak bearer tokens only - an `x-api-key` is answered with `{"error":"Missing Authorization
  header"}`. For scripts, sign in as the dashboard user:

  ```bash
  curl -s -X POST https://<KEYCLOAK_HOST>/realms/Organizations/protocol/openid-connect/token \
    -d grant_type=password -d client_id=data-space-users \
    --data-urlencode username=<DASHBOARD_USER_NAME> --data-urlencode password=<DASHBOARD_USER_PASS> | jq -r .access_token
  ```

  Management `/v3/…` is no longer served: it ignored the tenant, so on a virtual connector every
  token listed, read and deleted the entities and EDRs of every participant context. To migrate a
  script or client, replace `/api/management/v3/` with
  `/api/management/v5beta/participants/<participant-context-id>/`; EDRs are at
  `…/edrs/<transfer-process-id>/dataaddress` and `…/edrs/request`. The token must carry the claims
  `role` (`participant`), `participant_context_id` and the scopes `management-api:read`/`:write`,
  which `make configure-management-claims` sets on the dashboard user. A v5beta contract request needs at
  least one permission and one prohibition, so an offer with an empty policy cannot be negotiated.
- DSP: `https://<CONNECTOR_HOST>/api/dsp/<participant-context-id>/2025-1`,
  protocol string `dataspace-protocol-http:2025-1`.
  `GET https://<CONNECTOR_HOST>/api/dsp/<participant-context-id>/.well-known/dspace-version`
  needs no auth and is the quickest check that the participant context resolves.
- Capabilities: `https://<CONNECTOR_HOST>/capabilities` (and `…/capabilities/<login>` per tenant
  in virtual mode).
- Federated catalog: the connector holds the default catalog, `edc.federatedcatalog.address`
  (`<FEDERATED_CATALOG_ADDRESS>/api/dsp/2025-1`) in `connector.properties`; the catalog's DID comes from
  `<FEDERATED_CATALOG_ADDRESS>/api/dsp/.well-known/federated-catalog`. Without an address participants
  start with no catalog and add one in Settings. Each participant starts with it and can change its list at runtime in the
  dashboard's Settings page. The dashboard asks a catalog over DSP through the connector,
  `POST /api/management/v5beta/participants/<participant-context-id>/federated-catalogs/<name>/request`
  (`default` for the configured one). The catalog checks the connector's credentials and lists only
  the offers whose access policy this participant satisfies.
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

## 12. Troubleshooting

### `Token request failed with status 400: {"error":"invalid_client",...}` in the connector log

The Participant Registry does not accept your party's client assertion: the certificate in
Vault does not belong to `ISHARE_CLIENT_ID` (for example a bundle of another party), or the
party is not registered, or not with that certificate. `make upload-ishare-identity P12=...
DRY_RUN=true` prints the party id the certificate carries, which must equal `ISHARE_CLIENT_ID`
and `ISHARE_PR_ISS`. Upload the right bundle, or ask the operator to attach that certificate to
your party.

### Transfers end `TERMINATED` with `JWSSigner cannot be generated for private key 'key-1'`

The data plane signing key is missing from the Vault - a signing key replaced with an earlier
version of `set-participant-key` deleted it. `make verify-identity-hub` reports it; run
`make set-participant-key` once more, it stores a new data plane pair. See
[The participant's signing key](#the-participants-signing-key).

### `No public key could be resolved for key-ID '<your-did>#key-1'` on a transfer

The data plane verifies transfer tokens with the Vault secret `<your-did>#key-1`. Re-run
`make init-identity-hub`: it derives the public key from `key-1` and stores it. See
[The participant's signing key](#the-participants-signing-key).

### Contract negotiation fails with DSP `401` and reason `"Unauthorized"` (no trailing period)

A token arrived and failed verification. The usual causes: the requester's Identity Hub cannot
answer presentation queries (`edc.jsonld.https.enabled`, rendered by this guide), missing
Verifiable Credentials (`make verify-identity-hub` lists them, the portal's Credentials screen also
shows expired and revoked ones), one side still running a version or profile that uses other
credentials, or a DID document publishing a key the
Identity Hub does not hold (`make set-participant-key`). The reason `"Unauthorized."`
(with a period) means no token was presented at all. A crawled catalog proves little: answering
a catalog request only verifies the caller, it never queries your own Identity Hub.

### Your offers do not show up in the federated catalog

Run `make verify-identity-hub`. With the `sage` profile also check the
[Participant Registry registration](../profiles/sage/docker.md#participant-registry-registration) (role, tag,
dataspace agreement, `capability_url`). The federated catalog
refreshes its target list every minute and logs each party it skips, with the reason.

### The dashboard shows "Insufficient permissions" although the user has every role

Check the connector log for:

```
[Delegated API Authentication] JWKSet contained 2 matching keys (desired keyId: '<kid>'), where only 1 is expected. Will abort!
```

This is not an authorization problem. Token validation fails before audiences or roles are ever looked at, the connector answers `401`, and the dashboard turns that into its access-denied banner. The realm publishes two JWK entries under one `kid`, which happens when the same key pair is imported into both the `rsa` (`use=sig`) and `rsa-enc` (`use=enc`) key providers — Keycloak derives the `kid` of an imported key from the
public key itself, so both entries collide. Verify from anywhere:

```bash
curl -s https://<keycloak>/realms/<realm>/protocol/openid-connect/certs \
  | jq '[.keys[] | {kid, use, alg}]'   # every kid must be unique
```

Connectors built from this repo tolerate the collision — they pick the signature key and log it once, see [`src/shared-extensions/auth-composite/README.md`](../../../src/shared-extensions/auth-composite/README.md). The JWK Set still violates RFC 7517 §4.5 and will break other consumers, so fix it in Keycloak as well by giving the encryption provider its own key pair (`rsa-enc-generated`). The signing provider keeps its certificate, so anything relying on it — including iSHARE `x5c` client assertions — is unaffected.

### Raising the connector log level

The runtime reads its log level from a program argument only (`--log-level=DEBUG`), and the image entrypoint is `java $JVM_ARGS -jar /app/app.jar`, which has no slot for one — `JVM_ARGS` is placed before `-jar`, where the JVM rejects it. Raising the level currently requires an entrypoint change.
