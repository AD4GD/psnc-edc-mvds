# Data Space Hub API v2 (portal contract)

This document lists the API that the Data Space Portal calls and that the Data Space Hub implements
for the PCSS Trust Framework (PTF). The types are defined in [`src/api/types.ts`](src/api/types.ts)
and the calls in [`src/api/HubApi.ts`](src/api/HubApi.ts). The mock in [`src/mock`](src/mock)
implements the same interface, including the rules listed below, so the portal behaves the same on
mock data as on the hub. Section numbers refer to `ptf/spec/core.md`.

## Conventions

- Base path `/api/v2`. Version 1 stays in place until the portal no longer uses it.
- Authentication with the bearer token of the data space's identity provider. `GET /session` tells
  the portal who the user is: the roles (`applicant`, `participant`, `community`, `issuer`,
  `governingAuthority`), the governance functions (`steering`, `admission`, `technical`) and the ids
  of the user's application, participant, community and issuer.
- Paths carry ids, never DIDs: a `did:web` with a port contains `%3A`, which a path decodes.
- Every list that can grow takes `offset` and `limit` (25 when omitted, at most 100), most also
  `q`, and returns `{ items, total }`. The portal pages its tables and loads the catalogue as the
  user scrolls. It never loads a whole list to count it: counts come from `total`, from
  `GET /directory-summary` or from `GET /worklist`.
- Errors return `{ "code": "...", "message": "..." }` with status 401 (not signed in), 403 (wrong
  role or function), 404, 409 (wrong state, such as a stage or a pending request), 422 (invalid
  input) or 503 (a service the hub depends on is unavailable). The portal shows `message` to the user, so it is written in plain English. A message
  cites the PTF rule it enforces in parentheses, such as `(9.1, P24)` for core sections, profile
  parameters, `delegation module` and `access authorization module`; the portal removes them from the sentence and links them to
  the framework at the profile's `frameworkUrl`.
- Timestamps are ISO 8601, countries ISO 3166-1 alpha-2.

## Endpoints

| Method and path | Caller | PTF |
| --- | --- | --- |
| **Public** | | |
| `GET /profile` | anyone | 14.1, Annex B |
| `GET /accession-agreement` | anyone | 8.1 |
| `GET /operators` | anyone | 11.2 |
| `GET /directory` · `GET /directory/{participantId}` | anyone, recognised data spaces | 11.1, 7.4 |
| `GET /directory-summary` (counts and countries of the listed participants) | anyone | 11.1 |
| `GET /trusted-issuers` (published list with the block list) | anyone | 9.3, 7.3 |
| `GET /catalogue` · `GET /catalogue/{id}` | signed-in users; visitors where the profile allows it | 11.1, 12.1 |
| `GET /catalogue-keywords` (the 30 most frequent, with their number of offerings) | as `GET /catalogue` | 11.1 |
| `POST /applications` | anyone | 3.1, 3.3 step 1 |
| `POST /applications/email-confirmations` | anyone (link in the email) | 3.2 |
| `GET /session` | signed in | |
| **Applications** | | |
| `GET /applications` · `GET /applications/{id}` | applicant (own), issuer, governing authority, community (own members) | 3.3 |
| `POST /applications/{id}/agreement` | applicant | 8.1, 3.2 |
| `GET /applications/{id}/agreement/signed-copy` (the uploaded PDF) | as `GET /applications/{id}` | 8.1, 3.2 |
| `PUT /applications/{id}/checks/{checkId}` | issuer | 3.2, 3.4 |
| `POST /registry-lookups` | issuer | 3.2 |
| `POST /applications/{id}/decision` | admission function | 3.3 step 3 |
| `PUT /applications/{id}/setup` | applicant, community (own members) | 3.3 step 4, 9.5 |
| `POST /applications/{id}/did-challenge` · `POST /applications/{id}/did-proof` | applicant, community (own members) | 3.3 step 4, 3.2 |
| `POST /applications/{id}/conformance-tests` | applicant, community (own members) | 3.3 step 6, 4.1 |
| **Participants** | | |
| `GET /participants` · `GET /participants/{id}` | governing authority, issuer, participant (own), community (own members) | 3.5 |
| `PATCH /participants/{id}/contact` | participant, community (own members) | 3.5, 5.4 |
| `PUT /participants/{id}/connector` | participant, community (own members), not hosted | 11.1 |
| `POST /participants/{id}/did-challenge` (for a change of DID) | participant, community (own members) | 3.5, 3.2 |
| `POST /participants/{id}/change-requests` · `GET /change-requests` | participant, community (own members); issuer | 3.5, 10.4 |
| `DELETE /change-requests/{id}` | participant, community (own members), while pending | 3.5 |
| `POST /change-requests/{id}/decision` | issuer | 10.4 |
| `POST /participants/{id}/withdrawal` · `DELETE /participants/{id}/withdrawal` | participant, community (own members) | 3.6 |
| `POST /appointments/{id}/relinquishment` | participant | 3.6 |
| `POST /participants/{id}/conformance-tests` | participant, community (own members) | 4.2 |
| **Credentials** | | |
| `GET /credentials` · `GET /credentials/{id}` | participant (own), issuer (issued), governing authority | 10 |
| `GET /credentials?renewalDue=true` (credentials due for renewal, the earliest expiry first) | issuer | 10.4 |
| `POST /credentials/{id}/renewal` | issuer; admission function for credentials of the governing authority | 10.4, 4.2 |
| `POST /credentials/{id}/revocation` · `/suspension` · `/reinstatement` | issuer; admission function for credentials of the governing authority | 10.6, 1.2 |
| `GET /status-lists` | issuer, governing authority | 10.6 |
| **Measures** | | |
| `GET /measures` · `GET /measures/{id}` | governing authority, participant (own), community (own members) | 3.7 |
| `POST /participants/{id}/measures` | admission function (warning, suspension), steering function (exclusion) | 3.7, 2.2 |
| `POST /measures/{id}/statements` | participant, community (own members), governing authority | 3.7 |
| `POST /measures/{id}/appeal` | participant, community (own members) | 3.7 |
| `POST /measures/{id}/lift` · `POST /measures/{id}/close` | admission function | 3.7 |
| `POST /measures/{id}/decision` · `POST /measures/{id}/appeal/decision` | steering function | 3.7 |
| **Appointments and trust lists** | | |
| `GET /appointments` · `POST /appointments` | governing authority; steering function | 1.3, 9.2 |
| `POST /appointments/first-issuer` (once per data space, not called by the portal) | steering function | 1.2, 9.2 |
| `POST /appointments/{id}/review` · `POST /appointments/{id}/end` | steering function | 4.2, 11.4 |
| `GET /trusted-issuers/draft` | governing authority | 9.3 |
| `POST /trusted-issuers/external` · `DELETE /trusted-issuers/external/{id}` | steering function | 9.2, 10.1 |
| `POST /trusted-issuers/publication` | steering function | 9.3 |
| `POST /block-list` · `DELETE /block-list/{id}` | steering function | 7.3 |
| `GET /recognised-data-spaces` · `POST /recognised-data-spaces` | governing authority; steering function | 7.2, P20 |
| `PUT /recognised-data-spaces/{id}/prerequisites` · `POST …/activation` · `POST …/end` | steering function | 7.2 |
| `GET /reports/current` | governing authority | 5.3 |
| `GET /worklist` (what awaits a decision, with the earliest deadline) | governing authority | 3.3, 3.7, 4.2, 5.1 |
| **Delegation (only while P23 is enabled)** | | |
| `GET /delegations` · `POST /delegations` | participant (delegator or delegate), issuer | delegation module |
| `POST /delegations/{id}/revocation` | delegator | delegation module |
| `POST /delegations/{id}/decision` | issuer | delegation module |
| **Access authorization (only while P28 is enabled)** | | |
| `PUT /participants/{id}/access-mechanism` | provider; community platform for a member registered through it | access authorization module |
| `GET /access-requests` (`side=provider` or `consumer`, or `communityId`) | participant (provider or consumer), community (own members) | access authorization module |
| `GET /access-authorizations` (`side=provider`, `consumer` or `passer`, or `communityId`) | participant (provider, holder or the one that passed it on), community (own members), issuer (credential mechanism) | access authorization module |
| `POST /access-requests` | participant (consumer) | access authorization module |
| `POST /access-requests/{id}/decision` | provider; community platform for a member registered through it | access authorization module, 3.5 |
| `POST /access-authorizations/{id}/effect` (policy and registry mechanisms) | provider; community platform for a member registered through it | access authorization module |
| `POST /access-authorizations/{id}/withdrawal` | provider; community platform for a member registered through it; the participant that passed it on | access authorization module |
| `POST /access-authorizations/{id}/grants` | participant (holder) | access authorization module, Passing on |
| **Communities (3.4)** | | |
| `GET /communities/{id}/members` · `GET /communities/{id}/summary` · `GET /communities/{id}/interface` | community, governing authority | 3.4 |
| `POST /communities/{id}/members/{participantId}/departure` | community, governing authority | 3.4, 10.6 |
| `POST /communities/{id}/registrations` · `GET /communities/{id}/registrations/{rid}` | community platform (client credentials) | 3.4 |
| **Incidents** | | |
| `GET /incidents` · `POST /incidents` | participant (own), community (own members), governing authority (reads) | 5.1 |
| `POST /incidents/{id}/closure` | governing authority | 5.1 |

## Addresses for connectors and wallets

The hub also serves the following addresses, which the portal does not call. They are public, except
that a wallet proves its DID with a self-issued token.

| Method and path | Caller | PTF |
| --- | --- | --- |
| `GET /status-lists/{id}` (the signed list, the `url` of a `StatusList`) | verifiers | 10.6 |
| `GET /trusted-issuers/credential` (the published list signed by the governing authority) | connectors | 9.3 |
| `POST /dcp/credentials` · `GET /dcp/requests/{id}` · `GET /dcp/metadata` | wallets (Decentralized Claims Protocol) | 10.4 |

## Rules the hub enforces

The portal disables actions that the rules forbid, but the hub is the authority, and the mock
refuses the same requests with the same codes.

- **Onboarding (3.3).** An application becomes complete, and its decision deadline starts, once the
  email is confirmed and the accession agreement is accepted. The deadline counts working days.
  Substantial assurance requires a qualified signature or the representative's authority in the
  register (3.2). The applicant uploads the signed agreement as a PDF of at most 10 MB, and what it
  states counts only once the issuer has verified it and recorded so with the check
  (`substantialEvidence`: `qualifiedSignature` with the agreement, `registerAuthority` with the
  authorisation). An application that requires substantial assurance is not approved without it (409
  `assuranceEvidence`), and a participant holds the level that was verified. Accepting the agreement
  again returns its check to pending, and the check of the authorisation too if another person
  signed. Approval requires the issuer to have passed the first three checks, while a
  rejection is possible at any time and requires a reason. Set-up follows approval. A hosted
  applicant's DID is created by the hosting provider, while an applicant with its own
  infrastructure signs a challenge. Once the hosting provider is engaged or control of the DID is
  proven, the issuer service issues the MembershipCredential with no further step by the applicant
  or the issuer (10.4). It refuses to issue without a recorded admission decision (11.2). The
  participant is listed in the directory only after the conformance test passes. A DID belongs to one
  participant (9.1, 409 `didTaken`) and may not be on the block list (7.3, 409 `blocked`), and an organisation that left may use its DID again. An application stays in the stage `issuance` while the credential
  cannot be issued, and the hub repeats the attempt. If the hosted connector or the conformance test
  is unavailable, the hub answers 503 and the applicant can try again.
- **Community registrations (3.4).** The community confirms the existence, authorisation and
  agreement checks. For a natural person, confirmation of an email address replaces the email-domain
  check (3.2). The member's acceptance of the accession agreement must be explicit, so a registration
  without `agreement.acceptanceRecord`, the platform's record of that acceptance, is refused (422), as
  is one that accepts another version than the one in force (409). For an applicant that requires
  substantial assurance, the community states with the confirmed check which evidence it verified
  (`substantialEvidence`, 422 `assurance` otherwise).
  The issuer repeats the checks that the profile names (P26) and any that the appointment adds, and the admission
  function decides as for any application. The registration states the set-up, so the credential is
  issued once the application is approved. If the issuer repeats the check of DID control, the
  platform requests the challenge and submits the proof signed by the member. The MembershipCredential carries the community's DID in
  `memberOf`. A departure reported by the community revokes the member's credential. The community
  acts for its members after their admission as well: it reports changes and incidents, submits
  statements and appeals and gives notice of a withdrawal. It keeps this role for as long as it has
  members, while registering new ones requires an appointment in effect.
- **Credentials (10).** A credential is never modified. A change of registered data issues a new
  MembershipCredential and revokes the previous one, and a renewal issues a new credential that
  replaces the old one. An issuer manages only the credentials it issued, within the credential types
  of its appointment. An issuer never issues its own MembershipCredential (1.2), which then comes from
  the governing authority, whose credentials the admission function manages.
- **Issuers (1.2, 9.2, 9.3).** The role `issuer` is held only by the operator of an organisation whose
  appointment is in effect: active and not past its end. An appointment may cover only the members of
  the issuer's own organisation (`scope.membersOnly`), in which case the issuer records no check,
  decides on no request and issues no credential for anybody else (403 `outOfScope`). As no issuer
  can check the first one, the steering function appoints it with
  `POST /appointments/first-issuer`, which records the checks it performed and issues the
  membership from the governing authority. The hub refuses the request once an issuer has been
  appointed (409 `issuerAppointed`).
- **Renewal (10.4, 4.2).** The issuer renews a credential before it expires; the participant takes
  no step. A credential is due when it is valid, not replaced and expires within 30 days, a window
  the hub chooses because the framework sets none. Delegation and access authorization credentials
  are never renewed: they end with the period their grantor approved. Renewal requires an active
  holder, verifies again that the organisation exists and that its registered data is unchanged, and
  repeats the conformance test of the holder's connector. If either fails, the hub keeps the current
  credential and answers 409. While no register is connected, the issuer consults the register itself
  and states so with the request (`registerConsulted`, 422 `registerNotConsulted` otherwise).
- **Changes of registered data (3.5).** A participant has at most one change request pending. Until
  the issuer decides, the participant may withdraw it, which deletes it. A pending request is never
  edited: the portal corrects it by withdrawing it and submitting a new one. A change of DID carries the
  challenge of `POST /participants/{id}/did-challenge`, signed with a key of the new DID (`didProof`,
  422 otherwise). The new DID must also resolve when
  the issuer approves it (409 `didUnresolved`), and the delegations and access authorizations that
  name the old one are revoked.
- **Measures (3.7).** A warning gives at least the remedy period. A suspension suspends all
  credentials of the participant and revokes the delegations and access authorizations granted by
  or to it. An exclusion opens
  a hearing, and the steering function decides only after the participant's statement or once the
  remedy period has passed since the notice to it (`notifiedAt`) without one. An exclusion revokes all credentials and removes the
  participant from the directory. Appeals are possible within the appeal period, and an upheld appeal
  against an exclusion readmits the participant with a new credential, because revocation is
  permanent.
- **Notices.** The hub informs the contact person by email of the decision on an application or a
  change, of every measure and its outcome, of an access request, of its decision once it has taken
  effect and of an authorization passed on. For a member registered through a community, the
  community is informed of measures too and receives the access requests. A notice that cannot be
  sent does not undo the decision.
- **Withdrawal (3.6).** It takes effect at the earliest after the withdrawal notice, then revokes the
  credentials, the delegations and the access authorizations, and removes the participant from the
  directory.
- **Delegation (delegation module, P23).** The delegator signs its request as a compact JWS with a key
  of its DID document. The payload carries the delegator's DID in `iss` and the fields of
  `NewDelegation` except `signature`, with the values of the request. The hub refuses any other
  signature (422 `signature`). Approval requires a valid membership of both sides and a period that has
  not ended yet. A delegation ends with its credential and with the membership of either side.
- **Access authorization (access authorization module, P28).** A consumer requests access to named
  offerings of one provider (`data.offerings`) or to all its offerings available on request
  (`data.allOfferings`), states the intended purpose and the end of the period, at most
  `authorizationValidity` ahead. A request for a member registered through a community is decided in
  the community platform (`decidedIn: "communityPlatform"`), which sends the decision on the member's
  instruction; every other request is decided by the provider. An approval grants the requested or a
  narrower scope and a period that ends no later than the requested one, may state the purpose of use
  and may allow the consumer to pass the authorization on (`mayPassOn`). A rejection should carry a
  reason. Both parties must hold a valid membership. A consumer has at most one undecided request per
  provider (409).
- **Mechanisms (access authorization module, P28).** A provider states one of the mechanisms the
  profile permits for all its offerings available on request (`Participant.accessMechanism`), and its
  approvals are refused until it has (409), unless the profile permits only one. Under `credential`
  the issuer issues the AccessAuthorizationCredential with no further step, the authorization is in
  force at once, and its `id` is that of the credential. Under `policy` and `registry` it is created
  as `pendingEffect`, and the provider's policy management or registry, or its community platform,
  reports `POST …/effect` once the offers are published or the entry is recorded. Its period starts
  then. Until then the consumer sees its request as pending and the authorization not at all.
- **Passing on (access authorization module, P28).** Where the profile and the approval allow it, the
  holder of an authorization in force admits another active participant with a grant. The hub checks
  that the grant stays within the offerings, the period and the purpose of the original and that the
  admitted participant holds a valid membership. The grant becomes an authorization of its own under
  the same mechanism, with `passedOnBy` and `passedOnFrom`, and takes effect like any other. It cannot
  be passed on again (409).
- **End of an authorization (access authorization module, 10.6).** The provider's side may withdraw
  any authorization, and the participant that passed one on may withdraw that one. Under `credential`
  the issuer revokes the credential, and revoking the credential ends the authorization. An
  authorization is revoked when the membership of its provider or holder is suspended or revoked, and
  every authorization passed on ends with its original.
- **Trust lists (7, 9.3).** Appointments and recognitions change the draft, which takes effect when
  the steering function publishes a new version. External issuers are recognised for attribute
  credentials only, never for the credentials of the core and its modules. Entries whose
  period has ended are left out of the draft. The block list takes
  members of recognised data spaces and organisations that have left, not current participants. A recognition takes effect after equivalent checks,
  standard versions, DID methods and a conformance test with a member have been confirmed.
- **Catalogue (11.1, 12.1).** The hub serves what the catalogue service collected from the
  connectors, the most recently modified offerings first, and only where the profile operates one (P27, `catalogue.enabled`, 404 otherwise).
  Visitors who are not signed in get 401 unless the profile permits a public listing (P27,
  `catalogue.visibleToVisitors`). An offering open to all
  participants is listed for every caller allowed to search. A restricted offering is listed only for
  the participants its visibility policy (the EDC access policy) admits and for its provider. The
  offerings of a provider that is not an active participant are left out. The hub states each policy
  as conditions in words, so the portal does not interpret ODRL. Each contract offer lists the
  conditions the provider's connector checks and, separately, the standard usage terms (12.3), which
  bind the consumer as contract terms and which no connector evaluates. An offer whose contract policy
  contains the `authorization` constraint is marked `onRequest`. An offering's `image` comes from the dataset's `foaf:depiction`:
  the catalogue service fetches it when it crawls and the hub serves that copy, so a viewer's browser
  never contacts the provider's host. An offering's `bbox` is the extent of its `dct:spatial`.
- **Catalogue search by place.** `GET /catalogue` takes `point=lon,lat` for the offerings whose area
  contains the point, or `bbox=west,south,east,north` with `relation=intersects` (overlaps, the
  default) or `relation=within` (lies inside), in degrees of WGS 84. The hub checks the values (422
  otherwise) and passes the area to the catalogue service as a WKT `POINT` or `POLYGON` in a
  `geo:intersects` or `geo:within` criterion on `dct:spatial`, the query the connector dashboard sends.
  An offering that states no area matches no place.
- **Profile.** Identifier types follow P7, natural persons P25, community registration P26, delegation
  P23, DID methods P24, the catalogue service P27 and access authorization P28. Appointments require the assurance level P6
  sets for the role.

## Points the specification leaves open

- The access authorization module limits requests to offerings available on request. The hub can
  check that only once it serves the catalogue. Until then it accepts any offering, and the provider
  decides.
- The specification does not say what happens to grants when a participant's DID changes. They name the
  old DID, so the hub revokes them, and they have to be granted again.
- The credential schemas allow one `credentialStatus` entry, with the purpose revocation or
  suspension. A MembershipCredential must be both revocable (3.6, 3.7) and suspendable (3.7), so the
  contract gives every credential one entry of each purpose, as VC Data Model 2.0 permits.
- A farmer's number in a register of agricultural holdings (P7) can only be a `nationalRegister`
  identifier, which does not say which register. The contract keeps the register's name in
  `LegalIdentifier.register`, which is not a credential claim.
- The specification does not say how an applicant follows its application before admission. The
  hub creates the applicant's account when the email address is confirmed.
- `delivery` records whether the wallet has received an issued credential, because issuance and
  delivery to the wallet are separate steps of the issuer service.
- The module does not say what happens to authorizations in force when a provider changes its
  mechanism. The hub refuses the change while any is in force or about to take effect (409).
- The module speaks of a requested period without saying whether its start can be chosen. The
  contract states its end only, and the period starts when the authorization takes effect.
- The module does not say how the service learns that an approval has taken effect under the policy
  and registry mechanisms. The contract lets the provider's side report it (`POST …/effect`).
- The framework sets no renewal window. The hub treats a credential as due 30 days before it
  expires.
- The values of Annex B are not set. The profile returns them with `provisional: true`, and the
  mock uses placeholder values.
