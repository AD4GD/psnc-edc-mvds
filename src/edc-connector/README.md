# Connector

The Connector is a core component of the dataspace.
It acts as a main processing unit during the data exchange processes. It is based on Eclipse Dataspace Components (EDC) https://github.com/eclipse-edc/Connector.

Current EDC version: **0.17.0**

## Project
The project structure follows the EDC initiative's:
- `dist/bom` - BOM modules grouping the control plane dependencies (base, in-memory, DCP, SQL)
- `extensions` - custom functionality, see [Extensions](#extensions)
- `gradle` - wrapper and version catalog (`gradle/libs.versions.toml`)
- `launchers/virtual` - the build target

## Connector's structure
Connector is composed of the standard EDC packages for the connector (control plane, data plane, etc.), custom extensions, and PSNC-specific libraries. Authentication between connectors follows the **DCP (Dataspace Credential Protocol)** standard, backed by an Identity Hub acting as a digital wallet.

## Launchers
There is a single launcher, **`virtual`**, bundling the control plane, the data plane, the custom extensions and the PSNC libraries. The name refers to the runtime it is built on, not to a deployment mode: the control plane is multi-tenant underneath, and a single-tenant connector is just the case of one participant context. Both modes run the same build.

- **single-tenant** - the participant is described in the connector's configuration file. The classic single-participant DSP module (`dsp-single`) serves the protocol, the management API is the same v5beta as in virtual mode (`/api/management/v5beta/participants/<participant-context-id>/...`), and `participant-context-config-seed` writes that file's configuration into the participant context store at boot, so no participant has to be registered at runtime.

- **virtual (multi-tenant)** - one deployment serves multiple participants. Each participant context is created at runtime through the Management API v5 (`/api/management/v5beta/participants/<participant-context-id>/...`), carrying its own DID, STS credentials and keys, and becomes a segment of the DSP path (`/api/dsp/<participant-context-id>`).

Which mode a deployment runs is a configuration decision, not a build one - see Virtual connector mode in the [Docker](../../deployment/instruction/docker/README.md#44-virtual-connector-mode---optional-skip-unless-you-need-it) or [Kubernetes](../../deployment/instruction/kubernetes/README.md#virtual-connector-mode---optional-skip-unless-you-need-it) deployment instructions.

## Build
The PSNC libraries resolve from the local Maven repository, so publish them before building the launcher:

```bash
cd src/shared-extensions && ./gradlew publishToMavenLocal
cd src/edc-connector && ./gradlew launchers:virtual:build -Ppersistence=true
```

The jar lands in `launchers/virtual/build/libs/connector.jar`. `-Ppersistence=true` adds the SQL stores, the SQL data plane and the HashiCorp Vault that real deployments use; without it every store and the vault are in-memory. The images set it through `ORG_GRADLE_PROJECT_persistence=true` and run the same two steps (`docker/edc-base/build-edc`).

## APIs
Each API is its own web context on its own port:

| Context | Path | Port | Used for |
| --- | --- | --- | --- |
| default | `/api` | 8080 | health check (`/api/check/health`) and utility endpoints |
| management | `/api/management` | 8081 | managing entities: assets, policies, contract definitions, EDRs; `/v5beta/participants/<participant-context-id>` in both modes, no `/v3` (it ignored the tenant) |
| protocol | `/api/dsp` | 8082 | Dataspace Protocol, `/api/dsp/<participant-context-id>/2025-1` |
| control | `/api/control` | 8083 | control plane <-> data plane signaling |
| version | `/api/version` | 8085 | runtime and API versions |
| capabilities | `/capabilities` | 8087 | iSHARE capabilities, `/capabilities/<participant-context-id>` per tenant; public |
| public | `/api/public` | 11001 | accessing an asset's data during a transfer |

## Definitions
- asset - dataspace entity, provides description along with the data
- policy - dataspace entity, which defines set of rules to access an asset's data
- contract definition - dataspace entity linking policies to assets
- contract agreement - policy linked to a single or multiple assets
- transfer - the process of sending the negotiated data
- participant - organization participating in the dataspace

## Policy
Specified in ODRL notation. Every policy consists of set of rules. There are three types of rules: permission, obligation, prohibition.

- permission - if we met defined condition, then the rule is met. For example it can be a time condition when we can transfer the data, like a specified time interval
- prohibition - similar to permission but inversely, if we met the condition, then this rule is not met
- obligation - we should do some specified action first, only then this rule will be met. It's linked to a permission rule as a duty

Rules are checked at the specified scope level: negotiation scope, transfer scope, etc. scopes.

Single policy can be linked to multiple assets. To link a policy with assets need to create a contract definition.

## Extensions
Built from this project:

- `psnc-policy-engine` - the policy vocabulary: credential-aware constraint functions registered with the policy engine, see its [README](extensions/psnc-policy-engine/README.md)
- `federated-catalog-criteria` - registers the Federated Catalog's query operators (`geo:`, `json:`, `text:`, `page:datasets`), so a management `catalog/request` to the catalog can carry them
- `federated-catalogs` - the participant's list of Federated Catalogs (a participant setting, default from `edc.federatedcatalog.*`) and `POST .../federated-catalogs/<name>/request`, the catalog the data dashboard shows, see its [README](extensions/federated-catalogs/README.md)
- `asset-write` - default JSON-LD `@context` (`dcat`, `dct`, ...) and validation of the DCAT distribution model for asset writes on the management API, see its [README](extensions/asset-write/README.md)
- `dcat-distributions` - the DSP catalog advertises each source distribution of an asset per transfer type, see its [README](extensions/dcat-distributions/README.md)
- `management-edr-api` - the EDR cache of a participant context on the management API v5beta, see its [README](extensions/management-edr-api/README.md)
- `participant-context-config-seed` - writes the runtime's participant context configuration into the SQL store at boot, keeping the participant's runtime settings, see [Launchers](#launchers)
- `participant-settings` - `GET`/`PATCH .../settings`: settings a participant changes at runtime, without a restart, see its [README](extensions/participant-settings/README.md)
- `data-plane-public-api-v2` - public data plane endpoint that executes requests against the data source
- `data-plane-oauth2-access-token` - `data-plane-http-oauth2` variant with password-grant support
- `did-example-resolver` - despite the name, a `SecretsExtension` from the EDC samples: seeds a hard-coded demo STS key pair into the vault when the configured alias is empty

Libraries from [`src/shared-extensions`](../shared-extensions):

- `dcp-impl` - PSNC patches to the DCP implementation
- `ishare-core`, `ishare-participant-registry`, `ishare-capabilities`, `ishare-dataspace-guard` - iSHARE Participant Registry access, the `/capabilities` endpoint and the incoming-DSP membership guard; dormant unless enabled. See the [iSHARE README](../shared-extensions/ishare/README.md)
