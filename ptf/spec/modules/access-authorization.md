# PTF module: access authorization

Version 0.1, draft.

This module is optional and applies only in data spaces whose profile enables it through parameter
P28 (core 14.1). Where it is not enabled, access to an offering is decided only by its contract
policy (core 12.2).

## Purpose

*What is access authorization for?*

Some providers decide on each request whether a participant may obtain an offering, instead of
stating in advance a condition that any participant can prove. A farmer, for example, may want to
approve each organisation that asks for the data of his holding. Adding every approved participant
to the contract policy of every offering concerned does not scale when a provider has many offerings
and receives many requests, and each approval and withdrawal would change the policy again.

Access authorization separates the decision from the policy. The provider decides on a request, an
issuer records the decision in an AccessAuthorizationCredential held by the consumer, and one
contract policy that requires such a credential serves all offerings that the provider makes
available on request.

A provider that would approve every request meeting a fixed condition, such as holding a verified
attribute, states that condition in the contract policy instead (core 12.2), so that no request is
needed.

An access authorization is a decision of the provider about its own offerings. It is not the
consent of a natural person to whom the data relates, which remains outside the scope of PTF
([core, Purpose and scope](../core.md#purpose-and-scope)). The consumer it admits acts in its own
name and represents no other party. Acting on behalf of another party is covered by the
[delegation module](delegation.md).

## Requests

*How does a participant ask for access, and how does the request reach the provider?*

An offering is available on request when its contract policy contains the `authorization`
constraint (see [Use](#use)). Its visibility policy usually admits all participants, so that they
can find the offering and ask for it.

1. The consumer submits a request to the access request service of the data space (core 11.1),
   stating the provider, the offerings or all offerings of the provider that are available on
   request, the intended purpose and the requested period. The service
   authenticates the consumer and takes its identity from the authentication, never from the
   content of the request.
2. The service forwards the request to the provider. For a member registered through a community
   (core 3.4), it forwards the request to the community's platform, where the member decides.
3. The provider approves the request, with the requested or a narrower scope and period, or rejects
   it. It MAY state a purpose of use in an approval, and SHOULD state the reason for a rejection.
4. The service informs the consumer of the decision.

A decision reaches the service authenticated as the provider's own, or, for a member registered
through a community, as given in the community's platform on the member's instruction (core 3.4).

## The AccessAuthorizationCredential

*What does an AccessAuthorizationCredential contain?*

| Claim | Description |
| --- | --- |
| `id` | the consumer's DID (the holder) |
| `provider` | the DID of the provider that approved the request |
| `data` | the data covered: a list of `offerings`, or `allOfferings` for all offerings of the provider that are available on request |
| `purpose` | optional: the purpose of use stated by the provider |

An offering is referenced by the identifier of its dataset in the provider's catalogue (core 12.1).
An authorization for all offerings covers every offering of the provider whose contract policy
contains the `authorization` constraint, including offerings added after the approval, so that a
provider with many offerings can approve a consumer once.
The schema and an example are published under [schemas](../schemas/README.md).

## Issuance

*How is an access authorization issued?*

1. Following an approval, the access request service submits the decision to an issuer appointed
   for the AccessAuthorizationCredential (core 9.2).
2. The issuer confirms that the decision comes from the provider named in it and that both the
   provider and the consumer hold a valid MembershipCredential. The issuer does not assess the
   decision itself.
3. The issuer issues the AccessAuthorizationCredential into the consumer's wallet.

A rejection results in no credential.

## Limits

*How long is an access authorization valid, and when does it end?*

- An access authorization is valid for the period the provider approved, and for a maximum of
  **\<authorization validity\>** months.
- The provider MAY withdraw an access authorization at any time, and the issuer revokes it as
  described in core 10.6.
- The issuer MUST revoke all access authorizations granted by or to a participant whose membership
  is suspended or revoked.
- When an access authorization is withdrawn, revoked or expires, the agreements concluded on its
  basis end at once. The provider refuses new transfers under them and terminates the transfers
  that are still running. This version allows no transition period.
- An access authorization cannot be passed on. Its holder MUST NOT grant others access to the data
  on its basis, and each consumer requires its own decision of the provider.

## Use

*How does a provider accept and verify an access authorization?*

The module adds the following constraint to the policy vocabulary in core 12.2:

| Left operand | Condition |
| --- | --- |
| `authorization` | the counterparty holds a valid AccessAuthorizationCredential issued for this provider that covers this offering |

Without this constraint in the contract policy, an AccessAuthorizationCredential does not grant
access.

During contract negotiation, the consumer presents its MembershipCredential together with the
AccessAuthorizationCredentials issued for the provider. The provider requests only the
authorizations that name it as the provider (core 10.5), and the consumer's wallet MUST NOT present
an access authorization to any participant other than the provider named in it. A provider thus
does not learn from which other providers the consumer holds authorizations. The provider verifies
the credentials as described in core 10.5 and checks that the authorization covers the offering.

A purpose stated in the authorization binds the consumer as a usage term (core 12.3) in every
agreement concluded on the basis of the authorization. The purpose is not repeated in the policy of
the agreement, which is the same for every consumer of the offering, but is binding through the
authorization itself, which both parties retain. The connector does not evaluate it.

When a transfer is started under an agreement concluded on the basis of an access authorization,
the provider MUST verify the authorization again and refuse the transfer if it has been withdrawn
or has expired.

The provider is liable for its decisions, and the issuer is liable for issuing only on a decision of
the provider. In addition to the evidence listed in core 12.6, the provider retains its decisions and
every AccessAuthorizationCredential presented to it, and the consumer retains its own
authorizations, including after they have ended.

## Risks

*Which risks does access authorization introduce?*

| Risk | Mitigation |
| --- | --- |
| An authorization is forged or broader than the provider decided | issuance only on an authenticated decision of the provider, limited scope and validity, and no passing on |
| A withdrawn authorization is still used | status check at every negotiation and at the start of every transfer (core 10.5, 10.6), and termination of the transfers still running |
| A consumer discloses to one provider the authorizations it holds from others | requests and presentations limited to the authorizations that name the provider addressed |

## Open decisions

*Which questions about access authorization are still open?*

**Open:** whether a future version allows the holder of an authorization to grant narrower access
to others, for example a machine owner to an auditor, without a new decision of the provider. Until
then, an access authorization cannot be passed on (see [Limits](#limits)).
