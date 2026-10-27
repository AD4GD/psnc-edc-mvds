# PSNC Policy Engine Extension

Production policy vocabulary for the EDC connector (EDC v0.17.0, DSP + ODRL + DCP). Registers a set of
generic, credential-aware constraint functions with the connector's policy engine. Supersedes the demo-grade
`extensions/policy-engine` module.

## What it improves over the old `policy-engine`

| Concern | old `policy-engine` | this module |
|---|---|---|
| Catalog filtering | not bound to `catalog` scope — consumers saw offers they could never negotiate | constraints evaluated when building the DSP catalog |
| Scopes | negotiation only (time also transfer) | `catalog`, `contract.negotiation`, `transfer.process`; time also `policy.monitor` (running transfers) |
| Rule types | `Permission` only — prohibitions/obligations silently unenforced | `Permission`, `Prohibition`, `Duty` |
| Policy validation | none — malformed policies failed only at evaluation | `validate()` implemented; malformed definitions are rejected by the Management API policy validation |
| Error handling | `ZonedDateTime.parse` could throw inside evaluation | never throws; problems reported on the context, fail-closed |
| MVD demo dependency | extended `org.eclipse.edc.demo.dcp.policy.*` from `com.psnc.mvds:dcp-impl` | self-contained; only official EDC SPIs |
| Extensibility | one class per claim (copy-paste) | one generic `CredentialClaimConstraintFunction`; a new claim constraint is a one-line registration |
| Tests | none | unit tests per function + DI registration test |

## Supported constraints

All constraints apply to the ODRL `use` action. LeftOperands are IRIs; the legacy EDC-namespace spellings
remain registered as aliases so already-stored policies keep working.

| Constraint | leftOperand (canonical / legacy alias) | Operators | rightOperand |
|---|---|---|---|
| Time window | `https://w3id.org/psnc/policy/v1/timeInterval` / `https://w3id.org/edc/v0.0.1/ns/timeInterval` | `eq, neq, lt, lteq, gt, gteq` | ISO-8601 date-time (`2026-09-30T23:00:00Z`) or date (`2026-09-30`) |
| Purpose | `https://w3id.org/psnc/policy/v1/purpose` / `https://w3id.org/edc/v0.0.1/ns/purpose` | `eq, neq, isPartOf(in), isAnyOf, isNoneOf` | string or list of strings |
| Location | `https://w3id.org/psnc/policy/v1/location` / `https://w3id.org/edc/v0.0.1/ns/regionLocation` | `eq, neq, in, isAnyOf, isNoneOf` | string or list of strings |
| Membership | `https://w3id.org/psnc/policy/v1/membership` | `eq, neq` | `"active"` |
| Participant | `https://w3id.org/psnc/policy/v1/participant` | `eq, neq, isAnyOf, isNoneOf` | a DID, or several separated by commas (see [below](#participant-scoped-policies)) |

`purpose`, `location` and `membership` are evaluated against the **verified Verifiable Credentials** presented
by the counter-party via DCP (credential type `MembershipCredential`); signature, trust chain, expiry and
revocation are already enforced by the identity layer before the policy engine runs.

For contract validity windows relative to the agreement (e.g. "30 days after signing"), prefer EDC's built-in
`inForceDate` constraint instead of `timeInterval`.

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

- **access policy** — the offer is visible to and negotiable by the listed participants only. It does not appear in the
  federated catalog, because the crawler requests catalogs under its own DID. The listed participants still get it from
  a direct DSP catalog or dataset request.
- **contract policy** — the offer stays listed for everyone, including the participants shown on it, but a contract
  request from anyone else is rejected: `Policy is assigned to a participant other than '<requester DID>'` for an
  assignee, and `Policy in scope contract.negotiation not fulfilled: [Permission constraints: [Constraint
  '.../participant' IS_ANY_OF '<DIDs>']]` for the constraint. EDC's message names the listed DIDs, which the catalog
  shows for a contract policy anyway.

Assigners are stamped when a definition is saved, so definitions created before this module was deployed keep their
old assigner until they are next updated.

## Configuration

| Setting | Default | Purpose |
|---|---|---|
| `edc.policy.credential.claims.namespace` | `https://w3id.org/mvd/credentials/` | Namespace under which claims are looked up inside the credential subject |

## Example policy definitions (Management API `POST /v3/policydefinitions`)

Permission — only consumers whose MembershipCredential states `purpose = research` may use the asset,
and only until end of 2026:

```json
{
  "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
  "@id": "research-until-2026",
  "policy": {
    "@context": "http://www.w3.org/ns/odrl.jsonld",
    "@type": "Set",
    "permission": [{
      "action": "use",
      "constraint": [
        {
          "@type": "AtomicConstraint",
          "leftOperand": "https://w3id.org/psnc/policy/v1/purpose",
          "operator": "odrl:eq",
          "rightOperand": "research"
        },
        {
          "@type": "AtomicConstraint",
          "leftOperand": "https://w3id.org/psnc/policy/v1/timeInterval",
          "operator": "odrl:lteq",
          "rightOperand": "2026-12-31T23:59:59Z"
        }
      ]
    }]
  }
}
```

Prohibition — deny usage to consumers located outside the EU:

```json
{
  "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
  "@id": "deny-non-eu",
  "policy": {
    "@context": "http://www.w3.org/ns/odrl.jsonld",
    "@type": "Set",
    "prohibition": [{
      "action": "use",
      "constraint": [{
        "@type": "AtomicConstraint",
        "leftOperand": "https://w3id.org/psnc/policy/v1/location",
        "operator": "odrl:neq",
        "rightOperand": "eu"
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

## Adding a new claim-based constraint

Register another alias of the generic function in `PsncPolicyFunctionsExtension` — no new class needed:

```java
policyEngine.registerFunction(contextType, Permission.class, PSNC_POLICY_NAMESPACE + "sector",
        new CredentialClaimConstraintFunction<>(MEMBERSHIP_CREDENTIAL_TYPE, claimsNamespace, "sector", monitor));
```

(and bind the new key to the desired scopes via `ruleBindingRegistry.bind(...)`).

## Module layout

- `PsncPolicyFunctionsExtension` — scope bindings, function and assignee-check registrations
- `PolicyAssignerExtension` — stamps the owning participant as assigner on saved policy definitions
- `PolicyVocabulary` — namespaces and leftOperand aliases
- `functions/CredentialClaimConstraintFunction` — generic VC-claim predicate (purpose, location, ...)
- `functions/MembershipConstraintFunction` — membership gate
- `functions/TimeIntervalConstraintFunction` — temporal window, safe parsing
- `vc/ParticipantCredentials` — reads verified VCs from the `ParticipantAgent`
- `party/AssigneeValidator` — policy pre-validator restricting a policy to its assignee
- `party/AssignerStamp` — synchronous policy-definition event subscriber that sets the assigner

## Tests

```
./gradlew :extensions:psnc-policy-engine:test
```
