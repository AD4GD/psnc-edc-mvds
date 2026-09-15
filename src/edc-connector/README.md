# Connector

The Connector is a core component of the dataspace.
It acts as a main processing unit during the data exchange processes. It is based on Eclipse Dataspace Components (EDC) https://github.com/eclipse-edc/Connector.

Current EDC version: **0.17.0**

## Project
The following project structure is heavily influenced by the EDC initiative project's structure:
- `/core` - reused packages by launchers
- `/extensions` - custom functionality
- `/gradle` - required for the build
- `/launchers` - build targets

## Connector's structure
Connector is composed of the standard EDC packages for the connector (control plane, data plane, etc.), custom extensions, and PSNC-specific libraries. Authentication between connectors follows the **DCP (Dataspace Credential Protocol)** standard, backed by an Identity Hub acting as a digital wallet.

## Launchers
There are two launchers:

- **`dcp`** — standard single-tenant connector; each deployment serves exactly one dataspace participant. Includes both the control plane and the data plane. Uses DCP for inter-connector authentication.

- **`dcp-virtual`** — multi-tenant virtual connector; a single deployment serves multiple dataspace participants via isolated participant contexts. Participant-specific configuration (DID, STS credentials, keys) is registered at runtime through the Management API v5 rather than being baked into the configuration file. Includes the data plane and virtual-connector-specific modules (`dsp-virtual`, task executors, per-context SQL stores, CEL policy engine). Requires EDC 0.17.0+.

## Build
`./gradlew <launcher>` (e.g. `launchers:dcp:build` or `launchers:dcp-virtual:build`)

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
