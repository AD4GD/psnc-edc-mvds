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
- Lists that can grow take `offset`, `limit` and `q` and return `{ items, total }`.
- Errors return `{ "code": "...", "message": "..." }` with status 401 (not signed in), 403 (wrong
  role or function), 404, 409 (wrong state, such as a stage or a pending request) or 422 (invalid
  input). The portal shows `message` to the user, so it is written in plain English.
- Timestamps are ISO 8601, countries ISO 3166-1 alpha-2.

## Endpoints

| Method and path | Caller | PTF |
| --- | --- | --- |
| **Public** | | |
| `GET /profile` | anyone | 14.1, Annex B |
| `GET /accession-agreement` | anyone | 8.1 |
| `GET /operators` | anyone | 11.2 |
| `GET /directory` · `GET /directory/{participantId}` | anyone, recognised data spaces | 11.1, 7.4 |
| `GET /trusted-issuers` (published list with the block list) | anyone | 9.3, 7.3 |
| `POST /applications` | anyone | 3.1, 3.3 step 1 |
| `POST /applications/email-confirmations` | anyone (link in the email) | 3.2 |
| `GET /session` | signed in | |
| **Applications** | | |
| `GET /applications` · `GET /applications/{id}` | applicant (own), issuer, governing authority, community (own members) | 3.3 |
| `POST /applications/{id}/agreement` | applicant | 8.1, 3.2 |
| `PUT /applications/{id}/checks/{checkId}` | issuer | 3.2, 3.4 |
| `POST /registry-lookups` | issuer | 3.2 |
| `POST /applications/{id}/decision` | admission function | 3.3 step 3 |
| `PUT /applications/{id}/setup` | applicant | 3.3 step 4, 9.5 |
| `POST /applications/{id}/did-challenge` · `POST /applications/{id}/did-proof` | applicant | 3.3 step 4, 3.2 |
| `POST /applications/{id}/credential` | issuer | 3.3 step 5, 10.4, 11.2 |
| `POST /applications/{id}/conformance-tests` | applicant, community (own members) | 3.3 step 6, 4.1 |
| **Participants** | | |
| `GET /participants` · `GET /participants/{id}` | governing authority, issuer, participant (own), community (own members) | 3.5 |
| `PATCH /participants/{id}/contact` | participant | 3.5, 5.4 |
| `PUT /participants/{id}/connector` | participant (not hosted) | 11.1 |
| `POST /participants/{id}/change-requests` · `GET /change-requests` | participant; issuer | 3.5, 10.4 |
| `DELETE /change-requests/{id}` | participant (while pending) | 3.5 |
| `POST /change-requests/{id}/decision` | issuer | 10.4 |
| `POST /participants/{id}/withdrawal` · `DELETE /participants/{id}/withdrawal` | participant | 3.6 |
| `POST /appointments/{id}/relinquishment` | participant | 3.6 |
| `POST /participants/{id}/conformance-tests` | participant | 4.2 |
| **Credentials** | | |
| `GET /credentials` · `GET /credentials/{id}` | participant (own), issuer (issued), governing authority | 10 |
| `POST /credentials/{id}/renewal` | participant | 10.4 |
| `GET /renewal-requests` · `POST /renewal-requests/{id}/decision` | issuer | 10.4 |
| `POST /credentials/{id}/revocation` · `/suspension` · `/reinstatement` | issuer | 10.6 |
| `GET /status-lists` | issuer, governing authority | 10.6 |
| **Measures** | | |
| `GET /measures` · `GET /measures/{id}` | governing authority, participant (own) | 3.7 |
| `POST /participants/{id}/measures` | admission function (warning, suspension), steering function (exclusion) | 3.7, 2.2 |
| `POST /measures/{id}/statements` | participant, governing authority | 3.7 |
| `POST /measures/{id}/appeal` | participant | 3.7 |
| `POST /measures/{id}/lift` · `POST /measures/{id}/close` | admission function | 3.7 |
| `POST /measures/{id}/decision` · `POST /measures/{id}/appeal/decision` | steering function | 3.7 |
| **Appointments and trust lists** | | |
| `GET /appointments` · `POST /appointments` | governing authority; steering function | 1.3, 9.2 |
| `POST /appointments/{id}/review` · `POST /appointments/{id}/end` | steering function | 4.2, 11.4 |
| `GET /trusted-issuers/draft` | governing authority | 9.3 |
| `POST /trusted-issuers/external` · `DELETE /trusted-issuers/external/{id}` | steering function | 9.2, 10.1 |
| `POST /trusted-issuers/publication` | steering function | 9.3 |
| `POST /block-list` · `DELETE /block-list/{id}` | steering function | 7.3 |
| `GET /recognised-data-spaces` · `POST /recognised-data-spaces` | governing authority; steering function | 7.2, P20 |
| `PUT /recognised-data-spaces/{id}/prerequisites` · `POST …/activation` · `POST …/end` | steering function | 7.2 |
| `GET /reports/current` | governing authority | 5.3 |
| **Delegation (only while P23 is enabled)** | | |
| `GET /delegations` · `POST /delegations` | participant (delegator or delegate), issuer | delegation module |
| `POST /delegations/{id}/revocation` | delegator | delegation module |
| `POST /delegations/{id}/decision` | issuer | delegation module |
| **Communities (3.4)** | | |
| `GET /communities/{id}/members` · `GET /communities/{id}/interface` | community | 3.4 |
| `POST /communities/{id}/members/{participantId}/departure` | community | 3.4, 10.6 |
| `POST /communities/{id}/registrations` · `GET /communities/{id}/registrations/{rid}` | community platform (client credentials) | 3.4 |
| **Incidents** | | |
| `GET /incidents` · `POST /incidents` | participant (own), governing authority | 5.1 |
| `POST /incidents/{id}/closure` | governing authority | 5.1 |

## Rules the hub enforces

The portal disables actions that the rules forbid, but the hub is the authority, and the mock
refuses the same requests with the same codes.

- **Onboarding (3.3).** An application becomes complete, and its decision deadline starts, once the
  email is confirmed and the accession agreement is accepted. The deadline counts working days.
  Substantial assurance requires a qualified signature or the representative's authority in the
  register (3.2). Approval requires the issuer to have passed the first three checks, while a
  rejection is possible at any time and requires a reason. Set-up follows approval. A hosted
  applicant's DID is created by the hosting provider, while an applicant with its own
  infrastructure signs a challenge. The issuer service refuses to issue without a recorded admission
  decision (11.2). The participant is listed in the directory only after the conformance test passes.
- **Community registrations (3.4).** The community confirms the existence, authorisation and
  agreement checks. The issuer repeats the checks its appointment names (P26) and the admission
  function decides as for any application. The MembershipCredential carries the community's DID in
  `memberOf`. A departure reported by the community revokes the member's credential.
- **Credentials (10).** A credential is never modified. A change of registered data issues a new
  MembershipCredential and revokes the previous one, and a renewal issues a new credential that
  replaces the old one. An issuer manages only the credentials it issued, within the credential types
  of its appointment. An issuer never issues its own MembershipCredential (1.2), which then comes from
  the governing authority.
- **Changes of registered data (3.5).** A participant has at most one change request pending. Until
  the issuer decides, the participant may withdraw it, which deletes it. A pending request is never
  edited: the portal corrects it by withdrawing it and submitting a new one.
- **Measures (3.7).** A warning gives at least the remedy period. A suspension suspends all
  credentials of the participant and revokes the delegations granted by or to it. An exclusion opens
  a hearing, and the steering function decides only after the participant's statement or once the
  remedy period has passed without one. An exclusion revokes all credentials and removes the
  participant from the directory. Appeals are possible within the appeal period, and an upheld appeal
  against an exclusion readmits the participant with a new credential, because revocation is
  permanent.
- **Withdrawal (3.6).** It takes effect at the earliest after the withdrawal notice, then revokes the
  credentials and removes the participant from the directory.
- **Trust lists (7, 9.3).** Appointments and recognitions change the draft, which takes effect when
  the steering function publishes a new version. External issuers are recognised for attribute
  credentials only, never for MembershipCredential or DelegationCredential. The block list takes
  members of recognised data spaces only. A recognition takes effect after equivalent checks,
  standard versions, DID methods and a conformance test with a member have been confirmed.
- **Profile.** Identifier types follow P7, natural persons P25, community registration P26, delegation
  P23 and DID methods P24. Appointments require the assurance level P6 sets for the role.

## Points the specification leaves open

- The credential schemas allow one `credentialStatus` entry, with the purpose revocation or
  suspension. A MembershipCredential must be both revocable (3.6, 3.7) and suspendable (3.7), so the
  contract gives every credential one entry of each purpose, as VC Data Model 2.0 permits.
- A farmer's number in a register of agricultural holdings (P7) can only be a `nationalRegister`
  identifier, which does not say which register. The contract keeps the register's name in
  `LegalIdentifier.register`, which is not a credential claim.
- The specification does not say how an applicant follows its application before admission. The
  hub creates the applicant's account when the email address is confirmed.
- Issuance in version 1 is a manual step of the issuer in the portal (Annex A, item 6). `delivery`
  records whether the wallet has received the credential.
- The values of Annex B are not set. The profile returns them with `provisional: true`, and the
  mock uses placeholder values.
