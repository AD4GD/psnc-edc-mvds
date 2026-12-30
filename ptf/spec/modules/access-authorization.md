# PTF module: access authorization

Version 0.2.

This module is optional and applies only in data spaces whose profile enables it through parameter
P28 (core 14.1). Where it is not enabled, access to an offering is decided only by its contract
policy (core 12.2).

## Purpose

*What is access authorization for?*

Some providers decide on each request whether a participant may obtain an offering, instead of
stating in advance a condition that any participant can prove. A farmer, for example, may want to
approve each organisation that asks for the data of his holding.

The module defines the request, the decision and its limits in the same way for every provider, and
offers three mechanisms through which a decision takes effect in the provider's connector: the
provider changes the policies of its connector, its connector queries an authorization registry, or
an issuer records the decision in a credential that the consumer presents. A data space permits one
or more of them in its profile (P28). Each provider can thus use the existing functions of its
connector, a permission system it already operates or the credentials of the data space, while
consumers request access in the same way in every case.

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
   it. It MAY state a purpose of use in an approval and allow the consumer to pass the authorization
   on (see [Passing on](#passing-on)), and SHOULD state the reason for a rejection.
4. The service informs the consumer of the decision, and of an approval only once it has taken
   effect (see [Mechanisms](#mechanisms)), so that the consumer can negotiate as soon as it learns
   of it.

A decision reaches the service authenticated as the provider's own, or, for a member registered
through a community, as given in the community's platform on the member's instruction (core 3.4).

## Authorizations

*What does an access authorization state, and who keeps it?*

Every access authorization states the following, whichever mechanism puts it into effect:

| Element | Description |
| --- | --- |
| Identifier | a unique identifier, assigned when the authorization is granted |
| Provider | the DID of the provider whose offerings it covers |
| Holder | the DID of the participant it admits |
| Data | a list of offerings, or all offerings of the provider that are available on request |
| Purpose | optional: the purpose of use stated by the provider |
| Period | the start and the end of its validity (see [Limits](#limits)) |
| Passing on | whether the holder may pass it on (see [Passing on](#passing-on)) |
| Origin | for an authorization passed on: the participant that passed it on and the authorization it comes from |
| Status | in force, withdrawn or expired |

An offering is referenced by the identifier of its dataset in the provider's catalogue (core 12.1).
An authorization for all offerings covers every offering of the provider whose contract policy
contains the `authorization` constraint, including offerings added after the approval, so that a
provider with many offerings can approve a consumer once.

The provider keeps a record of the authorizations it has granted, with their status and the
decisions on which they are based, including after they have ended (core 12.6). It keeps this
record under every mechanism, as withdrawals and authorizations passed on refer to it. The record
does not have to be a separate component, and a community MAY keep it for its members in its
platform (core 3.4).

## Mechanisms

*How does a decision take effect in the provider's connector?*

A decision takes effect through one of three mechanisms, and the profile states which of them
providers may use (P28). A provider uses one permitted mechanism for all its offerings available on
request and states it to the access request service, which passes each decision on to the
provider's policy management, to its authorization registry or to an issuer accordingly. Under
every mechanism, the consumer concludes the agreement through contract negotiation (core 12.4): an
access authorization allows the negotiation but does not replace the agreement.

| | Policy | Registry | Credential |
| --- | --- | --- | --- |
| Where the authorization is kept | in an offer of the provider for the holder | in the provider's authorization registry | in a credential in the holder's wallet |
| What the provider's connector checks | the policies of that offer | the answer of the registry | the credential presented by the holder |
| Change to the connector for each decision | yes | no | no |
| Component the provider needs | policy management for its connector | an authorization registry | none, as an appointed issuer issues the credential |
| When a withdrawal takes effect | when the offer is removed | at the next query of the registry | at the next check of the credential's status |
| Suited to | few offerings and requests, using only the core functions of the connector | providers that already operate a permission system | many offerings or requests, without a registry of the provider's own |

### Policy mechanism

*How does a decision take effect through the policies of the provider's connector?*

Under the policy mechanism, the provider's policy management changes the configuration of its
connector with each decision. Following an approval, it publishes, for each offering covered and
for each offering added later where the authorization covers all offerings, an additional offer
whose visibility policy and contract policy admit only the holder (the Named participants policy,
core 12.3), and whose contract policy limits it to the period of the authorization through the
`timeInterval` constraint (core 12.2). It removes these offers when the authorization is withdrawn
or expires. The offer that contains the `authorization` constraint only shows that the offering is
available on request, and the provider's connector MUST NOT conclude an agreement for it.

As each approval is published in an offer that only its holder can see, other participants do not
learn which consumers the provider has approved. The mechanism needs no function in the connector
beyond the core policy constraints, but every decision changes the configuration of the connector,
which becomes a burden for a provider with many offerings or requests.

### Registry mechanism

*How does a decision take effect through an authorization registry?*

Under the registry mechanism, the provider records each decision in an authorization registry, and
its connector queries the registry during contract negotiation and when a transfer starts. The
query states the holder's DID, taken from the authentication of the request (core 10.5), together
with the provider and the offering. The registry answers whether an authorization covering them is
in force, either directly or with signed evidence that the connector verifies. If the registry does
not answer and the connector holds no answer younger than **\<status cache age\>** hours, the
connector refuses the request.

The registry is part of the provider's own infrastructure. The provider operates it itself or
engages another party to operate it, such as its community, its hosting provider or the
authorization registry of another framework such as iSHARE, and remains accountable for it as for
its connector. The registry answers a query only when it is authenticated as the provider
concerned. It is not a shared service (core 11.1), so its availability affects only the offerings
of the providers that use it. As the interface between a connector and its registry concerns no
other participant, PTF does not prescribe it.

### Credential mechanism

*How does a decision take effect through a credential held by the consumer?*

Under the credential mechanism, an issuer records each approval in an AccessAuthorizationCredential
held by the consumer, and one contract policy that requires such a credential serves all offerings
that the provider makes available on request. As the decision is kept by the consumer, no component
of the provider changes with a decision, and none is queried during negotiation apart from the
status list of the issuer.

#### The AccessAuthorizationCredential

*What does an AccessAuthorizationCredential contain?*

| Claim | Description |
| --- | --- |
| `id` | the holder's DID |
| `provider` | the DID of the provider whose offerings it covers |
| `data` | the data covered: a list of `offerings`, or `allOfferings` for all offerings of the provider that are available on request |
| `purpose` | optional: the purpose of use stated by the provider |
| `mayPassOn` | optional: `true` if the holder may pass the authorization on |
| `passedOnBy` | optional, for an authorization passed on: the DID of the participant that passed it on |
| `passedOnFrom` | optional, for an authorization passed on: the `id` of the AccessAuthorizationCredential from which it was passed on |

The `id` of the credential is the identifier of the authorization, and the validity period of the
credential is the period of the authorization. The schema and examples are published under
[schemas](../schemas/README.md).

#### Issuance

*How is an AccessAuthorizationCredential issued?*

1. Following an approval, the access request service submits the decision to an issuer appointed
   for the AccessAuthorizationCredential (core 9.2).
2. The issuer confirms that the decision comes from the provider named in it and that both the
   provider and the consumer hold a valid MembershipCredential. The issuer does not assess the
   decision itself.
3. The issuer issues the AccessAuthorizationCredential into the consumer's wallet.

A rejection results in no credential.

The issuer can be a central issuer of the data space or a community appointed to issue access
authorizations on the decisions of its members (core 9.2). For this credential type, the population
on the trusted issuer list (core 9.3) names the providers whose decisions the issuer may record, and
a provider accepts an access authorization only from an issuer whose population includes it.

#### Presentation

*How does the consumer present an AccessAuthorizationCredential?*

During contract negotiation, the consumer presents its MembershipCredential together with the
AccessAuthorizationCredentials issued for the provider. The provider requests only the
authorizations that name it as the provider (core 10.5), and the consumer's wallet MUST NOT present
an access authorization to any participant other than the provider named in it. A provider thus
does not learn from which other providers the consumer holds authorizations. The provider verifies
the credentials as described in core 10.5 and checks that the authorization covers the offering.

## Use

*How does a provider accept and check an access authorization?*

The module adds the following constraint to the policy vocabulary in core 12.2:

| Left operand | Condition |
| --- | --- |
| `authorization` | the counterparty holds an access authorization of this provider that is in force and covers this offering |

Without this constraint in the contract policy, an access authorization does not grant access. The
connector evaluates the constraint with the answer of the registry under the registry mechanism and
with the credential presented under the credential mechanism. Under the policy mechanism, it
concludes no agreement for an offer that contains the constraint, and the holder negotiates on the
offer published for it instead.

A purpose stated in an access authorization binds the holder as a usage term (core 12.3) in every
agreement concluded on its basis. The connector does not evaluate it. It binds through the
authorization itself, which the access request service delivers to the holder with the decision and
which both parties retain.

When a transfer is started under an agreement concluded on the basis of an access authorization,
the provider MUST check again that the authorization is in force and refuse the transfer if it has
been withdrawn or has expired.

The provider is liable for its decisions, and the issuer is liable for issuing only on a decision of
the provider or on a grant checked as described in [Passing on](#passing-on). In addition to the
evidence listed in core 12.6, the provider retains its decisions and, under the credential
mechanism, every AccessAuthorizationCredential presented to it. The consumer retains its own
authorizations, including after they have ended.

## Passing on

*Can the holder of an access authorization admit other participants?*

Where the profile permits it (P28), a provider MAY allow in its approval that the holder passes the
authorization on, so that the holder can admit other participants without a new decision of the
provider. A machine owner that obtained the data of a machine from its manufacturer can, for
example, admit its auditor to the same data.

An authorization can be passed on through managed issuance or distributed issuance, which differ in
who issues the new authorization. This version supports managed issuance only.

### Managed issuance

*How does a holder pass its authorization on?*

Under managed issuance, the holder decides whom it admits but does not issue the authorization
itself. Its grant is checked against the original authorization when it is made, and it takes effect
through the provider's mechanism as an authorization of its own, which the provider checks during
negotiation like any other.

1. The holder submits a grant to the access request service, stating the participant it admits, the
   authorization it passes on, and the offerings, purpose and period of the grant. The service
   authenticates the holder in the same way as a consumer submitting a request.
2. Under the credential mechanism, the issuer of the original authorization checks the grant, and
   under the other mechanisms the provider does. The check confirms that the original authorization
   is in force and may be passed on, that the grant stays within it, and that the admitted
   participant holds a valid MembershipCredential.
3. The grant takes effect through the provider's mechanism. Under the credential mechanism, the
   issuer of the original authorization issues a new AccessAuthorizationCredential into the wallet
   of the admitted participant.
4. The service informs the admitted participant, the holder and the provider.

In the example above, under the credential mechanism, the issuer of the machine owner's credential
also issues the credential of the auditor. The auditor then negotiates with the manufacturer
directly and presents only its own credential.

Managed issuance reuses the issuers and the mechanism that the provider already relies on. A holder
does not need to operate an issuer to pass its authorization on, and the provider's connector does
not need to verify a chain of authorizations during negotiation.

### Rules

*Which rules apply to an authorization passed on?*

An authorization passed on is subject to the following rules:

- It names the participant that passed it on and the authorization it comes from (see
  [Authorizations](#authorizations)).
- It covers no offering that the original does not cover, states the purpose of the original if the
  original states one, and ends no later than the original.
- It cannot be passed on further.
- Its holder presents only its own authorization. The original is not presented, as the grant was
  checked against it before it took effect.
- The provider and the participant that passed it on MAY each withdraw it at any time.
- When the original is withdrawn, revoked or expires, every authorization passed on from it ends as
  well.
- The participant that passed it on is liable for the grant in the same way as the provider is for
  its decisions, and retains the grant as evidence (core 12.6).

### Distributed issuance

*Can the holder issue the new authorization itself?*

Under distributed issuance, the holder issues the authorization passed on itself, and the provider
verifies the chain of authorizations during negotiation. This version does not support it, as every
holder would need an issuer and every provider's connector would have to verify the chain (see
[Open decisions](#open-decisions)).

## Limits

*How long is an access authorization valid, and when does it end?*

- An access authorization is valid for the period the provider approved, and for a maximum of
  **\<authorization validity\>** months.
- The provider MAY withdraw an access authorization at any time. The withdrawal takes effect through
  the provider's mechanism within **\<status update time\>** hours: the offers published for the
  holder are removed, the registry records the authorization as withdrawn, or the issuer revokes
  the credential as described in core 10.6.
- The issuer MUST revoke all access authorizations granted by or to a participant whose membership
  is suspended or revoked. Under the policy and registry mechanisms, the membership check on every
  request (core 10.5) has the same effect.
- When an access authorization is withdrawn, revoked or expires, the agreements concluded on its
  basis end at once. The provider refuses new transfers under them and terminates the transfers
  that are still running. This version allows no transition period.
- The holder of an access authorization MUST NOT grant others access to the data on its basis,
  except by passing it on as described in [Passing on](#passing-on).

## Risks

*Which risks does access authorization introduce?*

| Risk | Mitigation |
| --- | --- |
| An authorization is forged or broader than the provider decided | issuance or recording only on an authenticated decision of the provider, limited scope and validity, and passing on only within the original |
| A withdrawn authorization is still used | a check at every negotiation and at the start of every transfer (core 10.5, 10.6), and termination of the transfers still running |
| A consumer discloses to one provider the authorizations it holds from others | requests and presentations limited to the authorizations that name the provider addressed |
| The policies of an offering reveal which consumers the provider has approved | under the policy mechanism, each approval in an offer that only its holder can see |
| The authorization registry of a provider is unavailable | refusal of requests without a recent answer, and a registry that affects only the providers using it |
| A holder passes on more than it was granted | a check of every grant against the original before it takes effect, and no passing on beyond one step |
| An authorization passed on outlives the original | the end of every authorization passed on when the original ends |

## Open decisions

*Which questions about access authorization are still open?*

**Open:** whether a future version allows access authorizations issued without an appointed issuer,
either by the provider for its own offerings or by a holder for an authorization it passes on
(distributed issuance). The provider would then verify the chain of authorizations during
negotiation.

**Open:** whether a data space may operate one authorization registry for all its providers, which
would place a shared service on the path of every negotiation, contrary to decentralised
verification ([core, Principles](../core.md#principles)).
