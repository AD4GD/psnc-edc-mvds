# PTF module: delegation

Version 0.2.

This module is optional and applies only in data spaces whose profile enables it through parameter
P23 (core 14.1). Where it is not enabled, a participant acts only on its own behalf.

## Purpose

*What is delegation for?*

The party entitled to certain data is not always the party that retrieves it. For example, a farm
advisor may require machinery data belonging to a farmer, or a cooperative may request records on
behalf of one of its members. Delegation enables one participant, the delegate, to obtain data from
a provider on behalf of another party, the delegator, that is entitled to that data.

![Delegation in PTF](../img/delegation.svg)

The numbered steps are specified in the sections below: the request and issuance (1, 2) under
Issuance, and the presentation, verification and policy decision (3 to 5) under Use.

A participant that obtains data in its own name after the provider approved its request needs no
delegation, as that case is covered by the [access authorization module](access-authorization.md).
Delegation also does not allow a participant to pass its own access on to others, which that module
covers under [passing on](access-authorization.md#passing-on).

Delegation does not constitute consent. A DelegationCredential states who may act on behalf of
whom. Whether a natural person has consented to a specific use of their data is a separate matter
and remains outside the scope of PTF ([core, Purpose and scope](../core.md#purpose-and-scope)).

## Delegators

*Who can delegate, and can a delegation be passed on?*

Delegation adds no roles to the framework. The delegator, the delegate and the provider are
participants, and the DelegationCredential is issued by an issuer appointed for that credential
type (core 9.2). The party the delegator represents, such as a farmer, holds no role.

The delegator MUST be a participant. A person or organisation that is not a participant delegates
through the participant through which it takes part (core 3.1). That participant
becomes the delegator of record, MUST hold a mandate from the party it represents and is liable for
holding that mandate.

A delegate MUST NOT delegate further.

## The DelegationCredential

*What does a DelegationCredential contain?*

| Claim | Description |
| --- | --- |
| `id` | the delegate's DID (the holder) |
| `delegator` | the DID of the delegating participant |
| `onBehalfOf` | optional: a reference to the person or organisation represented by the delegator, resolvable only by the delegator |
| `providers` | the provider DIDs to which the delegation applies, or `any` |
| `data` | the data covered: a list of `offerings`, or `allOfferings` for all offerings of the listed providers |
| `actions` | the permitted actions: `read`, or `read` and `transfer` |

An offering is referenced by the identifier of its dataset in the provider's catalogue (core 12.1).
A delegation for all offerings lets the delegate obtain any offering of the listed providers whose
policy accepts delegates of the delegator, so that a farmer, for example, can let an advisor obtain
all of its machinery data with one delegation. The schema and an example are published under
[schemas](../schemas/README.md).

## Issuance

*How is a delegation requested and issued?*

1. The delegator submits a signed request to an issuer appointed for delegation, specifying the
   delegate, the providers, the data, the actions and the end date.
2. The issuer verifies the signature and confirms that both the delegator and the delegate hold a
   valid MembershipCredential. The issuer does not assess the appropriateness of the delegation.
3. The issuer issues the DelegationCredential into the delegate's wallet.

## Limits

*How long is a delegation valid, and when does it end?*

- A delegation is valid for a maximum of **\<delegation validity\>** months. Where the delegator's own mandate is shorter,
  the delegator sets an earlier end date.
- The delegator MAY revoke a delegation at any time, and the issuer processes the revocation as
  described in core 10.6.
- The issuer MUST revoke all delegations granted by or to a participant whose membership is
  suspended or revoked.
- The credential contains no personal data. A represented person appears only as a reference that
  can be resolved by the delegator alone.

## Use

*How does a provider accept and verify a delegate?*

A provider determines in its policy whether it accepts delegates. For this purpose, the module adds
the following constraint to the policy vocabulary in core 12.2:

| Left operand | Condition |
| --- | --- |
| `delegatedBy` | the counterparty holds a valid DelegationCredential from the given delegator that covers this provider, this data and this action |

Without this constraint in the policy, a DelegationCredential does not grant access.

When requesting data, the delegate presents its MembershipCredential together with the
DelegationCredential. The provider verifies both as described in core 10.5 and checks
that the request falls within the providers, data and actions of the delegation. Matching the
delegation to individual records, such as identifying the records that belong to the represented
party, is the responsibility of the provider and outside the scope of PTF.

The delegate concludes the agreement in its own name. The delegate is liable for acting within the
delegation, and the delegator is liable for its right to delegate.

In addition to the evidence listed in core 12.6, each party retains every
DelegationCredential presented to it.

## Risks

*Which risks does delegation introduce?*

| Risk | Mitigation |
| --- | --- |
| A delegation is forged, too broad or outlives the mandate | issuance only on the delegator's signed request, limited scope and validity, revocability, and no further delegation |

## Open decisions

*Which questions about delegation are still open?*

**Open:** whether a future version allows a delegator to issue delegations itself, without an
issuer. Version 1 relies on an issuer so that delegations are verified under the same rules as all
other credentials.
