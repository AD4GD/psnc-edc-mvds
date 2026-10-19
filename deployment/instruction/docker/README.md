# Docker Deployment Guide

This is the only deployment instruction you need for this folder.
It covers the full flow of deployment using:

- `docker-compose.yaml`
- `.env`
- `secrets/` (one authored file of credentials, plus the Vault tokens)

## Introduction

This guide covers deployment and bootstrap of Data Space participant services on Linux hosts.
Recommended platform is Linux on amd64/x86_64 architecture. It does not cover VM provisioning itself, only service deployment and configuration.

### Onboarding options

| Option | You deploy | Onboarding | Your `capability_url` in the Participant Registry |
| --- | --- | --- | --- |
| **PSNC managed virtual connector** | nothing | register on the Connectors page of the Data Space Portal [Onboard to dataspace as a participant](#9-onboard-to-dataspace-as-a-participant) | `https://sage-public-connector-sage-data-space.apps.bst2.paas.psnc.pl/capabilities/<your-login>` |
| **Your own connector** (single-tenant) | this guide, single-tenant mode | run the bootstrap steps below | `https://<CONNECTOR_HOST>/capabilities` |
| **Your own virtual connector** | this guide, virtual mode | run the bootstrap steps below & provision each tenant | `https://<CONNECTOR_HOST>/capabilities/<tenant-login>` per tenant |

SAGE is an iSHARE-based dataspace: every participant is a party in the iSHARE Participant
Registry (PR), and other participants find and admit you through that registration. The
federated catalog lists the parties registered for the dataspace and reads each party's
`capability_url`; the `/capabilities` document behind it tells them your DID and your DSP
endpoint. A party without a working `capability_url` stays invisible to the catalog, and the
dataspace guards of other connectors reject its requests.

#### Using the PSNC managed virtual connector

Using our managed virtual connector means there is nothing to deploy and nothing in the rest
of this guide applies to you, except this one setting: **the `capability_url` of your party in
the Participant Registry must point at your participant on our connector**:

```
https://sage-public-connector-sage-data-space.apps.bst2.paas.psnc.pl/capabilities/<your-login>
```

`<your-login>` is the participant name you choose when you click "Register now" in the Portal.
Set it in your PR registration before you onboard (you know the login you are going to pick),
or update it right after onboarding. The bare `/capabilities`, without your login, answers for
another participant and does not work for you.

You register in the Portal, the data space hub creates your participant context, keys and
dashboard user on our infrastructure, and the sign-in credentials are emailed to the address
on your Portal account. Your DID is issued under our Identity Hub
(`did:web:sage-public-identity-hub-sage-data-space.apps.bst2.paas.psnc.pl:<your-login>`) and
its signing key lives in our Vault. You can offboard from the Portal, which frees your login
for re-registration.

#### Running your own connector

Follow this guide instead when you would rather run the connector yourself to keep the
data plane, keys and logs in your own infrastructure, or to reach data sources only your
network can access. You can deploy it single-tenant for yourself, or deploy your own virtual
connector and host several participants on it, for instance to share it with other
participants. Both are supported; see
[Virtual connector mode](#44-virtual-connector-mode---optional-skip-unless-you-need-it).

Your `capability_url` is then served by your own connector: `https://<CONNECTOR_HOST>/capabilities`
for a single-tenant connector, `https://<CONNECTOR_HOST>/capabilities/<tenant-login>` for each
tenant of your own virtual connector. `make verify-identity-hub` prints the exact value and
checks that it answers.

### Version

This deployment targets **EDC v0.17.0** and dataspace protocol **2025-1**. Images are
published as `psncedcmvds/*:<tag>`. This fork's default is `sage-latest` - the SAGE build, and the only one that bundles the iSHARE extensions.

| Tag | EDC version | Notes |
| --- | --- | --- |
| `latest`, `main-latest` | v0.17.0 | same as `v0.10.0-dcp` |
| `sage-latest` | v0.17.0 | **default for this fork** - `v0.10.0-dcp` plus the SAGE iSHARE extensions |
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
2. `make init` - creates `.env`, `secrets/values.env` and `secrets/vault.env` if they are
   missing; an existing `.env` is left alone
3. Set `IMAGE_TAG` in `.env` to `sage-latest`. Without it the connector has no iSHARE
   extensions, so it boots but drops out of the dataspace's PR-based discovery.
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
  re-run `make configure-keycloak-full`: it resets that user's password. The Keycloak service now
  needs the Keycloak 26 settings of this `docker-compose.yaml` (`KC_REALM_PROFILE`, and
  `KC_BOOTSTRAP_ADMIN_*` in the `keycloak.env` that `make render` generates), so update it
  together with this guide.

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
make init
```

This creates:

- `.env` from `.env.example`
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
then. It also lists what is still marked `PROVIDED_BY_DATA_SPACE` (`CATALOG_API_KEY`):
those values come from your data space operator, as does `DSH_API_KEY` if the data space
hub requires one. Fill them in by hand.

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

`.env.example` already carries the SAGE production values:

| Variable | SAGE value |
| --- | --- |
| `ISSUER_DID` | `did:web:data-space-hub-sage-data-space.apps.bst2.paas.psnc.pl` - must equal the Data Space Hub's issuer DID, or every credential is rejected |
| `FEDERATED_CATALOG_ADDRESS` | `https://federated-catalog-sage-data-space.apps.bst2.paas.psnc.pl` |
| `DATASPACE_HUB_URL` | `https://data-space-hub-sage-data-space.apps.bst2.paas.psnc.pl` |
| `ISHARE_PR_URL` | `https://pr-middleware.gdds.eu` |
| `ISHARE_PR_AUD` | `did:ishare:EU.NL.NTRPL-12345678` |
| `ISHARE_GUARD_DATASPACE_ID` | `EU.DS.GND.SAGE` |
| `CATALOG_API_KEY` | in `secrets/values.env` |
| `DSH_API_KEY` | in `secrets/values.env` |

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
  - `IMAGE_TAG` - tag for connector dashboard, keycloak, identity-hub, consumer-backend (see `.env.example` for the per-variant tags)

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
do not use it. Never make a tenant's login the seed context: at every boot the connector
rewrites the seed context's stored configuration from its global settings, which would replace
the tenant's own keys and STS client. The bare `/capabilities` answers for the seed context;
tenants register `/capabilities/<login>`.

In SAGE, [4.5](#45-ishare-integration) is required for a virtual connector too: the runtime
needs an iSHARE identity of its own whether or not any tenant has one. The dataspace guard refreshes the member set from the Participant Registry for the
whole connector, and `/capabilities` answers for it, so both sign as the runtime's party.
Tenants that are iSHARE parties add their own identity on top, see
[8.3](#83-virtual-connector-adding-tenants---optional-skip-unless-you-need-it).

#### 4.5 iSHARE integration

Required in SAGE. It adds three things to the connector: authenticated Participant Registry (PR)
access, an iSHARE Satellite `/capabilities` endpoint, and a **dataspace guard** that checks every
incoming DSP request (catalog, contract negotiation, transfer) against the PR-derived member set.

Prerequisites:

1. A CA-signed certificate (iSHARE rejects self-signed) and a party registration approved in the
   PR, see [Participant Registry registration](#participant-registry-registration).
2. `IMAGE_TAG=sage-latest` (the image that bundles the extensions).
3. The private key and certificate chain stored in Vault. The CA issues them as a `.p12` bundle
   with a password: the iSHARE test CA through
   [EJBCA enrollment](https://ca7.isharetest.net:8442/ejbca/ra/enrollmakenewrequest.xhtml),
   production through an eIDAS certificate service provider. After `make vault-init` (the
   `identity` profile / key-vault must be running):

   ```bash
   make upload-ishare-identity P12=./acme.p12 DRY_RUN=true
   make upload-ishare-identity P12=./acme.p12
   ```

   The first command only validates, the second stores the key under `ISHARE_VAULT_KEY_SECRET`
   and the chain under `ISHARE_VAULT_CERT_SECRET`. The bundle password is prompted for, or read
   from `ISHARE_P12_PASSWORD`. A key and chain as separate PEM files work too:
   `KEY_PEM=key.pem CERT_PEM=chain.pem` instead of `P12=`.

   Nothing is stored unless the pair would pass the registry: an RSA key of at least 2048 bits
   belonging to the leaf certificate, and a certificate that is currently valid. A PKCS#1 key is
   re-encoded as the PKCS#8 the connector requires, and the chain is stored leaf-first. The
   command prints the party id read from the certificate - the value for `ISHARE_CLIENT_ID`.
   Upload the certificate of the party this connector is registered as: a bundle of another
   party makes the PR answer every token request with `invalid_client`.

Identifiers — these must line up with the PR registration, or `/connect/token` rejects the connector
before any API call happens:

- `ISHARE_CLIENT_ID` and `ISHARE_PR_ISS` — **the same value**: the party's EORI exactly as the
  leaf certificate carries it (subject `serialNumber`, e.g. `EU.EORI.PL7770002062`), not the iSHARE 2.1 DID form.
- `ISHARE_PR_AUD` — the PR's own party id (set for SAGE). For another PR, read it, don't guess:

  ```bash
  curl -s $ISHARE_PR_URL/capabilities | jq -r .capabilities_token \
    | cut -d. -f2 | base64 -d 2>/dev/null | jq -r .capabilities_info.party_id
  ```

For failure signatures and how to read them, see [iSHARE extensions — Troubleshooting](../../../src/shared-extensions/ishare/README.md#troubleshooting).

##### Participant Registry registration

Ask the dataspace operator to register your party, or check your existing registration, with:

| Field | Value | Why |
| --- | --- | --- |
| party id | your EORI, as in the certificate's subject `serialNumber` | the PR checks `client_id` against the certificate |
| certificate | attached to the party | a party without a certificate fails authentication |
| `capability_url` | see the [onboarding options](#onboarding-options) | catalogs and guards read your DID and DSP endpoint there |
| role | `ServiceProvider` | the federated catalog only lists service providers |
| tags | `connector` | the federated catalog only lists parties tagged `connector` |
| agreement (`TermsOfUse` / `AccessionAgreement`) | names the dataspace `EU.DS.GND.SAGE` | catalogs and guards count only members of the dataspace |
| adherence | active | inactive parties are skipped |

The `capability_url` must be reachable from the internet and answer with a signed
`capabilities_token` whose `participant_did` is your DID and which publishes a `connector-dsp`
feature; `make verify-identity-hub` checks both. The federated catalog logs every party it
skips with the reason (`capabilities ... unreachable`, `publish no public feature with id in
[connector-dsp, dsp]`, `no did:web available`).

`.env` settings:

| Variable | Meaning |
|----------|---------|
| `ISHARE_AUTO_INIT` | Fetch a PR token at startup. `false` keeps the extension dormant. |
| `ISHARE_PR_URL` | Base URL of the Participant Registry (Needs backend). |
| `ISHARE_CLIENT_ID` | This participant's iSHARE id as registered in the PR (see above). |
| `ISHARE_PR_ISS` / `ISHARE_PR_AUD` | `iss`/`sub` and `aud` of the PR client assertion. |
| `ISHARE_VAULT_KEY_SECRET` / `ISHARE_VAULT_CERT_SECRET` | Vault secret names for the key and cert chain. |
| `ISHARE_GUARD_ENABLED` | Turn the incoming-DSP membership guard on/off. |
| `ISHARE_GUARD_MODE` | `audit` = log would-be denials but allow; `enforce` = reject non-members. |
| `ISHARE_GUARD_DATASPACE_ID` | Only parties with an agreement for this dataspace count as members (empty = any registered party). |
| `ISHARE_GUARD_ALLOWED_IDS` | Comma-separated DIDs always treated as members — bridge while PR registrations are incomplete. Each entry must equal the calling connector's `edc.participant.id` character for character: the guard compares the caller's DCP identity, which is always its DID, so an EORI never matches, and neither does a DID carrying another environment's host. |

The `/capabilities` endpoint (port 8087) is published by Traefik at `https://${CONNECTOR_HOST}/capabilities`
so other parties' catalog crawlers and guards can resolve this connector's `participant_did`.

Rollout: start with `ISHARE_GUARD_MODE=audit`, confirm the logs list the expected members and that your own identity would pass, then switch to `enforce`.

##### Virtual connector: the runtime's identity and the tenants'

A virtual connector holds two kinds of iSHARE identity:

| identity | Vault names | signs | set up with |
| --- | --- | --- | --- |
| the runtime's own | `ISHARE_VAULT_KEY_SECRET`, `ISHARE_VAULT_CERT_SECRET` | calls made for the whole connector: the guard's member refresh and the default `/capabilities` | `make upload-ishare-identity`, above |
| one per tenant | `ishare-key-<login>`, `ishare-cert-<login>` | calls made as that tenant, and its capabilities at `/capabilities/<login>` | `make register-virtual-participant ... P12=`, see [8.3](#83-virtual-connector-adding-tenants---optional-skip-unless-you-need-it) |

Neither stands in for the other: the registry checks `client_id` against the certificate's
subject `serialNumber`, so every call is signed by the party it claims to be. A tenant without
an identity of its own acts as the runtime's party for its PR calls, but has no
`/capabilities/<login>` (it answers 404) and so cannot be registered in the PR: in SAGE, give
every tenant its own certificate.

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
make configure-keycloak-full
```

This runs:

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
`edc.negotiation.state-machine.iteration-wait-millis`, can only be expressed in the
properties file; environment variables cannot represent them. They used to be smuggled in
through `JAVA_TOOL_OPTIONS`, which is no longer needed.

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
halves in your Vault, under the alias the connector and the Identity Hub are configured
with (`edc.iam.sts.privatekey.alias`, `key-1` by default). The public half goes into the
DID document. There is nothing to prepare and no key material in this repository.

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

Run `make configure-keycloak-full` before adding tenants, and again after switching an existing
deployment to virtual mode. For an ordinary (single-tenant) connector the same command puts a
fixed `role=participant` and `participant_context_id=$PARTICIPANT_CONTEXT_ID` into every token.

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

A tenant that is a party in the iSHARE Participant Registry brings its own CA-issued
certificate. Pass it at registration, or re-run later to add or replace it:

```bash
make register-virtual-participant LOGIN=participant1 P12=./participant1.p12
```

The bundle is validated as in [4.5](#45-ishare-integration), stored as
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
4. [If you deployed a connector] Request for Verifiable Credentials - fill necessary information and:
    - You can pass api_key to your identity hub so that portal injects VCs automatically straight to your identity hub
    - You can omit that and copy curl command, paste it into console, change API_KEY by yourself (identity hub's super-user key) and run the command

    Then set the `capability_url` of your party in the Participant Registry to your own
    connector's `/capabilities`, see [Participant Registry registration](#participant-registry-registration).
5. [If you decided to use PSNC managed connector] Register in the dataspace's virtual connector - click 'Register now' in the Connectors page, and provide your participant name which will be used as login
    - If your organisation is a party in the iSHARE Participant Registry, tick "I am a party in the iSHARE Participant Registry" and upload your `.p12` (or certificate chain and private key as PEM), at registration or later from the Connectors page. The party id is read from the certificate, and the key is stored in the managed connector's vault
    - Set the `capability_url` of your party in the Participant Registry to
      `https://sage-public-connector-sage-data-space.apps.bst2.paas.psnc.pl/capabilities/<your-login>`,
      with the login from the step above - before registering or right after. Without it the
      federated catalog does not list your offers and other connectors' guards reject you.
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
  `…/api/management/v5beta/participants/<participant-context-id>/…` in virtual mode. It accepts
  Keycloak bearer tokens only - an `x-api-key` is answered with `{"error":"Missing Authorization
  header"}`. For scripts, sign in as the dashboard user:

  ```bash
  curl -s -X POST https://<KEYCLOAK_HOST>/realms/Organizations/protocol/openid-connect/token \
    -d grant_type=password -d client_id=data-space-users \
    --data-urlencode username=<DASHBOARD_USER_NAME> --data-urlencode password=<DASHBOARD_USER_PASS> | jq -r .access_token
  ```
- DSP: `https://<CONNECTOR_HOST>/api/dsp/<participant-context-id>/2025-1`,
  protocol string `dataspace-protocol-http:2025-1`.
  `GET https://<CONNECTOR_HOST>/api/dsp/<participant-context-id>/.well-known/dspace-version`
  needs no auth and is the quickest check that the participant context resolves.
- Capabilities: `https://<CONNECTOR_HOST>/capabilities` (and `…/capabilities/<login>` per tenant
  in virtual mode).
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
Verifiable Credentials (`make verify-identity-hub`), or a DID document publishing a key the
Identity Hub does not hold (`make set-participant-key`). The reason `"Unauthorized."`
(with a period) means no token was presented at all. A crawled catalog proves little: answering
a catalog request only verifies the caller, it never queries your own Identity Hub.

### Your offers do not show up in the federated catalog

Check the [Participant Registry registration](#participant-registry-registration) (role, tag,
dataspace agreement, `capability_url`) and run `make verify-identity-hub`. The federated catalog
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

### PR calls fail with `401 unauthorized`

```
Failed to fetch access token: Token request failed with status 401: unauthorized
```

The party id is known to the PR but no registered certificate matches the presented `x5c`. Most often the party exists with **no certificate attached at all**. The full status-code map and how to query what the PR holds for a party are in [iSHARE extensions — Troubleshooting](../../../src/shared-extensions/ishare/README.md#troubleshooting). `ISHARE_CLIENT_ID` and `ISHARE_PR_ISS` must be the same value, and `/capabilities` on the connector is a quick way to confirm the Vault key and chain load correctly: it is public and signed with exactly the same key as the PR client assertion.

### Raising the connector log level

The runtime reads its log level from a program argument only (`--log-level=DEBUG`), and the image entrypoint is `java $JVM_ARGS -jar /app/app.jar`, which has no slot for one — `JVM_ARGS` is placed before `-jar`, where the JVM rejects it. Raising the level currently requires an entrypoint change.
