# PCSS Trust Framework

The PCSS Trust Framework (PTF) defines the rules under which organisations in a data space identify
one another, are admitted, prove facts about themselves and exchange data under agreed policies. It
provides a common basis of trust between participants that have no prior business relationship.
PTF is developed by Poznańskie Centrum Superkomputerowo-Sieciowe (PCSS).

PTF is designed to be lightweight and reusable. Each rule is either verified by software or
assigned to an accountable role, and all choices specific to a data space are made in its profile
rather than fixed in the core.

## How it works

PTF is built on open standards from the W3C and the Eclipse Dataspace Working Group. Each
organisation is identified by a [decentralized identifier](https://www.w3.org/TR/did-core/) (DID),
by default using the [`did:web`](https://w3c-ccg.github.io/did-method-web/) method, which publishes
the organisation's public keys under its own web domain. A profile can permit further methods. Facts about an organisation, such as its
membership of the data space, are expressed as
[verifiable credentials](https://www.w3.org/TR/vc-data-model-2.0/). A verifiable credential is a
statement digitally signed by an issuer, stored by the organisation in its wallet and verifiable by
any party using the issuer's public key. Credentials are exchanged between participants using the
[Decentralized Claims Protocol](https://eclipse-dataspace-dcp.github.io/decentralized-claims-protocol/)
(DCP), while catalogue requests, contract negotiations and data transfers use the
[Dataspace Protocol](https://eclipse-dataspace-protocol-base.github.io/DataspaceProtocol/) (DSP).

The model is decentralised. Credentials are presented and verified directly between the two
participants of an exchange, and the verifier relies only on published lists that it can cache.
The shared services of the data space admit participants and publish these lists, but no central
service takes part in a transaction or has to be available while it takes place.

![How trust works in PTF](img/overview.svg)

The numbers in the diagram correspond to the steps below.

1. The governing authority admits organisations to the data space, appoints one or more issuers and
   publishes the list of trusted issuers. The list can also include issuers from other frameworks,
   recognised for specific external credential types only. External issuers manage their own
   credentials and status lists, and the governing authority does not instruct them
   (core 10.1).
2. Upon admission, an issuer provides the organisation with a MembershipCredential, a signed
   statement confirming its membership together with its legal name, identifier and country. Each
   issuer also publishes a status list that shows whether its credentials have been revoked or
   suspended.
3. The organisation stores the credential in its wallet. Its connector presents the credential
   whenever it requests a catalogue, negotiates a contract or initiates a transfer.
4. The receiving participant verifies the credential directly. It checks the signature, confirms
   that the issuer is on the trusted issuer list and reads the revocation status from the issuer's
   status list. No central service is involved at this stage.
5. The provider's policy then determines whether the requesting participant is granted access to
   the specific offering.

## Delegation (optional)

Delegation is an optional module that a data space enables through its profile. It allows
one participant, the delegate, to obtain data on behalf of another participant, the delegator, that
is entitled to that data. For example, a farm advisor can retrieve machinery data for a cooperative
that represents the farmer who owns it.

![Delegation in PTF](img/delegation.svg)

1. The delegator sends a signed delegation request to an issuer appointed for delegation.
2. The issuer issues a DelegationCredential into the delegate's wallet. The delegator can revoke it
   at any time.
3. The delegate presents its MembershipCredential and the DelegationCredential when it requests
   data.
4. The provider verifies both credentials and checks that the request stays within the delegation.
5. The provider's policy decides, through the `delegatedBy` constraint, whether delegates are
   accepted.

The complete rules are set out in the [delegation module](modules/delegation.md).

## Access authorization (optional)

Access authorization is an optional module that a data space enables through its profile. It allows
a provider to make offerings available on request and to decide on each request, instead of stating
in advance which participants may conclude an agreement. For example, a farmer can approve each
organisation that asks for the data of his holding.

1. The consumer sends a request through the access request service of the data space.
2. The provider approves or rejects the request.
3. Upon approval, the decision takes effect through the mechanism the provider uses: an offer in the
   provider's connector that only the consumer can see, an entry in the provider's authorization
   registry, or an AccessAuthorizationCredential that an issuer issues into the consumer's wallet.
   The provider can withdraw it at any time.
4. The consumer negotiates a contract, and the provider's connector checks the authorization through
   the `authorization` constraint.

Where the provider allows it, the consumer can pass its authorization on to another participant,
for example a machine owner to its auditor. The grant is checked against the original authorization
and takes effect as an authorization of its own, which ends together with the original.

The complete rules are set out in the [access authorization module](modules/access-authorization.md).

## Three layers

A trust framework operates on three layers, each building on the one above it. The governance layer
defines the rules, the legal layer makes them binding through the agreements participants sign, and
the technical layer enforces them in every data exchange.

[![Governance layer](img/layer-governance.svg)](core.md#governance-layer)

[![Legal layer](img/layer-legal.svg)](core.md#legal-layer)

[![Technical layer](img/layer-technical.svg)](core.md#technical-layer)

Each layer is described in detail in its own part of the [core specification](core.md). Select a
layer to open it. Where a data space already has a rulebook, the rulebook typically covers the
governance and legal layers, and the profile states which document prevails in case of overlap.

## Services

The framework relies on a small number of services. The shared services are operated once for the
data space by the governing authority or by operators it appoints, while the participant services
are operated by each participant or by a hosting provider on its behalf. None of the shared services
takes part in a data exchange itself.

| Service | Purpose | Operated by |
| --- | --- | --- |
| Data Space Portal | applications, review and the participant's account | the data space |
| Data Space Hub | credentials, access requests, participant directory and trusted issuers | the data space |
| Federated Catalog | one search across all offerings (optional) | the data space |
| Hosting | connectors for participants without their own infrastructure (optional) | a hosting provider |
| Connector | publishing offerings, negotiating agreements and transferring data | each participant |
| Identity Hub | the participant's credentials, DID document and keys | each participant |
| Data Dashboard | user interface for the connector | each participant |

Each service is described in detail on the [Services](services.md) page.

## Participant obligations

A participant is required to:

- be a legal entity, or a natural person where the profile permits it, and apply through the
  onboarding portal or through the platform of its community
- sign the accession agreement
- operate a connector and a wallet, or have them operated by a hosting provider
- publish a DID (`did:web`, or another method the profile permits) and keep its signing keys in a
  key store that does not release them
- keep its registered data up to date, renew its credentials in time and retain a record of every
  agreement
- report security incidents (core 5.1)

The complete list of obligations is set out in core 3.5.

## Documents

| Document | Content |
| --- | --- |
| [Core specification](core.md) | The rules that apply in every data space using PTF. |
| [Services](services.md) | The services of the reference implementation and who operates them. |
| [Delegation module](modules/delegation.md) | Optional rules for acting on behalf of another party. |
| [Access authorization module](modules/access-authorization.md) | Optional rules for a provider's decision on each request for access. |
| [Credential schemas](schemas/README.md) | JSON Schemas, contexts and examples for the credentials. |
| [CEADS profile](profiles/ceads.md) | The choices made for the Common European Agricultural Data Space. |
| [CEADS: complete framework](profiles/ceads/framework.md) | The core specification with the values of the CEADS profile filled in. |
| [Profile template](profiles/template.md) | The template a data space completes to adopt the framework. |

The core specification is organised in the three layers above. It opens with an introduction and
closes with section 14, which describes how a data space adopts the framework through a profile.
Each subsection opens with the question it answers.

## Terminology

The term "trust framework" is used in two senses. The DSSC Blueprint refers to the complete set of
rules of a data space as its rulebook and reserves "trust framework" for a single technical
building block comprising trust anchors, trust services and compliance verification. Other
frameworks apply the term to the complete set of rules. PTF follows the broader usage and therefore
covers governance and legal rules in addition to technical ones.

## Adoption by other data spaces

A data space adopts PTF by completing the profile template. Requirements that a profile cannot
express are recorded under "Needs the core does not cover" in the profile
and are treated as change requests to the core.

## References

The structure of the framework draws on the following references.

| Reference | Topics |
| --- | --- |
| [DSSC Blueprint 3.0](https://blueprint.dssc.eu) | Business, governance, legal and technical building blocks of a data space |
| [ToIP Governance Metamodel 1.0](https://www.trustoverip.org/permalink/ToIP-Governance-Metamodel-Specification-V1.0-2021-12-21.pdf) | Structure of a governance framework: primary document, controlled documents and risk assessment |
