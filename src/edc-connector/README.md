# Connector

The Connector is a core component of the dataspace.
It acts as a main processing unit during the data exchange processes. It is based on Eclipse Dataspace Components (EDC) https://github.com/eclipse-edc/Connector.

Current EDC version: **0.17.0**

## Project
The following project structure is heavily influenced by the EDC initiative project's structure:
- `/dist/bom` - BOM modules grouping the control plane dependencies
- `/extensions` - custom functionality
- `/gradle` - required for the build
- `/launchers` - build targets

## Connector's structure
Connector is composed of the standard EDC packages for the connector (control plane, data plane, etc.), custom extensions, and PSNC-specific libraries. Authentication between connectors follows the **DCP (Dataspace Credential Protocol)** standard, backed by an Identity Hub acting as a digital wallet.

## Launchers
There is a single launcher, **`virtual`**, bundling the control plane, the data plane, the custom extensions and the PSNC libraries. The name refers to the runtime it is built on, not to a deployment mode: the control plane is multi-tenant underneath, and a single-tenant connector is just the case of one participant context. Both modes run the same build.

- **single-tenant** — the participant is described in the connector's configuration file. The classic single-participant modules (`dsp-single`, Management API v3) serve the requests, and `participant-context-config-seed` writes that file's configuration into the participant context store at boot, so no participant has to be registered at runtime.

- **virtual (multi-tenant)** — one deployment serves multiple participants. Each participant context is created at runtime through the Management API v5 (`/api/management/v5beta/participants/<participant-context-id>/…`), carrying its own DID, STS credentials and keys, and becomes a segment of the DSP path (`/api/dsp/<participant-context-id>`).

Which mode a deployment runs is a configuration decision, not a build one — see [Connector mode](../../deployment/instruction/kubernetes/README.md#connector-mode-single-tenant-or-virtual) in the deployment instructions.

## Build
`./gradlew launchers:virtual:build`

Add `-Ppersistence=true` for the SQL and Vault stores that real deployments use; the images set it through `ORG_GRADLE_PROJECT_persistence=true`.

## APIs
- `/api` - used for utility functions (health check, ...)
- `/management` - used to interact with connector's control plane, manage entities (assets, policies, contract definitions)
- `/protocol`
- `/control`
- `/public` - used for accessing an asset data during the data transfer

## Definitions
- asset - dataspace entity, provides description along with the data
- policy - dataspace entity, which defines set of rules to access an asset's data
- contract definition - dataspace entity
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
- connector-persistence - required for adding a persistence layer for connector's control plane. Creates required database scheme if it is not exists
- policy-engine - adds policy rules which can be used for the policies creation
