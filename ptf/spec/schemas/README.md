# Credential schemas

This page contains the machine-readable definitions of the credentials described in
core 10.1, in the [delegation module](../modules/delegation.md), in the
[access authorization module](../modules/access-authorization.md) and in the profiles. The
claim tables in the specification and these schemas describe the same credentials. In case of a
discrepancy, the specification prevails and the schema is corrected. The schemas describe credentials
in the W3C Verifiable Credentials Data Model 2.0 (core 10.3).

Each credential type is defined by three files:

- a JSON Schema (draft 2020-12) that validates the complete credential, not only its subject
- a JSON-LD context that defines its terms, shared by all credentials of the core or of one profile
- an example that passes validation against the schema

## Credential structure

All PTF credentials have the same structure, and only the type and the claims of the subject differ
between credential types. A credential is issued as a JWT with the header `typ: vc+jwt`, signed with
a key from the issuer's DID document (core 10.3), and its payload contains the following fields:

| Field | Content |
| --- | --- |
| `@context` | the Data Model 2.0 context, followed by the PTF context and, for a profile credential, the context of the profile |
| `id` | the unique identifier of the credential |
| `type` | `VerifiableCredential` and the credential type |
| `issuer` | the DID of the issuer |
| `validFrom`, `validUntil` | the validity period, which always has an end (core 10.4) |
| `credentialStatus` | a `BitstringStatusListEntry` that points to the issuer's status list (core 10.6) |
| `credentialSubject` | the claims of the credential type, described below for each credential |
| `credentialSchema` | optional: a reference to the JSON Schema of the credential type |

## Core

Every PTF data space uses the MembershipCredential unchanged. The FederatedCatalogCredential is used
only where a data space operates a catalogue service. All core credentials share one context,
[core/context.jsonld](core/context.jsonld).

### MembershipCredential

The MembershipCredential confirms that the holder is an admitted participant (core 10.1). It
contains the following claims:

| Claim | Description |
| --- | --- |
| `id` | the holder's DID |
| `legalName` | the registered name of the participant |
| `legalIdentifier` | `type` (`vat`, `eori`, `lei` or `nationalRegister`) and `value` (core 9.1) |
| `country` | the country of registration as an ISO 3166-1 alpha-2 code |
| `dataSpace` | the identifier of the data space |
| `profileVersion` | the profile version under which the credential was issued |
| `assuranceLevel` | `basic` or `substantial` (core 3.2) |
| `memberOf` | optional: the DID of the community that onboarded the holder |

**Schema:** [MembershipCredential.schema.json](core/MembershipCredential.schema.json) ·
**Example:** [membership-credential.json](core/examples/membership-credential.json)

### FederatedCatalogCredential

The FederatedCatalogCredential confirms that the holder is the catalogue service of the data space
(core 10.1). A provider's visibility policy admits the catalogue service with the `catalogue` constraint
(core 12.2). The credential is also typed MembershipCredential and carries the membership claims of
the operator:

| Claim | Description |
| --- | --- |
| `id` | the DID of the catalogue service |
| `legalName` | the registered name of the operator |
| `legalIdentifier` | `type` (`vat`, `eori`, `lei` or `nationalRegister`) and `value` (core 9.1) |
| `country` | the operator's country of registration as an ISO 3166-1 alpha-2 code |
| `dataSpace` | the identifier of the data space |
| `profileVersion` | the profile version under which the credential was issued |
| `assuranceLevel` | `basic` or `substantial` (core 3.2) |

**Schema:** [FederatedCatalogCredential.schema.json](core/FederatedCatalogCredential.schema.json) ·
**Example:** [federated-catalog-credential.json](core/examples/federated-catalog-credential.json)

## Delegation module

This credential is used only where a profile enables delegation, and it shares the core context.

### DelegationCredential

The DelegationCredential confirms that the holder may act on behalf of the delegator
([delegation module](../modules/delegation.md#the-delegationcredential)). It contains the following
claims:

| Claim | Description |
| --- | --- |
| `id` | the delegate's DID (the holder) |
| `delegator` | the DID of the delegating participant |
| `onBehalfOf` | optional: a reference to the person or organisation represented by the delegator, resolvable only by the delegator |
| `providers` | the provider DIDs to which the delegation applies, or `any` |
| `data` | the data covered: a list of `offerings`, or `allOfferings` for all offerings of the listed providers |
| `actions` | the permitted actions: `read`, or `read` and `transfer` |

**Schema:** [DelegationCredential.schema.json](core/DelegationCredential.schema.json) ·
**Example:** [delegation-credential.json](core/examples/delegation-credential.json)

## Access authorization module

This credential is used only where a profile enables access authorization and the provider uses the
credential mechanism, and it shares the core context.

### AccessAuthorizationCredential

The AccessAuthorizationCredential confirms that the provider approved the holder's request for
access, or that the holder of such an approval passed it on to the holder
([access authorization module](../modules/access-authorization.md#the-accessauthorizationcredential)).
It contains the following claims:

| Claim | Description |
| --- | --- |
| `id` | the holder's DID |
| `provider` | the DID of the provider whose offerings it covers |
| `data` | the data covered: a list of `offerings`, or `allOfferings` for all offerings of the provider that are available on request |
| `purpose` | optional: the purpose of use stated by the provider |
| `mayPassOn` | optional: `true` if the holder may pass the authorization on |
| `passedOnBy` | optional, for an authorization passed on: the DID of the participant that passed it on |
| `passedOnFrom` | optional, for an authorization passed on: the `id` of the AccessAuthorizationCredential from which it was passed on |

**Schema:** [AccessAuthorizationCredential.schema.json](core/AccessAuthorizationCredential.schema.json) ·
**Examples:** [access-authorization-credential.json](core/examples/access-authorization-credential.json)
(an approval that may be passed on),
[access-authorization-credential-passed-on.json](core/examples/access-authorization-credential-passed-on.json)
(the same authorization passed on)

## CEADS profile

The [CEADS profile](../profiles/ceads.md#accepted-credentials) defines one credential. Its terms are
defined in the context [ceads/context.jsonld](ceads/context.jsonld).

### DataSharingInitiativeCredential

The DataSharingInitiativeCredential confirms that the holder is a recognised data sharing
initiative. It contains the following claims:

| Claim | Description |
| --- | --- |
| `id` | the DID of the initiative |
| `initiativeName` | the name under which the initiative is known |
| `scope` | the reach of the initiative: `regional`, `national`, `sectoral` or `international` |
| `countries` | optional: the countries in which the initiative operates, as ISO 3166-1 alpha-2 codes |
| `mayIssueMembership` | optional: whether the initiative is appointed as an issuer for its own members (P8) |

**Schema:** [DataSharingInitiativeCredential.schema.json](ceads/DataSharingInitiativeCredential.schema.json) ·
**Example:** [data-sharing-initiative-credential.json](ceads/examples/data-sharing-initiative-credential.json)

## Rules enforced by the schemas

- Every credential uses the Data Model 2.0 context, carries a validity end (`validUntil`) and a
  `BitstringStatusListEntry` so that it can be revoked (core 10.3, 10.4 and 10.6).
- All identifiers are DIDs. The permitted methods are `did:web` and those a profile adds (core 9.1,
  P24), and verifiers enforce them.
- The subject accepts only the listed claims. A profile that requires additional claims defines a
  new attribute credential instead of extending a core one (core 14.1).
- A FederatedCatalogCredential is also typed MembershipCredential and carries the operator's
  membership claims, without `memberOf`, as the operator is appointed rather than onboarded by a
  community (core 10.1).
- A delegation always includes `read`, names either a list of offerings or all offerings of its
  providers, and contains no claim permitting further delegation ([delegation module](../modules/delegation.md)).
- An access authorization names its provider and either a list of offerings or all its offerings
  available on request, and represents no other party. An authorization passed on names both the
  participant that passed it on and the authorization it comes from, and cannot permit passing on
  again ([access authorization module](../modules/access-authorization.md#passing-on)).

## Adding a credential to a profile

A profile can accept two kinds of attribute credentials (core 10.1).

A credential defined by the profile itself requires the following files:

1. `<profile>/<Name>Credential.schema.json`, based on the CEADS schema.
2. Its terms in `<profile>/context.jsonld`.
3. An example under `<profile>/examples/`, a corresponding entry in `validate.py`, and a claims
   table on this page.
4. An entry under parameter P9 in the profile.

A credential defined by another framework requires no files here. The profile lists it under P9
with a reference to the schema published by that framework, and its issuers are added to the
trusted issuer list.

## Validation

```bash
python3 validate.py
```

The script requires the `jsonschema` package. It verifies that each schema is valid, that each
example passes validation, that a set of deliberately invalid credentials is rejected, and that the
claims tables on this page list the claims of each schema.

## Namespace

The contexts are published as `https://w3id.org/psnc/credentials/v1` and
`https://w3id.org/psnc/profiles/ceads/v1`, and define their terms under the same IRIs followed by a
slash, for example `https://w3id.org/psnc/credentials/v1/legalName`. A credential can reference a
context by its URL or embed it, as long as the terms are the same (core 10.3). The `https://w3id.org/psnc/`
namespace is shared with the policy vocabulary `https://w3id.org/psnc/policy/v1/` and is not
registered yet (core Annex A, item 3).
