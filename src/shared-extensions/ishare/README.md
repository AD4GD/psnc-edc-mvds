# iShare Extensions

EDC extensions for iShare integration, split into five modules under this `ishare/` banner:

| Module | Artifact | Responsibility |
|--------|----------|----------------|
| `ishare-core` | `com.psnc.mvds:ishare-core` | JWT signing foundation (key + `x5c` cert chain from Vault), M2M token acquisition/caching, PR client. Provides `IShareTokenService` and `IShareParticipantRegistryClient`. |
| `ishare-participant-registry` | `com.psnc.mvds:ishare-participant-registry` | REST API `/api/ishare/*` (token, parties, trusted_list, dataspaces, frameworks). Depends on core. |
| `ishare-capabilities` | `com.psnc.mvds:ishare-capabilities` | iSHARE v3.0 `/capabilities` endpoint (signed `capabilitiesToken`) on its own web context. Depends on core. |
| `ishare-target-node-directory` | `com.psnc.mvds:ishare-target-node-directory` | Federated-catalog `TargetNodeDirectory` backed by the PR: crawl targets resolved from `/parties` + each party's `/capabilities` (DSP feature URL) instead of a stored list. Each target's id is the party's dataspace DID (did:web, from the `participant_did` capabilities claim), not its EORI, so the DCP token audience matches the target connector. Depends on core. |
| `ishare-dataspace-guard` | `com.psnc.mvds:ishare-dataspace-guard` | Connector-side dataspace membership check on incoming DSP requests (DEM-634): policy-engine post-validators on catalog/negotiation/transfer verify the caller's verified DID against the PR-derived member set (party ids + DIDs read from the capabilities `participant_did` claim). `audit`/`enforce` modes. Depends on core. |

A runtime pulls in `ishare-core` plus whichever of the others it needs (all extensions
auto-register via SPI). Together they provide:
- OAuth2 M2M token management with cache and validity checks
- Access to PR endpoints: `/parties`, `/trusted_list`, `/dataspaces`, `/frameworks`
- iSHARE v3.0 `/capabilities` endpoint returning a signed `capabilitiesToken`
- REST API for integration testing and operational use
- JWT client assertion signing with certificate chain (`x5c` header), aligned with iShare requirements

Build & publish all modules: `./gradlew build publishToMavenLocal`

## Documentation

| Document | Purpose |
|----------|---------|
| [OPENAPI_USAGE.md](OPENAPI_USAGE.md) | OpenAPI import (Postman/Insomnia), API client generation |
| [key-tools/README.md](../../../bin/key-tools/README.md) | Key/CSR generation and Vault upload scripts |

## Dependencies

- EDC v0.17.0
- Nimbus JOSE JWT 9.37.3
- OkHttp 4.12.0
- Jackson 2.15.3
- Swagger Annotations 2.2.20 (OpenAPI 3.0)

## Certificate and Registration Flow (Extension Context)

This extension assumes the key and certificate are prepared outside of the connector runtime.

1. Generate private key and CSR using scripts from `bin/key-tools`.
2. Submit CSR to an iShare-compatible CA.
3. Register participant in PR with the issued certificate chain (`.pem`) and wait for PR admin approval.
4. Store private key and certificate chain in Hashicorp Vault.
5. Configure this extension with Vault secret names.

Important:
- iShare PR requires CA-signed certificates. Self-signed certificates are rejected.
- CSR `organizationIdentifier` (OID `2.5.4.97`) must follow: `NTR<2-letter-country-code>-<Organization-name>`.
- `ishare.pr.aud` must be the official DID/EORI of the PR operator (used as `aud`), not inferred from URL.

Reference links:
- iSHARE eSEALs CSR Guide: https://github.com/iSHAREScheme/eSEALsGuide/blob/main/CSR.md
- iShare test CA enrollment: https://ca7.isharetest.net:8442/ejbca/ra/enrollmakenewrequest.xhtml

## Configuration

Private key and certificate chain are stored in Hashicorp Vault (using the same Vault instance already configured for EDC via `edc.vault.hashicorp.*`). 

```properties
# --- ishare-core (identity + token) ---
ishare.pr.url=https://pr.example.com

# This participant's iSHARE identifier as registered in the PR.
# Used as party_id / iss / sub in the capabilities token, and as the default iss/aud fallback below.
ishare.client.id=EU.EORI.PL7770002062

# iss/sub and aud for the PR token client assertion (they may differ).
# If only one is set, the other mirrors it; if neither is set, both fall back to ishare.client.id.
ishare.pr.iss=EU.EORI.PL7770002062
ishare.pr.aud=did:ishare:EU.NL.NTRPL-12345678

# Vault secret names (stored as: vault kv put secret/<name> content=@file.pem)
ishare.vault.key.secret=ishare-private-key
ishare.vault.cert.secret=ishare-certificate-chain

ishare.auto.init=true

# --- per-participant-context identities (virtual connector) ---
# The settings above are the DEFAULT identity. A single-tenant runtime needs nothing else: the
# default serves every context, and the federated catalog (which sets no
# edc.participant.context.id at all) is unaffected.
#
# A virtual connector hosts several participant contexts and each is its own iSHARE party, so each
# needs its own block. The key is the EDC participant context id:
# ishare.contexts.edwin.client.id=EU.EORI.PL0000000002
# ishare.contexts.edwin.vault.key.secret=ishare-private-key-edwin
# ishare.contexts.edwin.vault.cert.secret=ishare-certificate-chain-edwin
# # optional, mirror the flat rules; default to the context's own client.id
# ishare.contexts.edwin.pr.iss=EU.EORI.PL0000000002
# ishare.contexts.edwin.pr.aud=did:ishare:EU.NL.NTRPL-12345678
# # optional: derived from edc.participant.id by keeping its host and using the context id as the
# # path (did:web:<ih-host>:edwin), which is how the identity hub serves tenants
# ishare.contexts.edwin.participant.did=did:web:ih.example.com:edwin
#
# A context that names a party without its own vault.key.secret / vault.cert.secret is SKIPPED, not
# signed with the default certificate: the PR validates client_id against the certificate's
# serialNumber, so the mismatch surfaces as an opaque token rejection.
#
# Each context is served at /capabilities/<contextId> — that URL is what the party registers as its
# capability_url in the PR. An unknown context is a 404 rather than the default party's document.
# Context ids must not contain dots (they are EDC config path segments).
#
# Tenants onboarded at RUNTIME cannot use the settings above, which are read at boot. Their identity
# comes from the participant context's own configuration (ParticipantContextConfig), which the data
# space hub writes through the management API when the tenant registers:
#   PUT {management}/v5beta/participants/<contextId>/config
#   entries: ishare.client.id (the party's EORI as registered in the PR), plus
#            ishare.vault.key.secret / ishare.vault.cert.secret
# All three are public entries: they name vault secrets rather than holding them, and the
# connector encrypts privateEntries with AES - a runtime with no AES key alias rejects a
# non-empty privateEntries with 500 "Unsupported encryption algorithm: aes".
# Only the party's own values are written. ishare.pr.url and ishare.pr.aud describe the dataspace's
# registry - the same for every party - and stay in the connector's configuration; a context without
# its own aud uses the connector's. The DID is read from edc.participant.id, which the hub writes
# into the same block, so there is no second copy to drift.
#
# The hub derives the vault names as ishare-key-<contextId> / ishare-cert-<contextId> and writes the
# CA-issued key and certificate there itself: iSHARE certificates are issued to a legal entity and
# cannot be generated on the tenant's behalf, so the participant uploads them in the data space
# portal (a PKCS#12 bundle or a PEM pair) when registering or when rotating an expiring one. The hub
# checks the pair before it stores anything - RSA, unexpired, key matching the leaf certificate - and
# takes ishare.client.id from the certificate's subject serialNumber, the copy the PR verifies.
#
# Resolution order per context: boot settings -> participant context configuration -> default.

# --- ishare-capabilities (/capabilities endpoint) ---
# Own web context, configured like every other EDC context:
web.http.capabilities.port=8087
web.http.capabilities.path=/capabilities
# Which bundled template to expose (connector vs FC):
ishare.capabilities.template=capabilities-template-connector.json
# Optional external template override (bundled template used if unset/unreadable)
# ishare.capabilities.file=/app/capabilities-template.json
# Validity of the generated capabilities token in seconds (default 30)
ishare.capabilities.token.validity=30

# --- ishare-target-node-directory (federated catalog only) ---
# No 'registrarSatelliteID' server filter is sent: that ledger field is only sparsely populated, so
# filtering on it silently shrank the target set (same field that made the PR UI's "My Participants"
# tab return a single row). Which satellite registered a party is not a crawl criterion.
# Crawl targets are resolved from the PR on every refresh: GET /parties (paginated) ->
# filter (adherence Active, dataspace agreement, not self, capability_url present) ->
# GET each party's /capabilities -> decode capabilitiesToken -> take the DSP service URL AND
# read the party's dataspace DID (did:web) from the 'participant_did' claim (legacy fallback: the
# 'identity-hub-did' DID-document service).
# The DID becomes the TargetNode id: the crawler uses it as the DSP counter-party id, which DCP puts
# in the self-issued token 'aud'; the target connector validates that against its own
# EDC_PARTICIPANT_ID (a did:web), so using the iSHARE party_id (EORI) there makes every catalog
# request fail with 401. A party whose DID cannot be resolved is skipped (no DCP handshake possible).
# On PR failure the last successfully resolved list is kept. insert/remove via the
# /api/targets management API are no-ops (the PR is the single source of truth).
# Off unless selected: 'sql' (default) leaves the stored directory in place.
psnc.fc.targets.source=ishare
# Only parties holding an agreement for this dataspace id (client-side filter, empty = all):
ishare.nodes.dataspace.id=EU.DS.GND.SAGE
# Minimum age in seconds before re-fetching from the PR (default 60):
ishare.nodes.refresh.seconds=60
# Capability feature ids treated as DSP endpoint (default connector-dsp,dsp):
ishare.nodes.dsp.feature.ids=connector-dsp,dsp
# Capability feature ids pointing at a party's DID document; its 'id' becomes the crawl target id
# (the DCP token audience). Default identity-hub-did:
ishare.nodes.did.feature.ids=identity-hub-did
# Only parties with adherence.status == Active (default true):
ishare.nodes.adherence.active.only=true
# Safety cap on /parties pages per refresh (default 50). Together with the page size this bounds the
# crawl target set at max.pages * page.size parties; a fetch cut short by it logs a warning:
ishare.nodes.max.pages=50
# Parties per /parties page, sent as 'page_size' (default 100 = the PR's per-page cap).
# Requires app-mw v4.23-rc or newer; older builds read only page_size and capped a page at 10:
ishare.nodes.page.size=100
# Protocols advertised on resolved target nodes (default dataspace-protocol-http:2025-1):
ishare.nodes.protocols=dataspace-protocol-http:2025-1
# Timeout in seconds for fetching party capability documents (default 10):
ishare.nodes.capability.timeout.seconds=10

# --- ishare-dataspace-guard (connector only, DEM-634) ---
# Every incoming DSP interaction (catalog, contract negotiation, transfer) is checked against the
# PR-derived member set: parties (adherence Active + dataspace agreement) count as members by their
# party_id AND by their dataspace DID, read from capability_url -> /capabilities ->
# 'participant_did' claim (legacy fallback: the 'identity-hub-did' DID-document service).
# The set refreshes on a background schedule;
# a PR outage keeps the last known set. The checked identity is ParticipantAgent.getIdentity()
# (the DCP-verified did:web of the caller).
# Mode: 'audit' logs would-be denials but allows them; 'enforce' rejects non-members (default audit):
ishare.guard.mode=audit
# Only parties with an agreement for this dataspace count as members (empty = any registered party):
ishare.guard.dataspace.id=EU.DS.GND.SAGE
# Static allowlist - bridge while PR registrations are incomplete. Comma-separated caller DIDs,
# compared exactly with the identity above, so an EORI never matches:
ishare.guard.allowed.ids=did:web:fc-ih%3A7103:piotr
# Defaults:
# ishare.guard.enabled=true when iShare Core is configured, false otherwise
# ishare.guard.refresh.seconds=300
# ishare.guard.did.feature.ids=identity-hub-did
# ishare.guard.adherence.active.only=true
# ishare.guard.http.timeout.seconds=10
# ishare.guard.max.pages=50
# ishare.guard.page.size=100

# Base URLs of external services in the capabilities feature URLs (separate hosts).
# If unset, each defaults to the request base URL (single-gateway/localhost).
# ishare.capabilities.url.dashboard=https://dashboard.example.com
# ishare.capabilities.url.keycloak=https://keycloak.example.com
# ishare.capabilities.url.identityhub=https://identity-hub.example.com
```

Claim mapping:
- **PR token client assertion**: `iss` = `sub` = `ishare.pr.iss`, `aud` = `ishare.pr.aud`, OAuth2 `client_id` = `ishare.pr.iss`
- **Capabilities token**: `iss` = `sub` = `party_id` = `ishare.client.id`; no `aud` (public-only)

There is **no** `ishare.capabilities.hostname` and **no** `ishare.party.id`: the participant identity is the single `ishare.client.id`, and feature URLs are built from the incoming request's host.

## REST API

The endpoints are off by default: they return a live PR token without authentication. Set
`ishare.pr.api.enabled=true` to expose them.

After starting the stack with docker compose, the API is exposed on the host using these ports:

```text
Consumer connector:   http://localhost:8080/api/ishare/*
Provider connector:   http://localhost:8190/api/ishare/*
Federated catalog:    http://localhost:8290/api/ishare/*
```

The examples below use the consumer connector.

Main endpoints:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/ishare/token` | GET | Get token (or refresh if expired) |
| `/api/ishare/token/status` | GET | Check token status |
| `/api/ishare/parties` | GET | List participants |
| `/api/ishare/parties/{partyId}` | GET | Get participant details |
| `/api/ishare/trusted_list` | GET | Get trusted certificates |
| `/api/ishare/dataspaces` | GET | List dataspaces |
| `/api/ishare/dataspaces/{dataspaceId}` | GET | Get dataspace details |
| `/api/ishare/frameworks` | GET | List frameworks |
| `/api/ishare/frameworks/{frameworkId}` | GET | Get framework details |
| `web.http.capabilities.path` | GET | Get signed iSHARE `capabilitiesToken` (own context/port) |

### Capabilities endpoint

Implements the iSHARE v3.0 [`/capabilities`](https://dev.ishare.eu/all-roles-common-endpoints/capabilities) endpoint.
Returns `{ "capabilitiesToken": "<signed JWT>" }`. The pre-v3 format (`capabilities_token`,
`supported_versions[].supported_features[]`) is neither served nor read. The JWT is signed with the participant's
private key and full certificate chain (`x5c`, `alg=RS256`, `typ=JWT`) — the same signing
infrastructure used for client assertions.

It runs on its **own web context**, configured exactly like the other EDC contexts:

```properties
web.http.capabilities.port=8087
web.http.capabilities.path=/api/capabilities
```

Two routes, because a virtual connector has one party per participant context:

| Route | Serves |
|-------|--------|
| `<path>` | the default context — the flat `ishare.*` identity |
| `<path>/{contextId}` | that context's own identity (party id, DID and signing certificate) |

Each party registers its own route as its `capability_url` in the PR. A context with no configured
identity is a 404: answering with the default party's document would have peers cache the wrong
DID for it.

The token payload is read from a template: each top-level template key becomes a JWT claim. It holds
`capabilitiesInfo.publicServices[]` (v3.0 services: `identifier`, `title`, `endpointURL`, `status`,
`serviceType`, `version.capabilityVersion`, `methods`, optional `tokenEndpoint`) and our own
`participant_did` claim. `iss`/`sub` carry the party id, so the bundled templates have no `party_id`. Because the extension is shared by
both the connector and the federated catalog — which advertise different features — two templates
are bundled and selected via `ishare.capabilities.template`:

| Runtime | `ishare.capabilities.template` | Public services (`identifier`) |
|---------|--------------------------------|-----------------|
| Connector | `capabilities-template-connector.json` (default) | `get-capabilities-token`, `dashboard`, `connector-dsp`, `connector-public`, `dsp`, `identity-hub-did`, OIDC |
| Federated Catalog | `capabilities-template-fc.json` | `get-capabilities-token`, `catalog` (`{{BASE_URL}}/api/catalog/v4/catalogs/request`), `dsp` (`{{BASE_URL}}/api/dsp/2025-1`), `federated-catalog` (`{{BASE_URL}}/api/dsp/.well-known/federated-catalog`), `identity-hub-did` |

Override either with a fully custom external file via `ishare.capabilities.file` (takes precedence
over the bundled template). Placeholders substituted at runtime:

- `{{BASE_URL}}` ← the connector's own public base URL (`scheme://host[:port]`) resolved per request
  from `X-Forwarded-Proto`/`X-Forwarded-Host` (reverse-proxy) or the request's own scheme/host
- `{{DASHBOARD_URL}}` / `{{KEYCLOAK_URL}}` / `{{IDENTITYHUB_URL}}` ← `ishare.capabilities.url.dashboard`
  / `.keycloak` / `.identityhub` — for services on **separate hosts**; each falls back to `{{BASE_URL}}`
  when not configured (so single-gateway / localhost deployments need no extra config)
- `{{PARTY_ID}}` ← `ishare.client.id` (the participant's iSHARE identity)
- `{{PARTICIPANT_DID}}` ← `edc.participant.id` (the participant's dataspace DID, a did:web). Rendered
  into the `participant_did` JWT claim (next to `capabilitiesInfo`; iSHARE allows extra claims) and used by catalog crawlers / the
  dataspace guard as the party's DCP identity (the DSP token audience). It is published as an explicit
  claim — rather than relying on the `identity-hub-did` DID-document URL — because it needs no extra
  fetch and no did:web→URL derivation.
- `{{DID_DOCUMENT_PATH}}` ← derived from `{{PARTICIPANT_DID}}` per the did:web spec
  (`did:web:host:seg` → `/seg/did.json`; host-only → `/.well-known/did.json`). Combined as
  `{{IDENTITYHUB_URL}}{{DID_DOCUMENT_PATH}}` it gives the **resolvable** DID document URL of the
  `identity-hub-did` service — path-qualified DIDs (all participant hubs here) publish under
  `/<seg>/did.json`, not `/.well-known/did.json` (only the host-only Data Space Hub uses `.well-known`).
  This keeps the `identity-hub-did` service URL usable by any consumer, and as the crawler/guard's
  legacy DID-resolution fallback.

Current behaviour is **public-only**: the `Authorization` header is ignored, no `aud` claim is set,
and any `restrictedServices` are stripped from the response.

> Service URLs are built from the request host, so they follow whatever public FQDN the caller used
> (typically a single gateway that routes to the connector's paths). The template assumes one public
> base host fronting all service paths.

Devstack (through Traefik; container ports: connectors `8087`, virtual connector `8397`, federated
catalog `8297`):

```bash
curl -s http://consumer.connector.localhost/capabilities | jq -r .capabilitiesToken
curl -s http://provider.connector.localhost/capabilities | jq -r .capabilitiesToken
curl -s http://fc.localhost/capabilities | jq -r .capabilitiesToken
# virtual connector: one document per tenant with its own iSHARE identity
curl -s http://virtual.connector.localhost/capabilities/<tenant> | jq -r .capabilitiesToken
```

OpenAPI:
- Full specification: [openapi.yaml](openapi.yaml)
- Usage guide: [OPENAPI_USAGE.md](OPENAPI_USAGE.md)
- EDC runtime endpoint (if enabled on consumer connector): `http://localhost:8080/api/openapi`

## Build and Test

1. Build shared extensions:

```bash
cd src/shared-extensions
./gradlew clean build publishToMavenLocal
```

2. Build connector or federated catalog:

```bash
cd src/edc-connector
./gradlew clean build

# or

cd src/federated-catalog
./gradlew clean build
```

3. Run with config:

```bash
java -Dedc.fs.config=config.properties -jar launchers/dcp/build/libs/connector.jar
```

4. Quick API checks:

```bash
curl -X GET http://localhost:8080/api/ishare/token/status
curl -X GET http://localhost:8080/api/ishare/token
curl -X GET http://localhost:8080/api/ishare/parties
```

## Setup and Testing (End-to-End)

### Architecture Flow

```text
EDC Connector (CT/FC)
   -> IShareParticipantRegistryExtension
       -> IShareTokenService (loads key+cert from Vault, creates JWT with x5c, caches token)
       -> IShareParticipantRegistryClient (calls PR endpoints)
       -> IShareParticipantRegistryApiExtension (exposes /api/ishare/*)
   -> POST /connect/token to PR with signed JWT client assertion

iShare Participant Registry (PR)
   -> validates x5c and JWT claims
   -> returns access_token
```

### Pre-Setup Checklist

- Key pair and CSR generated via `bin/key-tools`
- CSR submitted to CA and CA-signed certificate chain received
- Participant registered in PR (admin approval completed)
- Private key and certificate chain stored in Hashicorp Vault
- Connector/federated-catalog configuration updated with iShare properties

### Store Secrets in Vault

```bash
export VAULT_ADDR=http://localhost:8200
export VAULT_TOKEN=<vault-token>

vault kv put secret/ishare-private-key content=@ishare-private-key.pem
vault kv put secret/ishare-certificate-chain content=@ishare-cert-chain.pem

vault kv get -field=content secret/ishare-private-key | head -3
vault kv get -field=content secret/ishare-certificate-chain | head -3
```

If you run multiple runtime profiles (provider/consumer/federated-catalog), store both secrets in each Vault instance used by those runtimes.

### Docker Runtime

Option A (recommended):

```bash
cd /Users/matt/dev/psnc-edc-mvds/docker
make build
make up
make logs container=edc-connector
```

Option B (direct compose):

```bash
cd /Users/matt/dev/psnc-edc-mvds/docker
docker-compose -f compose/base.yaml -f compose/consumer.yaml -f compose/local.yaml up -d
docker ps
docker logs edc-connector
docker logs federated-catalog
```

### Verify Extension Initialization

```bash
docker logs edc-connector | grep -i "ishare"
```

Expected messages include successful initialization of:
- `IShareParticipantRegistryExtension`
- `IShareParticipantRegistryApiExtension`

### API Verification

Token flow:

```bash
curl -X GET http://localhost:8080/api/ishare/token
curl -X GET http://localhost:8080/api/ishare/token/status
curl -X GET "http://localhost:8080/api/ishare/token?refresh=true"
```

Resource endpoints:

```bash
curl -X GET http://localhost:8080/api/ishare/parties
curl -X GET http://localhost:8080/api/ishare/trusted_list
curl -X GET http://localhost:8080/api/ishare/dataspaces
curl -X GET http://localhost:8080/api/ishare/frameworks
```

### Troubleshooting

**How `/connect/token` answers** (measured against the PCSS PR middleware) — the status code tells you which half of the identity is wrong:

| Response | Meaning |
|----------|---------|
| `HTTP 202` + `invalid client id` | `ishare.pr.iss` is not in the PR's client registry at all. |
| `HTTP 401` + `unauthorized` | The id is known, but no certificate registered on that party matches the presented `x5c` — including the common case of a party registered with **no certificate attached**. |
| `HTTP 400` + `{"error":"invalid_client"}` | `pr-middleware.gdds.eu`'s answer to both cases above: typically a key and certificate in Vault that belong to another party than `ishare.pr.iss`, or a party not registered with that certificate. |
| `HTTP 200` | Accepted. |

Registering the party is therefore not enough: the PR matches the `x5c` against a certificate stored on the party. Inspect what it holds with `GET $ISHARE_PR_URL/parties/<party_id>` (needs a token) and look at the `certificates` array.

A quick way to prove the Vault material is loadable without touching the PR: call this connector's own public `/capabilities`. It is signed with the very same key and chain, so a valid response means the key parses, the chain loads and `ishare.client.id` propagates — leaving the PR registration as the only remaining suspect.

- `401` or `403` from token endpoint:
   - verify `ishare.client.id` matches PR registration
   - verify `ishare.pr.aud` is the official PR DID/EORI (and `ishare.pr.iss` your own registered id)
   - verify participant registration is approved in PR **and has the certificate attached**
   - verify Vault secrets exist and contain valid PEM values

- Token works, but the party is invisible to other participants:
   - the party's `TermsOfUse` / `AccessionAgreement` must name the dataspace id. With an empty `dataspace_id` the token is issued, but every member query filtered by dataspace skips the party: the federated catalog will not crawl it and guards in `enforce` mode reject it.

- `400 Request Header Or Cookie Too Large` on PR calls:
   - access tokens issued by a PR using an eIDAS eSeal certificate carry a 4-certificate `x5c` and reach ~11 KB, above nginx's default 8 KB header buffer. The PR's own reverse proxy needs `large_client_header_buffers 4 64k`. Nothing to change on the connector side.

- Token fetch hangs or times out:
   - verify `ishare.pr.url` reachability from container
   - check connector logs for network and SSL errors

- Signature verification errors:
   - private key and certificate chain do not match
   - certificate chain order is incorrect (end-entity first)

Useful log commands:

```bash
docker logs -f edc-connector | grep -i "ishare\|token\|jwt"
docker logs edc-connector | grep -i "error\|exception" | grep -i "ishare"
```

### Production Checklist

- CA-signed certificate chain in use (not self-signed)
- Private key stored only in Vault and excluded from Git
- `ishare.auto.init` set according to environment policy
- Monitoring for token acquisition failures enabled
- Certificate rotation process documented and tested

## Architecture

Core components:

1. `IShareTokenService`
   - Manages OAuth2 M2M tokens
   - Caches tokens with 60-second safety buffer
   - Creates iShare-compliant JWT client assertions

2. `IShareParticipantRegistryClient`
   - Calls PR API endpoints
   - Reuses current valid token automatically
   - Parses JSON responses

3. `IShareParticipantRegistryExtension`
   - Initializes services
   - Validates configuration
   - Registers providers for other extensions

4. `IShareParticipantRegistryApiExtension`
   - Registers REST controller
   - Integrates with EDC WebService

## Security Notes

- Private key is stored in Hashicorp Vault (PKCS#8 PEM secret).
- JWT client assertion is generated on demand (30-second validity).
- Access token is cached in memory only.
- Keep sensitive configuration in secure secret management.

## References

- [iShare M2M Access Token](https://dev.ishare.eu/all-roles-common-endpoints/access-token-m2m)
- [iShare Participant Registry](https://dev.ishare.eu/participant-registry-role/getting-started)
- [iShare Parties API](https://dev.ishare.eu/participant-registry-role/parties)
- [iShare Trusted List](https://dev.ishare.eu/participant-registry-role/trusted-list)
- [iShare Dataspaces](https://dev.ishare.eu/participant-registry-role/dataspaces)
- [iShare Frameworks](https://dev.ishare.eu/participant-registry-role/frameworks)
