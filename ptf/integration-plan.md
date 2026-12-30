# PTF integration plan

This document plans the work needed to bring the PCSS data space stack in line with the PCSS Trust
Framework (PTF) as specified in [`spec/core.md`](spec/core.md). It covers the Data Space Hub, the
connector, the Identity Hub, the Federated Catalog and the Data Dashboard, records the decisions
taken so far and sets the order of the work. It reflects PTF core 0.2 and the CEADS profile 0.2, and
the state of `develop` and of the DEM-839 branch on 21 December 2026. Section numbers such as 10.6
refer to the core specification, and parameter numbers such as P28 to its section 14.1.

The document is a working plan and is not part of the published framework, which is built from
`ptf/spec` only.

## 1. Current state

The Data Space Portal has been rebuilt on mocked data (DEM-839). Its mock layer defines the API
that the hub has to implement, documented in [`src/data-space-portal/API.md`](../src/data-space-portal/API.md)
with the types in [`types.ts`](../src/data-space-portal/src/api/types.ts). The portal must not run
with mocks switched off until the hub serves this API.

The participant stack already uses the standards that PTF requires. The connector and the Identity
Hub run on Eclipse EDC 0.17 with the Dataspace Protocol 2025-1 and the Decentralized Claims Protocol
1.0, and EDC's verifier already checks the signature, the validity period and the subject of every
presented credential, as well as the StatusList2021 and Bitstring Status List entries. What is
missing is the layer that PTF adds on top of these standards: the credentials that the hub issues,
the trust rules that the connectors apply, the rules that decide who sees which offering in the
catalogue and the access authorizations that providers grant for offerings available on request. The hub itself implements almost none of the new API.

| Component | State |
| --- | --- |
| Data Space Portal | Rebuilt for PTF on mocks; defines the hub API v2 |
| Data Space Hub | API v1 only; issues VC Data Model 1.1 credentials without status; no governance objects |
| Connector | DSP 2025-1 and DCP 1.0; three of the nine PTF constraints; one global issuer list |
| Identity Hub | Upstream wallet; credentials pushed by the hub through the Identity API |
| Federated Catalog | Geo, text and keyword search with paging and totals; no per-searcher visibility |
| Data Dashboard | Policy builder with legacy constraints; free-form DCAT metadata |

## 2. Deviations from PTF

The analysis found the following points on which the current code contradicts the specification.

1. **Credential format.** The hub issues VC Data Model 1.1 credentials as JWTs with the header
   `typ: JWT` and a `vc` claim, with claims in the namespace `https://w3id.org/mvd/credentials/`,
   to the DID of a connector rather than of the participant, and without `credentialStatus`
   ([`vc_generator_service.py`](../src/data-space-hub/api/services/app/vc_generator_service.py),
   [`vault_service.py`](../src/data-space-hub/api/services/clients/vault_service.py)). PTF requires Data Model 2.0 secured as `vc+jwt`, the claims of the PTF schemas and
   Bitstring Status List entries for revocation and suspension (10.3, 10.6).
2. **DataProcessorCredential.** The hub issues a DataProcessorCredential whose `purpose` and
   `region` are declared by the holder, every DSP request asks for it, and the `purpose` and
   `location` constraints read it. PTF excludes claims the issuer has not verified and requires a
   verifier to request only the credentials its policy needs (10.1, 10.5, 12.2).
3. **Trusted issuers.** The connectors read one static list of issuer DIDs and trust each of them
   for every credential type
   ([`DcpPatchExtension.java`](../src/shared-extensions/dcp-impl/src/main/java/org/eclipse/edc/demo/dcp/core/DcpPatchExtension.java#L78)).
   There is no trust per credential type, no block list and no refresh from a published list (9.3,
   7.3).
4. **Catalogue visibility.** The connector lists every offering to the holder of a
   FederatedCatalogCredential without evaluating the visibility policy (the EDC access policy)
   ([`FederatedCatalogListingExtension.java`](../src/edc-connector/extensions/psnc-policy-engine/src/main/java/com/psnc/connector/policy/FederatedCatalogListingExtension.java)),
   and the Federated Catalog returns everything to any caller holding its API key. PTF requires that
   the credential grants nothing by itself and that each offering is shown only to the participants
   its visibility policy admits (10.1, 12.1).
5. **Unknown constraints.** EDC refuses a policy with an unknown constraint when it is written, but
   silently drops a constraint that is not bound to the evaluated scope. PTF requires a connector to
   refuse such a request (12.2).

## 3. Decisions

| # | Question | Decision | Consequence |
| --- | --- | --- | --- |
| D1 | Who issues the credentials | The Data Space Hub | The hub implements Data Model 2.0 `vc+jwt` and the Bitstring status lists itself. EDC's IssuerService is not used. |
| D2 | How users sign in, and how a catalogue search is authenticated | Username and password, or sign-in with the organisation's credentials | Designed in section 5. A credential sign-in also gives the hub the presentation against which the visibility policies are evaluated. |
| D3 | How a provider publishes the visibility policy of an offering (12.1) | Resolved separately on `develop` by Mateusz | The catalogue work in package C builds on that change. |
| D4 | Format of the trusted issuer list | A `vc+jwt` credential issued by the governing authority, as PTF 0.2 now requires (9.3) | The connectors load it and refresh it at the `<issuer list refresh interval>` through the `ptf-trusted-issuers` extension. |
| D5 | Migration of the running data spaces | A migration script, prepared later | Part of the release in phase 1, see package F. |
| D6 | What the conformance test proves (3.3 step 6, 4.1) | That the participant can actually communicate in the data space | Designed in section 6. |
| D7 | Who receives access requests and issues the AccessAuthorizationCredentials (P28) | The Data Space Hub, as the access request service and the central issuer, as the CEADS profile 0.2 states | Package D gains slice 9 and the connector the `ptf-access-authorization` extension. |

One DID per participant was decided with DEM-839. Today the DIDs are stored per connector, so the
migration has to assign each participant a single DID.

## 4. Work packages

### A. Credentials and issuer (hub)

Every other package depends on this one, because the connectors, the catalogue and the portal all
read the claims that the hub issues.

- Issue Data Model 2.0 credentials secured as `vc+jwt`: the credential itself is the JWT payload,
  with `validFrom`, `validUntil` and a `urn:uuid:` identifier. The claims and contexts follow
  [`spec/schemas`](spec/schemas/README.md), each credential is validated against its schema before
  signing, and the subject is the participant's DID.
- Publish one Bitstring status list for revocation and one for suspension per issuer, as signed
  credentials at a public URL. The hub allocates a position for each credential, revokes on a change
  of registered data, a withdrawal or an exclusion, and suspends and reinstates on measures. The
  connectors need no new code for this, because EDC already rejects a credential whose bit is set
  for either purpose.
- Add `assertionMethod` to the issuer's DID document, record the credential's real identifier and
  expiry, and add a suspended state to the credential records.
- Retire the DataProcessorCredential, and issue the FederatedCatalogCredential according to its PTF
  schema.
- Issue without a manual step (10.4): the MembershipCredential as soon as the admission decision is
  recorded and the participant's DID is set up, and the AccessAuthorizationCredential as soon as the
  provider's approval is recorded and both parties are confirmed as members.
- Renew before expiry without a request from the participant (10.4): the hub verifies again that the
  organisation exists and that its registered data is unchanged, and repeats the conformance test
  (4.2). The framework sets no renewal window; the portal contract uses 30 days.

### B. Connector extensions

The extensions extend `psnc-policy-engine` or are added as modules next to it.

| Extension | Function | EDC SPI |
| --- | --- | --- |
| `ptf-policy-vocabulary` | Adds the constraints `dataSpace`, `country`, `memberOf`, `assuranceLevel`, `attribute` and `catalogue` in the namespace `https://w3id.org/psnc/policy/v1/`. `membership` also checks the `dataSpace` claim. Claims are read from the PTF namespace. The constraints `purpose`, `location`, `DataAccess.level` and the legacy `MembershipCredential` function are removed. | `AtomicConstraintRuleFunction`, `RuleBindingRegistry` |
| `ptf-trusted-issuers` | Loads the trusted issuer list (D4), registers each issuer for its credential types and validity period, refreshes the list at the PTF interval, keeps the last valid copy and supplies the block list. Replaces the registration for all types. | `TrustedIssuerRegistry` |
| `ptf-dataspace-guard` | Without a `dataSpace` constraint, admits only participants whose MembershipCredential was issued in this data space, and rejects DIDs on the block list. | policy pre- and post-validators |
| `ptf-scope-extractor` | Requests only the credentials that a policy needs, such as an attribute credential for `attribute`. The default DataProcessorCredential scope is removed from the configuration. | `ScopeExtractor` |
| `ptf-strict-constraints` | Refuses a request whose policy contains a constraint that is not bound to the evaluated scope, instead of dropping it. | `PolicyValidatorRule` |
| `portal-sign-in` | Issues the token for the credential sign-in to the portal (section 5). | `SecureTokenService` |
| `ptf-evidence` | Records the agreement, the policy, the counterparty's DID and the timestamps of the negotiation and of the start and end of each transfer in an append-only table with a retention period (12.6). | `EventSubscriber` |
| `ptf-access-authorization` | Adds the `authorization` constraint: the counterparty holds a valid AccessAuthorizationCredential issued for this provider that names the offering or covers all its offerings available on request. Checks it again at the start of every transfer, ends the agreements concluded on its basis when it is withdrawn, revoked or expired, and terminates the transfers still running. The scope extractor requests the credential only for a policy with this constraint. CEADS enables it (P28). | `AtomicConstraintRuleFunction`, `ScopeExtractor`, `EventSubscriber` |
| `ptf-delegation` | Adds the `delegatedBy` constraint and keeps the DelegationCredentials presented. The scope names offerings or all offerings of a provider, without data categories. Needed only once a profile enables delegation (P23). | `AtomicConstraintRuleFunction` |

Once the `catalogue` constraint exists and the visibility policy is published with each offering (D3),
`FederatedCatalogListingExtension` is removed. The revocation cache
(`edc.iam.credential.revocation.cache.validity`) is set to stay within the status cache age of 10.6.

### Identity Hub

The Identity Hub needs little code of its own. Two points need a short spike before package A
starts: whether Identity Hub 0.17 stores and presents Data Model 2.0 credentials in the
`VC2_0_JOSE` format, and whether it accepts credentials from the issuer through the DCP storage
API, which would let the hub deliver credentials into the wallets of participants with their own
infrastructure. Key rotation at the PTF interval should be automated on top of the existing
`set-participant-key` script, and a signer backed by Vault Transit would keep private keys inside
the vault as 9.4 requires.

### C. Federated Catalog

- Store the visibility policy of each offering, once it is published (D3), and classify each offering
  as open to all members or restricted. Mark the contract offers whose policy contains the
  `authorization` constraint as available on request, and keep the standard usage terms of each
  offer apart from its constraints (12.3).
- Filter each search by the searcher's credentials while keeping paging and totals correct. The
  distinct visibility policies are evaluated once per request, and the admitted ones are passed to the
  SQL query.
- Accept searches authenticated with DCP by answering DSP catalogue requests from the cache, and
  offer the public mode of P27 for offerings open to all members.
- Return what the portal needs: keyword counts, the bounding box of `dct:spatial`, the time of the
  last crawl, and the most recently modified offerings first by default. A geometry column with a
  spatial index is optional.
- Fetch the image named by `foaf:depiction` when crawling, with limits on size and media type and
  protection against requests to internal addresses, and serve that copy to the hub.

### D. Hub API v2

This is the largest package. It is delivered in slices, each of which switches a group of portal
pages from the mocks to the hub.

1. **Foundations.** The `/api/v2` router, errors as `{code, message}` with the statuses 401, 403,
   404, 409 and 422, and paging as `{items, total}`. `GET /session` returns the five roles and the
   three governance functions, and community platforms get a client-credentials client. The profile
   (P1 to P28 and the values of Annex B, marked provisional) is configuration served by
   `GET /profile`. A scheduler handles the deadlines in working days and the notice, remedy and
   appeal periods, and an audit log records administrative actions (11.2, 13.2).
2. **Data model.** A new schema for applications, checks, decisions, participants with their DID,
   status, assurance level and community, credentials and status positions, change requests,
   measures, appointments, trusted issuer list versions, the block list, recognised data spaces,
   delegations, communities and incidents.
3. **Public pages.** Profile, accession agreement, operators, directory with its summary, trusted
   issuer list.
4. **Onboarding.** Application, email confirmation with the creation of the applicant's account,
   accession agreement, checks and registry lookups, decision, set-up, automatic issuance of the
   credential, conformance test and listing in the directory. A hosted set-up reuses the existing provisioning of hosted tenants,
   while a participant with its own infrastructure proves control of its DID by signing a
   challenge, which requires `did:web` resolution and JWS verification in the hub.
5. **Participants and credentials.** Contact data, connector endpoints, change requests, withdrawal,
   renewal by the issuer with the register check and the conformance test, revocation, suspension and
   reinstatement.
6. **Catalogue.** List, detail and keywords, the place filter translated into WKT criteria, policies
   stated as conditions in words, and providers that are not active left out. Requires package C.
7. **Governance.** Measures and appeals, appointments, the trusted issuer list with its draft and
   publication, external issuers, the block list, recognised data spaces, the worklist, reports and
   incidents.
8. **Communities and delegation.** Community registrations (P26), with the platform's record of the
   member's explicit acceptance (3.4), and delegation (P23), which the CEADS profile does not enable.
9. **Access authorization (P28).** Access requests from consumers, decisions by the provider or, for
   a member registered through a community, by the community platform, authorizations with their
   credentials, withdrawal, and revocation of every authorization of a party that is suspended or
   leaves. Requires slice 5 and the connector extension `ptf-access-authorization`.

API v1, including its iSHARE paths, stays in place until the CEADS and SAGE deployments have moved
to v2.

### E. Data Dashboard

- **Policy builder.** The PTF namespace, the three standard policies of 12.3 (Members, Named
  participants, Attribute holders), an option that lists a restricted offering in the catalogue
  service, an option that makes an offer available on request (the `authorization` constraint), and
  the standard usage terms of 12.3 (purpose, no redistribution, deletion) as contract terms rather
  than constraints, placed as the framework settles it (Annex A, item 4)
  ([`policy-presets.ts`](../src/data-dashboard/src/modules/app/policy-presets.ts)).
- **Asset editor.** Title and description required, keywords, `dct:spatial` drawn on a map with the
  portal's map component, `foaf:depiction`, and `dct:modified` set on save.
- **Catalogue browser.** `dct:title`, a map for the place filter, keyword facets and images.
- **Sign-in to the portal.** The page that completes the credential sign-in (section 5).

### F. Deployment, migration and tests

- Keycloak roles, governance functions and clients for the portal, the hub's profile file, the URL
  of the trusted issuer list and the revocation settings, in the docker, instruction and deployment
  trees.
- A migration script (D5) that moves the v1 participants to the new schema, assigns one DID per
  participant, sets the Keycloak roles and reissues every credential in the new format.
- API and database tests for the hub, which today has tests for Vault and credential typing only,
  and smoke tests for the PTF flows on the devstack.

## 5. Sign-in with credentials

PTF credentials belong to the organisation and are held in its Identity Hub, not in a wallet of the
person who signs in. Sign-in with a personal wallet through OpenID for Verifiable Presentations
would require a credential for the person representing the organisation, which PTF does not
define, and is therefore left for a later change request to the framework. The sign-in described
here uses the Decentralized Claims Protocol instead, the same protocol with which connectors prove
their membership to each other.

```mermaid
sequenceDiagram
    actor U as User
    participant P as Portal
    participant K as Keycloak
    participant D as Dashboard
    participant C as Connector
    participant W as Identity Hub
    participant H as Data Space Hub
    U->>P: Sign in with your organisation
    P->>K: Authorisation request
    K->>U: Choice of organisation
    K->>D: Redirect to the organisation's dashboard
    D->>C: Request a sign-in token
    C->>W: Self-issued token for the hub's DID
    W-->>C: ID token with an access token
    C-->>D: Token
    D->>K: Token
    K->>H: Verify the token
    H->>H: Resolve the DID, check the signature
    H->>W: Presentation query with the access token
    W-->>H: Verifiable presentation
    H->>H: Check issuers and status lists
    H-->>K: Participant
    K-->>P: Portal session
```

The user chooses "Sign in with your organisation" on the portal's sign-in page and selects the
organisation, and Keycloak redirects to that organisation's dashboard. For hosted participants the
hub already knows the dashboard address, while participants with their own infrastructure register
it with their connector. The user is signed in to the dashboard already, and the dashboard asks the
connector for a sign-in token. The connector obtains it from the token service of its Identity Hub
in the same way as for a DSP request: a self-issued ID token addressed to the hub's DID, valid for a
few minutes and usable once, which carries an access token for the MembershipCredential and for the
attribute credentials the profile accepts. Keycloak passes the token to the hub, which verifies it
as any DCP verifier would and returns the participant, and Keycloak then issues the portal session
as usual. Because the portal session still comes from Keycloak, the hub API needs no second way of
authenticating its callers.

| Component | Work |
| --- | --- |
| Connector | `portal-sign-in` extension with a management endpoint that obtains the token |
| Data Dashboard | Page that completes the round trip to Keycloak |
| Data Space Hub | DCP verification module: `did:web` resolution, EdDSA and ES256 signatures, presentation query, trusted issuer list, status lists and single use of tokens. The DID proof during set-up and the conformance test reuse it. |
| Keycloak | Authenticator in [`src/keycloak`](../src/keycloak) that offers the option on the sign-in page and calls the hub |

A credential proves the identity of the organisation, not of the person, so a session opened this
way acts for the participant, and the name of the person is the one the dashboard reports. Staff
of the governing authority and of the issuers keep personal accounts with passwords, because
administrative access must be personal (11.2), and applicants sign in with a password because they
hold no credential yet.

The hub keeps the verified presentation for the duration of the session and evaluates the access
policies of catalogue offerings against it, including credentials from external issuers. After a
sign-in with a password, the hub evaluates them against the claims of the credentials that the data
space has issued to the participant.

## 6. Conformance test

The conformance test shows that a participant can take part in real exchanges, both as a provider
and as a consumer. The governing authority operates three test identities as tenants of the hosted
connector, none of which is listed in the directory:

- a valid identity with a valid MembershipCredential and one test offering open to all members,
- a suspended identity whose credential has its suspension bit set,
- an untrusted identity whose credential comes from an issuer that is not on the trusted issuer
  list.

| Check | Method | What it proves |
| --- | --- | --- |
| `didResolves` | The DID document is fetched over HTTPS and checked for the credential service endpoint and the key types (Ed25519 or P-256, no RSA). | 9.1, 9.4 |
| `catalogueAnswers` | The valid identity requests the participant's catalogue over DSP 2025-1. | The participant verifies credentials and answers. |
| `unauthenticatedRejected` | The same request without a token receives 401. | The participant refuses unauthenticated requests. |
| `revokedRejected` | The suspended identity's request is refused. | The participant checks status lists (10.6). |
| `untrustedRejected` | The untrusted identity's request is refused. | The participant applies the trusted issuer list (9.3). |
| `walletPresents` | The participant's connector concludes an agreement for the test offering, and the hub finds the finalised negotiation in the records of the valid identity. | The participant's wallet presents its MembershipCredential, and agreements work (12.4). |

For a hosted participant the hub starts the negotiation itself, so the whole test runs without user
action. A participant with its own connector sees the DID and DSP address of the valid identity in
the portal, negotiates the test offering from its dashboard and then starts the test. The same test
is repeated at each renewal of the participant's credentials (4.2) and serves the conformance test
with a member that the recognition of another data space requires (7.2). Because renewal runs
without the participant, a participant with its own connector keeps the test offering negotiable.

The checks `revokedRejected` and `untrustedRejected` are not yet in the portal contract and have to
be added to `ConformanceCheckId` in [`types.ts`](../src/data-space-portal/src/api/types.ts), to the
mock in [`rules.ts`](../src/data-space-portal/src/mock/rules.ts) and to `API.md`, together with the
credential sign-in.

## 7. Phases

| Phase | Content | Reason for the position |
| --- | --- | --- |
| 0 | Spikes on the Identity Hub's support for `VC2_0_JOSE` and the DCP storage API. | Independent and small |
| 1 | Package A, the extensions `ptf-policy-vocabulary`, `ptf-trusted-issuers`, `ptf-dataspace-guard`, `ptf-scope-extractor` and `ptf-strict-constraints`, and the migration script, released together as one MINOR release with all credentials reissued | Old and new connectors cannot communicate across this change, so it is made once |
| 2 | Hub API v2, slices 1 to 5: foundations, data model, public pages, onboarding, participants and credentials. DCP verification module and the conformance test. | The largest visible result in the portal |
| 3 | Credential sign-in, package C, slices 6 and 9, `ptf-access-authorization` and the dashboard's policy builder and asset editor, followed by the removal of the catalogue bypass | Depends on phase 1 and on D3. CEADS enables access authorization (P28). |
| 4 | Slices 7 and 8, `ptf-evidence`, `ptf-delegation` and the Vault Transit signer | Less urgent for CEADS, which enables neither delegation (P23) nor recognised data spaces (P20) |

## 8. Open points

The following points are not decided by this plan and need either a decision of the governing
authority or a change request to the framework.

- **Catalogue search for portal users.** 12.1 requires the catalogue service to authenticate each
  search with DCP, but does not say how a person searching through the portal is authenticated.
  The design in section 5 answers this for the reference implementation, and the framework should
  state it.
- **Status entries.** The credential schemas allow one `credentialStatus` entry, while a
  MembershipCredential has to be both revocable and suspendable. The contract gives every
  credential one entry of each purpose, and the schemas should allow it.
- **Register of agricultural holdings.** A farmer's number in such a register can only be a
  `nationalRegister` identifier, which does not name the register.
- **Open decisions of Annex A.** The accession agreement template, liability limits and governing
  law, the registration of the namespace `https://w3id.org/psnc/`, and the placement of the standard
  usage terms in a policy, which the framework leaves to be confirmed with the reference
  implementation.
- **Renewal window.** 10.4 requires renewal before expiry but sets no window. The portal contract
  treats a credential as due 30 days before it expires.

## 9. Risks

- **Interoperability break.** The change of credential format, claim namespace and DCP scopes means
  that connectors before and after phase 1 cannot verify each other. The release has to be
  coordinated across each data space, with every credential reissued, and the connectors should
  accept both claim namespaces for one release.
- **Identity model.** Moving from DIDs per connector to one DID per participant changes the subject
  of every credential and the registration in the Federated Catalog.
- **Missing scheduler.** The hub has no background jobs, while working-day deadlines, notice
  periods, expiry, renewal and status updates all depend on them.
- **Unverified assumptions.** The Identity Hub's support for Data Model 2.0 credentials and the DCP
  storage API has not been tested, and the statements about EDC's behaviour come from reading its
  0.17 libraries rather than from running them. The spikes of phase 0 settle the first point
  before package A starts.
