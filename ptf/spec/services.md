# Services

This page describes the services of the PCSS reference implementation and the PTF functions they
provide. PTF does not require these products (core 13.3): any implementation that meets the core
specification can take their place. The page describes the architecture of the reference
implementation for PTF 0.2.

![Services of the PCSS reference implementation](img/services.svg)

The services fall into two groups. The shared services are operated once for the whole data space
by the governing authority or by operators it appoints (core 11.2). The participant services are
operated by each participant itself, or by a hosting provider on its behalf (core 9.5). No shared
service is on the path of the exchanged data: participants exchange data and credentials directly
with each other.

## Who operates what

| Service | PTF function | Operated by |
| --- | --- | --- |
| [Data Space Portal](#data-space-portal) | onboarding portal (core 11.1) | the governing authority or an appointed operator |
| [Data Space Hub](#data-space-hub) | issuer service, participant directory, trusted issuer list, access requests (core 11.1) | the governing authority or an appointed issuer |
| [Federated Catalog](#federated-catalog) | catalogue service, optional (core 11.1) | an appointed catalogue operator |
| [Hosting](#hosting) | hosting, optional (core 9.5) | an appointed hosting provider |
| [Connector](#connector) | catalogue, negotiation and transfer over the Dataspace Protocol (core 13.1) | each participant or its hosting provider |
| [Identity Hub](#identity-hub) | wallet, DID document and keys (core 9.1, 9.4) | each participant or its hosting provider |
| [Data Dashboard](#data-dashboard) | user interface for the connector | each participant or its hosting provider |

## Shared services

### Data Space Portal

The Data Space Portal is the web application through which organisations join the data space. An
applicant submits its organisation data and requested roles, confirms its email address and follows
the review of its application. Administrators of the admission function review applications and
approve or reject them (core 3.3). After admission, a participant uses the portal to register its
connectors, request its credentials and keep its registered data up to date. Where access
authorization is enabled (core 12.7), participants also use the portal to request access to
offerings available on request, to decide on requests for their own offerings, unless they decide
in the platform of their community, and to pass on the authorizations they hold where the provider
allows it.

The portal is the front end of the Data Space Hub and holds no data of its own. A data space MAY
run several portals, for example one per community (core 11.1). People sign in to the portal through
the identity provider of the data space, which manages user accounts only. The identity of
organisations is established through their DIDs and credentials.

### Data Space Hub

The Data Space Hub is the central back end of the data space. It provides the following functions:

- **Admission records.** It stores applications, the checks performed and the admission decisions
  (core 3.2, 3.3).
- **Community registration.** It provides the interface through which an appointed community
  submits the applications of its members and receives the result (core 3.4).
- **Issuer service.** It issues, renews and revokes credentials, such as the MembershipCredential,
  the FederatedCatalogCredential and the AccessAuthorizationCredential, and publishes the issuer's
  DID document and status lists (core 10.2, 10.4, 10.6). Its signing keys are kept in a key store
  that does not release them (core 9.4).
- **Access requests.** It receives requests for offerings available on request, forwards them to the
  provider or to the platform of the provider's community, and passes each approval on according to
  the provider's mechanism: to the provider's policy management, to its authorization registry, or
  to the issuer service, which issues the AccessAuthorizationCredential to the consumer. It also
  receives the grants with which a holder passes an authorization on (core 11.1, 12.7).
- **Participant directory.** It keeps the list of participants with their DID, name, country and
  connector endpoints (core 11.1), and makes it available to recognised data spaces through a read
  interface (core 7.4).
- **Trusted issuer list.** It provides the list of trusted issuers. While the data space has a single
  issuer, the list MAY be distributed as configuration of the connectors (core 9.3).
- **Hosting and catalogue registration.** It sets up hosted participants on the hosting service and
  registers connectors with the Federated Catalog.

The hub is a single deployable component. A function is moved into a separate service only when it
needs a different availability, security exposure, operator or scale. The outputs that verifiers
depend on, namely the status lists, the trusted issuer list and the issuer's DID document, are
cached by verifiers, so a temporary outage of the hub does not interrupt data exchange (core 11.3).

### Federated Catalog

The Federated Catalog provides one search across the offerings of all participants (core 11.1). It
periodically requests the catalogue of every registered connector with its FederatedCatalogCredential
(core 10.1) and keeps the results in its own store. A connector returns only the offerings whose
visibility policy admits the catalogue: offerings open to all members, and restricted offerings whose provider
added the `catalogue` constraint (core 12.2). When a participant searches, the catalogue verifies
the participant's credentials with the Decentralized Claims Protocol and shows an offering only if
the participant satisfies its visibility policy, exactly as in the provider's own catalogue (core 12.1).
Where the profile permits a public listing (P27), the catalogue also answers searches without
authentication and then returns only the offerings open to all members. The Data Space Portal
presents the catalogue to its users, and to visitors where such a listing is permitted.

### Hosting

The hosting service runs connectors and identity hubs for participants that do not operate their own
infrastructure (core 9.5). Each hosted participant receives its own DID, keys and credential store,
and it remains the party to its own agreements. A hosted participant can move to its own
infrastructure or to another hosting provider at any time.

## Participant services

### Connector

The connector is the participant's component for data exchange. It is based on
[Eclipse Dataspace Components](https://github.com/eclipse-edc/Connector) and implements the Dataspace
Protocol (core 13.1). As a provider, it publishes offerings in its catalogue and evaluates their
visibility and contract policies, which EDC calls the access policy and the contract policy of a
contract definition, including the PTF policy constraints (core 12.2). As a consumer, it
requests catalogues, negotiates agreements and starts transfers. Its data plane carries the data
directly between the two participants.

### Identity Hub

The Identity Hub is the participant's wallet. It stores the participant's credentials and presents
them to other participants through the Decentralized Claims Protocol (core 10.5). It also publishes
the participant's DID document, for `did:web` under the participant's own domain, and issues the
tokens with which the connector
authenticates itself. The participant's signing keys are kept in a key store (Vault) that does not
release them (core 9.4).

### Data Dashboard

The Data Dashboard is the user interface for the connector. Users of a participant publish offerings
and set their visibility and contract policies, browse the catalogue of the data space, negotiate
agreements and start transfers. The dashboard is a convenience for people and is not required by PTF:
a participant can also use the connector's management interface directly.
