# PSNC Policy Engine Extension

Production policy vocabulary for the EDC connector (EDC v0.17.0, DSP + ODRL + DCP). Registers a set of
generic, credential-aware constraint functions with the connector's policy engine. Supersedes the demo-grade
`extensions/policy-engine` module.

## What it improves over the old `policy-engine`

| Concern | old `policy-engine` | this module |
|---|---|---|
| Catalog filtering | not bound to `catalog` scope — consumers saw offers they could never negotiate | constraints evaluated when building the DSP catalog, except for the [Federated Catalog](#federated-catalog-listing) |
| Scopes | negotiation only (time also transfer) | `catalog`, `contract.negotiation`, `transfer.process` and `running.transfer` ([running transfers](#running-transfers)); time also `policy.monitor` |
| Rule types | `Permission` only — prohibitions/obligations silently unenforced | `Permission`, `Prohibition`, `Duty` |
| Policy validation | none — malformed policies failed only at evaluation | `validate()` implemented; malformed definitions are rejected by the Management API policy validation |
| Error handling | `ZonedDateTime.parse` could throw inside evaluation | never throws; problems reported on the context, fail-closed |
| MVD demo dependency | extended `org.eclipse.edc.demo.dcp.policy.*` from `com.psnc.mvds:dcp-impl` | self-contained; official EDC SPIs, plus EDC's `DatasetResolverImpl` for the Federated Catalog listing |
| Extensibility | one class per claim (copy-paste) | one `ClaimConstraintFunction` for [any claim of any credential](#any-claim-of-any-credential) |
| Tests | none | unit tests per function + DI registration test |

## Supported constraints

All constraints apply to the ODRL `use` action. LeftOperands are IRIs; the legacy EDC-namespace spellings
remain registered as aliases so already-stored policies keep working.

| Constraint | leftOperand (canonical / legacy alias) | Operators | rightOperand |
|---|---|---|---|
| [Claims of the MembershipCredential](#vocabulary-of-the-trust-framework) | `https://w3id.org/psnc/policy/v1/country`, `.../memberOf`, `.../assuranceLevel` | `eq, neq, in, isAnyOf, isNoneOf` | a value, or several separated by commas |
| Data space | `https://w3id.org/psnc/policy/v1/dataSpace` | `eq, isAnyOf` | an identifier of a data space, or several separated by commas |
| Attribute credential | `https://w3id.org/psnc/policy/v1/attribute` | `eq, isAnyOf` | a credential type of the data space profile, or several separated by commas |
| Catalogue service | `https://w3id.org/psnc/policy/v1/catalogue` | `eq` | `"active"` |
| Access authorization | `https://w3id.org/psnc/policy/v1/authorization` | `eq` | `"active"` |
| Time window | `https://w3id.org/psnc/policy/v1/timeInterval` / `https://w3id.org/edc/v0.0.1/ns/timeInterval` | `eq, neq, lt, lteq, gt, gteq` | ISO-8601 date-time (`2026-09-30T23:00:00Z`) or date (`2026-09-30`) |
| Membership | `https://w3id.org/psnc/policy/v1/membership` (alias: `MembershipCredential`, its EDC-namespace IRI) | `eq, neq` | `"active"` |
| Participant | `https://w3id.org/psnc/policy/v1/participant` | `eq, neq, isAnyOf, isNoneOf` | a DID, or several separated by commas (see [below](#participant-scoped-policies)) |
| Credential | `https://w3id.org/psnc/policy/v1/credential` (alias: `iSHARE.credential`, its EDC-namespace IRI) | `eq, neq` | a credential type |
| Role | `https://w3id.org/psnc/policy/v1/role` | `eq, isAnyOf` | an iSHARE role (`ServiceProvider`, ...), or several separated by commas |
| Legal adherence | `https://w3id.org/psnc/policy/v1/legalAdherence` | `eq` | `true` / `false` (iSHARE stores `yes` / `no`) |
| Any claim | `https://w3id.org/psnc/policy/v1/claim/<credential type>/<path>` | `eq, neq, in, isAnyOf, isNoneOf` | a value, or several separated by commas (see [below](#any-claim-of-any-credential)) |
| Purpose, location, data access level (legacy) | `https://w3id.org/psnc/policy/v1/purpose`, `https://w3id.org/psnc/policy/v1/location`, `DataAccess.level` / their EDC-namespace IRIs (`purpose`, `regionLocation`, `DataAccess.level`) | - | unavailable on both profiles |

`membership`, `credential`, `role`, `legalAdherence`, claims and the operands of the framework are evaluated against the
**verified Verifiable Credentials** presented by the counter-party via DCP; signature, trust chain, expiry and revocation are already enforced by the
identity layer before the policy engine runs. Which credential carries a concept depends on the dataspace
profile (next section).

For contract validity windows relative to the agreement (e.g. "30 days after signing"), prefer EDC's built-in
`inForceDate` constraint instead of `timeInterval`.

## Vocabulary of the Trust Framework

`country`, `memberOf`, `assuranceLevel`, `dataSpace`, `attribute`, `catalogue` and `authorization` are operands of the
PCSS Trust Framework (`ptf/spec/core.md`, 12.2, and `ptf/spec/modules/access-authorization.md`). A missing claim or
credential means that a permission is not given.

- **`authorization`** is met by an `AccessAuthorizationCredential` whose `provider` is the owner of the offer and whose
  `data` names the asset or all offerings. It is checked in the negotiation and again before every transfer, so no transfer
  starts after a withdrawal, and [running ones](#running-transfers) end. The operand covers the credential mechanism only. Under the mechanisms `policy` and `registry`,
  the provider changes its policy instead.
- **`attribute`** does not accept the framework's own credential types, for which the other operands exist.
- **Members of other data spaces.** A holder whose MembershipCredential states another `dataSpace` is admitted only by a
  permission that names it in a `dataSpace` constraint. The connector takes the id of its own data space from the signed
  [trusted issuer list](../../../shared-extensions/dataspace-trust/README.md#signed-trusted-issuer-list) or from
  `psnc.policy.dataspace.id`. With neither, it cannot tell and leaves it to the trusted issuers.

The connector asks for the credentials behind `attribute` and `authorization` only when a contract or a transfer under such a
policy is requested, and a missing one is then decided by the policy. A catalogue request names no policy, so these two
belong in the contract policy: in an access policy they hide the offer from every catalogue request. The issuer has to be
trusted for the type (`edc.iam.trustedissuer.<alias>.supportedtypes`), otherwise the request is answered with 401.

`authorization` needs the provider in the stored policy, which is written when a definition is saved. A definition
saved before the assigner was introduced has to be saved again.

### Usage terms

Three terms (12.3) are saved, offered and carried into the agreement, but not evaluated, because they concern the use of the
data after the transfer:

| Term | ODRL form |
|---|---|
| Purpose | a constraint `purpose` on the permission `use` |
| No redistribution | a prohibition of `distribute` |
| Deletion | an obligation `delete` with a constraint `dateTime` or `elapsedTime` |

A deletion date on the permission `use` is refused, since it would read as an expiry date that nobody checks.

## Constraints nothing evaluates

A policy with a constraint that this runtime does not know is refused in the `catalog`, `contract.negotiation` and
`transfer.process` scopes (`KnownConstraintsValidator`), by a connector and by the Federated Catalog alike. The same holds
for a constrained permission of an action other than `use`. These pass:

- a constraint EDC checks later, such as `inForceDate`, which is evaluated from the transfer on;
- the [usage terms](#usage-terms), and other prohibitions and duties about an action other than `use`.

## Running transfers

A provider's connector ends a running transfer when the consumer is suspended or excluded, or loses a credential that the
agreement requires (`ptf/spec/core.md`, 12.7 and 12.8). EDC's policy monitor looks at every running transfer once per
`edc.policy.monitor.period`, and `RunningTransferCheck` adds two conditions to it:

- the consumer still holds a valid credential of every type requested on each call, the MembershipCredential for example;
- the policy of the agreement is still met by the credentials that remain valid.

A connector can ask a wallet for credentials only while it answers a request of the holder. The credentials of a consumer are
therefore recorded when they are verified, and their validity and status are checked again later. A renewed credential takes the
place of the previous one with the consumer's next request.

| Situation | Result |
|---|---|
| a credential is suspended, revoked or expired | the transfer is terminated on both sides and its access token is revoked |
| the status cannot be determined | the transfer continues for `psnc.credential.status.max.age.seconds` after the last known status and is terminated afterwards |
| no credential of the consumer is recorded, because the transfer started before this check was introduced | the transfer continues with a warning in the log until the consumer's next request |

A suspension terminates the transfer and does not pause it. Once it is lifted, the consumer starts a new transfer under the same
agreement. A transfer can continue for up to two monitor periods and the time a status list is cached
(`edc.iam.credential.revocation.cache.validity`, 15 minutes by default). When the provider loses its membership, nothing is
ended automatically, since the consumer decides on that (12.4).

Under the access authorization mechanisms `policy` and `registry`, a withdrawal changes the policy of future agreements only, so
the provider terminates the running transfers itself.

The data flows are stored in the database (`edc_data_plane`). Without them, a transfer that was started before a restart of the
connector could not be terminated in the data plane and would continue to serve data. For transfers from before the
data flows were stored, `AccessEndsWithTransfer` revokes the access token.

## Credential profiles

`PSNC_POLICY_CREDENTIAL_PROFILE` (`psnc.policy.credential.profile`) selects which credential carries each
concept (contract `docs/vc-dual-issuer/kontrakt.md`, §4.2). A concept the profile cannot evaluate is rejected
when the policy is saved (HTTP 400 with a readable message) and fails closed if such a policy already exists.

| Concept | `dsh` (CEADS) | `ishare` (SAGE) |
|---|---|---|
| `membership` | `MembershipCredential` | `TrustedParticipantCredential` (until iSHARE issues `DataspaceParticipantCredential`) |
| `purpose`, `location` | unavailable | unavailable |
| `country`, `memberOf`, `assuranceLevel`, `dataSpace` | claims of the `MembershipCredential` | unavailable |
| `catalogue`, `authorization` | `FederatedCatalogCredential`, `AccessAuthorizationCredential` | unavailable |
| `attribute` | any presented credential type outside the framework | as on `dsh` |
| `role` | unavailable | `credentialSubject.dataspaces[].roles[].type`, fallback `frameworks[].roles[].type` |
| `legalAdherence` | unavailable | `dataspaces[].legalAdherence`, `roles[].legalAdherence` (`yes`/`no`) |
| `credential` | any presented credential type | any presented credential type |
| `participant` | DID | DID |

No credential carries `purpose` or `location`: a value that the holder declares and nobody verifies is not a claim to
decide access by. The purpose of use is stated as the contract term `odrl:purpose`, which no connector evaluates, and
access is restricted by country with the operand `country` on the `dsh` profile.

The default is `dsh`, so a connector without the setting behaves as before. The catalog access list (which
credential types a provider may request when the caller declares them) is a separate closed list in
`PolicyVocabulary.CATALOG_ACCESS_CREDENTIAL_TYPES`; it is not a policy concept and only the Federated Catalog
declares those types in its DCP scope.

## Participant-scoped policies

A policy can be restricted to particular participants, either to one through its ODRL `assignee` or to several
through the `participant` constraint. EDC carries the ODRL `assignee` and `assigner` but never evaluates them; this
module gives them meaning:

| What | Who sets it | Effect |
|---|---|---|
| `assigner` | the connector | Every created or updated policy definition gets the DID of the participant that owns it as assigner, replacing whatever the request sent. Catalog offers therefore always name their real issuer. Contract agreements already carry the provider as assigner (EDC core). |
| `assignee` | the provider, optional | The policy is fulfilled only by the participant whose DID equals it. A request with more than one assignee is rejected with HTTP 400, because EDC's policy model holds one and would silently keep the first. |
| `participant` constraint | the provider, optional | `isAnyOf` (or `eq`) fulfils the rule for the listed participants only, `isNoneOf` (or `neq`) for everyone except them. The data dashboard writes its "Available to" list this way. |

Both are checked in the `catalog`, `contract.negotiation` and `transfer.process` scopes, against the DID the
counter-party is authenticated as (the subject of its verifiable credentials), compared verbatim. A policy without
either applies to every participant.

```json
{
  "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
  "@id": "consumer-and-psnc",
  "policy": {
    "@context": "http://www.w3.org/ns/odrl.jsonld",
    "@type": "Set",
    "permission": [{
      "action": "use",
      "constraint": [{
        "leftOperand": "https://w3id.org/psnc/policy/v1/participant",
        "operator": "isAnyOf",
        "rightOperand": "did:web:consumer.ih.localhost:anonymous,did:web:virtual.ih.localhost:psnc"
      }]
    }]
  }
}
```

The DIDs go into **one comma-separated string**; DIDs never contain commas. A JSON array is rejected when the policy
is saved: EDC 0.17 stores a multi-valued rightOperand as serialized Java objects (`{"@value": {"string": ...,
"valueType": "STRING"}}`), which no longer matches anything and breaks the policy comparison of a contract request.

Where the restricted policy is used in a contract definition decides what other participants see:

- **access policy** — only the listed participants get the offer from a direct DSP catalog or dataset request, and
  only they can negotiate it. The Federated Catalog lists it all the same (see
  [Federated Catalog listing](#federated-catalog-listing)), so everyone browsing the catalog sees it, but without the
  participant list, which travels in the contract policy only. Opening it from the data dashboard as anyone else says
  the offer is not available to them, and a contract request is rejected with `Contract offer is not valid: Policy in
  scope catalog not fulfilled: [Permission constraints: [Constraint '.../participant' IS_ANY_OF '<DIDs>']]`, which
  names the listed DIDs.
- **contract policy** — the offer stays listed for everyone, including the participants shown on it, but a contract
  request from anyone else is rejected: `Policy is assigned to a participant other than '<requester DID>'` for an
  assignee, and `Policy in scope contract.negotiation not fulfilled: [Permission constraints: [Constraint
  '.../participant' IS_ANY_OF '<DIDs>']]` for the constraint. EDC's message names the listed DIDs, which the catalog
  shows for a contract policy anyway.
- **both** — the Federated Catalog shows whom the offer is for (the dashboard's "Available to"), direct catalog
  requests list it to them only, and anyone else is refused before negotiating. Prefer this for a participant-scoped
  offer.

Assigners are stamped when a definition is saved, so definitions created before this module was deployed keep their
old assigner until they are next updated.

## Federated Catalog listing

The Federated Catalog crawls every provider under its own DID. An access policy restricted to participants, or to
claims the catalog does not hold, would keep the offer out of the catalog, and so out of every dashboard that browses
it, the listed participants' included. The hub therefore issues the catalog a `FederatedCatalogCredential`, and
`FederatedCatalogListingExtension` lists every offer to a catalog request that presents one, without evaluating
access policies. Nothing else changes:

- Contract negotiation evaluates the access policy and then the contract policy against the real consumer, as before.
  EDC checks the access policy there on its own, not through the catalog listing.
- Dataset requests, and catalog requests from anyone else, get EDC's resolver unchanged.
- The catalog is recognised by a verified credential of type `FederatedCatalogCredential` whose issuer is trusted for
  that type. The identity layer rejects a credential whose issuer is not trusted for every type it carries
  (`TrustedForEveryType`); EDC on its own accepts an issuer trusted for any one of them.
- On the `ishare` profile the catalog is also recognised by its role in the dataspace: a verified credential of the
  requester itself, from an issuer trusted for every type it carries, whose `dataspaces[]` entry has `id` equal to
  `psnc.policy.dataspace.id` and a role `type` equal to `psnc.policy.catalog.role`. A role in another dataspace's entry
  does not count. Both settings are empty by default: nobody is recognised this way.

The crawler also gets each offer's access policy, as the dataset property `psnc:accessPolicies` (`AccessPolicyExport`:
ODRL policies whose `@id` is the offer id). Nobody else does. The catalog evaluates them against whoever asks it over
DSP and lists only the offers that requester may see; its API-key query lists public offers only, see
[catalog-geo-spatial-filtering](../../../federated-catalog/extensions/catalog-geo-spatial-filtering/README.md).

**How the credential reaches the provider.** In DCP the verifier decides which credentials it asks for, from its own
scopes: base types are EDC `default` scopes in configuration (`edc.iam.dcp.scopes.<id>.*`), so every dataspace
chooses them in its vars — a DSH dataspace asks for `MembershipCredential`, an iSHARE one for
`TrustedParticipantCredential`. Credentials such as
`FrameworkComplianceCredential` are requested when a policy constraint (`credential`, alias `iSHARE.credential`)
asks for them; the DCP scope extractor in `dcp-impl` derives the request scope from the constraint. The catalog's
credential is typed `["VerifiableCredential", "FederatedCatalogCredential"]`; the Federated Catalog declares that
type in its own `default` DCP scope (`edc.iam.dcp.scopes.federatedcatalog`; not on the `ishare` profile, where the role
above replaces it), and a provider appends it to its presentation request only when the caller declared it (invariant 9,
`CallerDeclaredScopesPresentationRequestService` in `dcp-impl`). EDC 0.17 also demands the `default` scopes from the
counter-party; `DefaultCredentialsRequiredIdentityService` leaves the catalog type out of that, so the catalog still serves
participants without it. It also asks for the credentials that only a policy names without demanding them.
Connectors and tenants never carry the catalog type in their `default` scopes.

**How it hooks in.** EDC 0.17 builds its `DatasetResolver` inline in the Catalog Core extension. This extension
provides a second one that wraps it: injecting the type it also provides makes Catalog Core boot first, and EDC keeps
the later registration. EDC logs `A service of the type ...DatasetResolver was already registered and has now been
replaced with a FederatedCatalogDatasetResolver instance` at startup; that is expected. The catalog's listing reuses
EDC's `DatasetResolverImpl` with `UnrestrictedContractDefinitionResolver`, which mirrors EDC's
`ContractDefinitionResolverImpl` minus the evaluation: compare the two when upgrading EDC.

## Configuration

| Setting | Default | Purpose |
|---|---|---|
| `psnc.policy.credential.profile` (`PSNC_POLICY_CREDENTIAL_PROFILE`) | `dsh` | Which credential carries each concept (`dsh` / `ishare`, see [Credential profiles](#credential-profiles)) |
| `psnc.policy.dataspace.id` (`PSNC_POLICY_DATASPACE_ID`) | empty | Start value, an admin can set it at runtime ([dataspace-trust](../../../shared-extensions/dataspace-trust/README.md)). `dsh`: members of other data spaces are admitted only where a policy names their data space. `ishare`: `membership` also requires a `dataspaces[]` entry with this `id`; with the next setting, the dataspace whose entry carries the catalog role |
| `edc.policy.monitor.period` (`EDC_POLICY_MONITOR_PERIOD`) | `PT1H`, `PT15M` in the configuration files of this repository | How often a [running transfer](#running-transfers) is checked |
| `psnc.policy.catalog.role` (`PSNC_POLICY_CATALOG_ROLE`) | empty | Start value, as above. `ishare` only: the role type (IRI) that makes a participant the Federated Catalog in the dataspace above |

## Example policy definitions (Management API `POST /v5beta/participants/<id>/policydefinitions`)

Permission — only consumers whose MembershipCredential states Poland or Germany as the country may use the asset,
and only until end of 2026:

```json
{
  "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
  "@id": "pl-de-until-2026",
  "policy": {
    "@context": "http://www.w3.org/ns/odrl.jsonld",
    "@type": "Set",
    "permission": [{
      "action": "use",
      "constraint": [
        {
          "@type": "AtomicConstraint",
          "leftOperand": "https://w3id.org/psnc/policy/v1/country",
          "operator": "isAnyOf",
          "rightOperand": "PL,DE"
        },
        {
          "@type": "AtomicConstraint",
          "leftOperand": "https://w3id.org/psnc/policy/v1/timeInterval",
          "operator": "lteq",
          "rightOperand": "2026-12-31T23:59:59Z"
        }
      ]
    }]
  }
}
```

Prohibition — deny usage to consumers from outside Poland and Germany; it also applies when the claim is missing:

```json
{
  "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
  "@id": "deny-outside-pl-de",
  "policy": {
    "@context": "http://www.w3.org/ns/odrl.jsonld",
    "@type": "Set",
    "prohibition": [{
      "action": "use",
      "constraint": [{
        "@type": "AtomicConstraint",
        "leftOperand": "https://w3id.org/psnc/policy/v1/country",
        "operator": "isNoneOf",
        "rightOperand": "PL,DE"
      }]
    }]
  }
}
```

Membership gate (typical access policy for contract definitions):

```json
{
  "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
  "@id": "members-only",
  "policy": {
    "@context": "http://www.w3.org/ns/odrl.jsonld",
    "@type": "Set",
    "permission": [{
      "action": "use",
      "constraint": [{
        "@type": "AtomicConstraint",
        "leftOperand": "https://w3id.org/psnc/policy/v1/membership",
        "operator": "odrl:eq",
        "rightOperand": "active"
      }]
    }]
  }
}
```

## Any claim of any credential

`https://w3id.org/psnc/policy/v1/claim/<credential type>/<path>` compares a claim without a concept of its own. The path
joins the names below the credential subject with dots and walks through lists:

```json
{
  "leftOperand": "https://w3id.org/psnc/policy/v1/claim/TrustedParticipantCredential/dataspaces.roles.type",
  "operator": "isAnyOf",
  "rightOperand": "ServiceProvider,ServiceConsumer"
}
```

- `eq` and `neq` compare the whole text; `isAnyOf`, `isNoneOf` and `in` take several values separated by commas. A claim
  with several values is compared as a set, so use `isAnyOf` for lists.
- `neq` cannot be saved with the ODRL context `http://www.w3.org/ns/odrl.jsonld`: W3C's file maps it to `odrl:neg`, and
  EDC rejects that with HTTP 400. Use `isNoneOf`. This holds for every constraint here.
- On the `ishare` profile, entries of `dataspaces[]` about another data space do not count (except their `dataspaces.id`).
- When nobody presents the claim a permission is not given and a prohibition applies.
- Which claims exist: `GET /v5beta/dataspace/claims` ([dataspace-trust](../../../shared-extensions/dataspace-trust/README.md)),
  read from the schemas of the trusted credentials. The dashboard builds the constraint from it.
- The connector asks for the credential when it negotiates or transfers under such a policy. A catalog request names no
  policy, so an access policy on a credential that is not asked of everyone (`EDC_IAM_DCP_SCOPES_*`) hides the offer.
- Every connector and the catalog of a data space need this version before someone uses it: an older one drops a constraint
  it does not know.

## Module layout

The vocabulary and the constraint functions live in `src/shared-extensions/policy-functions`, because the Federated
Catalog evaluates access policies with them too:

- `PsncPolicyFunctionsExtension` — scope bindings, function and assignee-check registrations
- `RunningTransferPolicyContext` — the scope in which a running transfer's policy is evaluated
- `PolicyVocabulary` — namespaces, leftOperand aliases and the catalog access list
- `CredentialProfile` — per-dataspace mapping of concepts to credentials
- `vc/IShareClaims` — reads iSHARE roles and legal adherence from the credential subject
- `functions/ClaimConstraintFunction`, `vc/ClaimReference` — any claim, named in the leftOperand
- `functions/MembershipClaimConstraintFunction` — `country`, `memberOf`, `assuranceLevel`, `dataSpace`
- `functions/AttributeConstraintFunction`, `functions/CatalogueConstraintFunction`,
  `functions/AuthorizationConstraintFunction` — credentials of the framework, on the common base `functions/HeldCredentialConstraintFunction`
- `functions/UsageTermFunction` — lets the usage terms be saved
- `functions/CredentialTypeConstraintFunction` — `credential EQ <type>` (also the `iSHARE.credential` alias)
- `functions/RoleConstraintFunction` — iSHARE roles (`dataspaces`/`frameworks`)
- `functions/LegalAdherenceConstraintFunction` — iSHARE `legalAdherence`
- `functions/UnavailableConstraintFunction` — a concept the profile cannot evaluate
- `functions/MembershipConstraintFunction` — membership gate
- `functions/TimeIntervalConstraintFunction` — temporal window, safe parsing
- `vc/ParticipantCredentials` — reads verified VCs from the `ParticipantAgent`
- `party/AssigneeValidator` — policy pre-validator restricting a policy to its assignee
- `party/OwnDataspaceValidator` — policy pre-validator for members of other data spaces
- `party/RequestedOfferings` — the offering and provider a policy is evaluated for

This module, connector only:

- `PolicyAssignerExtension` — stamps the owning participant as assigner on saved policy definitions
- `FederatedCatalogListingExtension` — replaces the catalog's `DatasetResolver` with the Federated Catalog-aware one
- `catalog/FederatedCatalogDatasetResolver` — sends the Federated Catalog's catalog requests past the access policies
- `catalog/AccessPolicyExport` — adds each offer's access policy to the crawler's datasets
- `catalog/FederatedCatalogCrawler` — recognises the Federated Catalog by its credential
- `catalog/UnrestrictedContractDefinitionResolver` — contract definitions without access-policy evaluation
- `transfer/RunningTransferExtension`, `transfer/RunningTransferCheck` — the check of running transfers
- `transfer/AccessEndsWithTransfer` — revokes the access token of a terminated transfer
- `party/AssignerStamp` — synchronous policy-definition event subscriber that sets the assigner

## Tests

```
./gradlew :extensions:psnc-policy-engine:test
# the shared functions, from src/shared-extensions; the connector builds against the published jar
./gradlew :policy-functions:test :policy-functions:publishToMavenLocal
```
