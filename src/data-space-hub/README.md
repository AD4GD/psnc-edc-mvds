# Data Space Hub

## How to run
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app --reload --port 8300

## Generate migration file (requires db connection)
alembic revision --autogenerate -m "<Msg>"

## Delete all data from the DB
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
GRANT ALL ON SCHEMA public TO postgres;
GRANT ALL ON SCHEMA public TO public;

## Deleting a Federated Catalog entry

`POST /api/v1/fc/targets/delete` (admin) takes `{"participant_id": "<did>"}`. It removes the
target node from the catalog and then sets `visible_in_catalog = false` on the connector
carrying that DID. The connector row, its participant, its Keycloak user and its credentials
are all kept - "delete" here means the connector leaves the catalog, not the Data Space.
Offboarding is a separate action (`DELETE /api/v1/participants/{id}` or the virtual-connector
offboard route).

- The DID goes in the body, not the path, for the reason in
  `src/federated-catalog/extensions/catalog-node-management-api/README.md`.
- Catalog first, then the DB: the reverse order can leave the crawler visiting a connector
  the hub already reports as hidden.
- A `%3A` in the node id is matched against a literal `:` in the stored DID, so entries
  seeded outside the hub still find their connector.
- Entries with no matching connector are dropped from the catalog alone; `404` only when
  neither the catalog nor the DB knows the DID.

## Onboarding mode

`ONBOARDING_MODE` picks how participants come in; the default is `default`.

| | `default` | `ishare` |
| --- | --- | --- |
| participant | must be onboarded here first | created on first use for any signed-in user (the Participants Registry has already vetted them) |
| `/auth/me` | `is_external` is false without a participant record | `is_external` is true; `onboarding_mode` tells the portal which flow to show |
| `.../virtual-connector-registration/ishare-identity` | 404, and `register` rejects the `ishare` block | available |
| push to the Federated Catalog | yes, unless `FEDERATED_CATALOG_PUSH_TARGETS=false` | no, unless `FEDERATED_CATALOG_PUSH_TARGETS=true` |

## Federated Catalog credentials

On startup, and on `POST /api/v1/fc/credentials` (admin; `?force=true` re-issues everything), the hub
issues the Federated Catalog the credential types it does not hold yet. The set is configuration
(`FEDERATED_CATALOG_CREDENTIAL_TYPES`): an iSHARE dataspace issues only `FederatedCatalogCredential`,
a DSH one also `MembershipCredential`. With the catalog credential connectors list every offer to the
catalog, whatever its access policy (`src/edc-connector/extensions/psnc-policy-engine/README.md`,
"Federated Catalog listing").

```bash
# admin token of the hub
curl -X POST "$HUB_URL/api/v1/fc/credentials" -H "Authorization: Bearer $ADMIN_TOKEN"
```

- The portal's admin sees the catalog's credentials under Federated Catalog, Credentials
  (`GET /api/v1/fc/credentials/state`): validity, expiry and revocation, like a connector's. "Issue missing" replaces the
  ones that are missing, expired or revoked, "Renew all" every one (`POST /api/v1/fc/credentials/order`). On iSHARE the
  screen also has the `TrustedParticipantCredential`, which carries the catalog's role and is ordered from its issuer.
- The startup issuance and the daily renewal leave a revoked credential alone, so a revocation holds until the admin
  issues a new one.
- The catalog credential is typed only `FederatedCatalogCredential`. A second `MembershipCredential`
  type in the same credential would let the catalog satisfy membership policies: EDC accepts an
  issuer trusted for any one of a credential's types.
- Connectors ask for it through a `default` DCP scope of their own
  (`edc.iam.dcp.scopes.federatedcatalog`), so no policy constraint has to be added anywhere.
- Participants cannot obtain it: `/verifiable-credentials/request` accepts the two participant
  types only, the bootstrap `/issue` issues those two, and the generator refuses it unless the
  caller explicitly allows it.
- The claims are the membership claims (`membershipType`, `name`, `since`), so a policy that reads
  them keeps working when it is pointed at the catalog credential's type.

## Credentials of the data space

One hub serves one data space, so its description is the data space's only one: the credentials (type, issuer, holder,
schema), the data space's id in credentials and the role of its catalog. The hub decides by it what a connector's
credentials screen shows and what can be ordered.

- The admin edits it in the portal under Data space (`PUT` and `DELETE /api/v1/dataspace/credentials`, admin token). It is
  kept in table `dataspace_description`; until then the default of the onboarding profile (`ONBOARDING_MODE`,
  `default_description()` in `api/core/dataspace_credentials.py`) applies.
- Everyone reads it at `GET /api/v1/dataspace/credentials` (public). Connectors and catalogs import `trustedIssuers`,
  `dataspaceId` and `catalogRole` from there ([dataspace-trust](../shared-extensions/dataspace-trust/README.md)); a change
  reaches a connector only when one of its users imports it again.
- The Federated Catalog gets it when the admin presses "Apply to the catalog" on the portal's Federated Catalog screen,
  which shows first what would change (`GET` and `PUT /api/v1/fc/dataspace`, admin token). The hub writes it with
  `FEDERATED_CATALOG_API_KEY`; what the catalog's own configuration trusts stays trusted.
- `GET /api/v1/schemas/<type>` (public) is the JSON Schema of a credential the hub issues; the description names it, and
  providers build policies from its claims.
- A credential of another issuer is ordered from it by the connector's Identity Hub, `schemaUrl` being its id in the
  issuer's metadata. A new type the hub issues itself also needs its claims in `connector_credentials_service.py`.

`region` is an ISO 3166-1 alpha-2 code or `EU`, `purpose` a W3C DPV IRI. Policies compare them literally. Credentials
issued earlier with `eu` or `research` keep those values, also when renewed, until the holder requests a new one.
A new hub credential replaces the hub's older ones of that type in the Identity Hub (removed there, not revoked): policies
read the claims of every credential presented, so an old value next to the new one would fail an `eq` constraint.

## Credential revocation

Every credential the hub issues carries a `credentialStatus` entry (`BitstringStatusListEntry`, purpose
`revocation`) pointing at one public status list, `GET /api/v1/status-lists/revocation`: a JWT-VC
(`BitstringStatusListCredential`, VC 1.1 `vc` claim) signed with the issuer key. The bit of a credential is
its `status_index` in table `credential_status_entry`. Connectors and Identity Hubs check it through the
`jwt-revocation` extension and cache the list (`edc.iam.credential.revocation.cache.validity`, 15 min by
default), so a revocation takes effect within that time.

- Revoke (admin token): `POST /api/v1/verifiable-credentials/revoke` with `{"credential_ids": [...]}` (the
  `id` inside the VC) or `{"holder_did": "did:web:..."}` (everything issued to that DID, e.g. the Federated
  Catalog's credential).
- Inspect (admin token): `GET /api/v1/verifiable-credentials/status[?holder_did=...]`.
- Deleting a participant, self-offboarding and leaving the virtual connector revoke that participant's
  credentials before their records are removed.
- Credentials issued before this existed have no status entry and cannot be revoked; re-issue them.

## Credential renewal

Every `VC_RENEWAL_INTERVAL_HOURS` (24) the hub re-issues its credentials that expire within
`VC_RENEW_BEFORE_DAYS` (30) for the holders whose Identity Hub it manages: the Federated Catalog and the
virtual connector's tenants (`VIRTUAL_CONNECTOR_CREDENTIAL_TYPES`, default all hub types; `[]` on SAGE, where
the iSHARE issuer covers membership). A renewed tenant `DataProcessorCredential` keeps the region/purpose the
user declared. External connectors request new credentials themselves; the portal shows each expiry date.

## Virtual connector key naming
Two different identifiers, do not merge them (`api/services/clients/virtual_connector_service.py`):

| | value | used for |
|---|---|---|
| `key_id` | `<did>#key-1` | IH `keyId`: published verification-method id + token `kid` |
| `public_key_alias` | `<participant_context_id>#key-1` | vault secret name (public key) |
| `private_key_alias` | `<participant_context_id>#key-1-private` | vault secret name (private key) |

- Vault names use the last DID segment only. The full DID is url-encoded twice in the
  vault path and the vault rejects the resulting name once the DID contains a real
  hostname. The segment is the login, so it is unique per participant.
- `keyId` must stay the full DID. The IH publishes it verbatim in the DID document and
  signs tokens with it as `kid`; EDC's `DidPublicKeyResolver` only accepts a `kid`
  shaped like `did:<method>:<id>[#fragment]`. Shortening it breaks contract negotiation
  (onboarding still succeeds), and it is never a vault name - the public key is sent to
  the IH inline as PEM.
- `edc.transfer.proxy.token.{verifier.publickey,signer.privatekey}.alias` in the
  participant-context config are vault names, so they use the short form.
- Participants registered before 2026-08-10 have keys at the old `<did>#key-1` names.
  They keep working, but offboard no longer deletes them - re-register to clean up.

## Virtual connector iSHARE identity

A managed participant context can act as its own iSHARE party instead of inheriting the
virtual connector's. iSHARE certificates are issued to a legal entity, so the participant
supplies the material through the portal - a PKCS#12 bundle, or a PEM chain plus key. The
party id is not asked for: it is the certificate's subject `serialNumber`, which is the copy
the registry verifies anyway, or the `organizationIdentifier` that eIDAS-style certificates
carry instead. A `client_id` in the request is checked against the `serialNumber`, overrides
the `organizationIdentifier` (the registry may spell the id differently), and is required for
a certificate that carries neither.

| route | effect |
|---|---|
| `POST /api/v1/participants/me/virtual-connector-registration` | optional `ishare` block, set at registration |
| `PUT  .../virtual-connector-registration/ishare-identity` | set it later, or rotate an expiring certificate |
| `DELETE .../virtual-connector-registration/ishare-identity` | drop it; the context falls back to the host party |

- The key and certificate go into the virtual connector's vault as
  `ishare-key-<participant_context_id>` / `ishare-cert-<participant_context_id>`, and the
  party id into the participant context config as `ishare.client.id`. The hub's own database
  holds none of it, so nothing here can go stale against an out-of-band rotation: the portal
  card reads the certificate back from the vault, which is one cheap call and carries the
  party id in its subject `serialNumber`. Only a certificate without one costs a management
  token and a config `GET`.
- `api/core/ishare_material.py` validates before anything is written: RSA >= 2048, the key
  belongs to the leaf certificate, and the certificate is currently valid. It also resolves
  the party id from the subject `serialNumber` - the Participant Registry compares the two
  itself and answers an unexplained `invalid_client` when they disagree.
- The key is re-encoded as PKCS#8: the connector parses it with `PKCS8EncodedKeySpec`, so a
  PKCS#1 (`BEGIN RSA PRIVATE KEY`) upload would load as a key and then fail to sign.
- The chain is stored leaf-first, reordering the upload if needed - that is the `x5c` order.

## API v2

API v2 implements version 0.2 of the PCSS Trust Framework (PTF, `ptf/spec`) and serves the Data
Space Portal, whose `src/data-space-portal/API.md` defines the contract. It is a separate FastAPI application,
mounted at `/api/v2` by `api/main.py` with its own error handlers, while API v1 remains unchanged
beside it. The OpenAPI description is published at `/api/v2/docs`.

### Conventions

Errors are returned as `{"code": "...", "message": "..."}` with the status 401, 403, 404, 409 or
422. The message is a complete English sentence intended for display in the portal, and it cites
the PTF rule it applies in parentheses, for example "(3.3)". Lists accept `offset` and `limit`
(default 25, at most 100) and return `{"items": [...], "total": n}`. Values outside that range are
clamped rather than refused, as in the portal's mock. Field names are written in camelCase,
optional fields are omitted when they have no value, and timestamps are given in UTC with
milliseconds.

### Sign-in and roles

Requests are signed in with a bearer token of the data space realm, which the hub introspects at
Keycloak. `GET /api/v2/session` returns the user together with the roles, functions and identifiers
taken from the token. The realm roles and the user attributes are created by
`deployment/scripts/keycloak/configure_dataspace.py`:

| Keycloak | Session |
| --- | --- |
| realm roles `applicant`, `participant`, `community`, `issuer` | the role of the same name |
| realm role `governing-authority` | role `governingAuthority` |
| realm roles `steering-function`, `admission-function`, `technical-function` | function `steering`, `admission` or `technical`; each of these roles includes `governing-authority` |
| user attributes `application_id`, `participant_id`, `community_id`, `issuer_id` | `applicationId`, `participantId`, `communityId`, `issuerId` |

Three roles follow from the hub's records rather than from the token alone. A user whose `participant_id`
names an activated participant holds the role `participant` instead of `applicant`. The role
`community` is held while the participant has an appointment to register members (3.4) or members who
have not left, and the profile enables community registration (P26). A user of that participant then
holds it without a role in Keycloak, and registering new members always requires the appointment. The
role `issuer` is held only while the organisation named in `issuer_id` has an appointment as issuer in
effect.

Decisions of the governing authority and of the issuer are recorded with the user who took them,
either in the record itself or in the table `ptf_audit_event`, which covers appointments, trust lists,
recognitions and the status of credentials. The table has no endpoint yet.

The platform of a community signs in with client credentials. When a community is appointed, the
operator creates a confidential client named `community-<name>`, as shown by
`GET /communities/{id}/interface`, with the realm role `community`, the claim `community_id` set to
the participant's id, and the hub in the token's audience.

The attributes are declared in the realm's user profile, because Keycloak 26 discards undeclared
attributes, and they reach the token through mappers on the portal client and the CLI client. Both
clients also add the hub to the token's audience, without which Keycloak 26 refuses the
introspection.

### Profile

The profile of the data space (core 14 with the parameters P1 to P28 and the values of Annex B)
and the accession agreement are configuration, served by `GET /api/v2/profile` and
`GET /api/v2/accession-agreement`. The hub reads `profile.json` and `accession-agreement.json` from
the directory named in `PTF_PROFILE_DIR`. Without it, the bundled CEADS profile in
`api/v2/profiles/ceads` is used, which follows `ptf/spec/profiles/ceads.md`. Values that have not
yet been agreed carry `"provisional": true`. Both files are validated at start-up, so that an
invalid profile stops the hub instead of failing at the first request. The validation also refuses
a use case (P22) that relies on access authorization or delegation while the profile does not
enable the module (P28, P23).

Since PTF 0.2, each use case is mapped to the cases of core "Supported use cases" along the
dimensions `whoMayObtain` (`members`, `attribute`, `onRequest`), `onWhoseBehalf` (`ownRights`,
`rightsHolder`, `delegated`, optional) and `howDataMoves` (`delivery`, `service`, `computation`,
`subscription`). The CEADS profile maps its interaction profiles IP-01 to IP-06 in this way.
For access authorization (P28), the profile states the mechanisms that providers may use (`policy`,
`registry`, `credential`), whether an authorization may be passed on, the access request service and
the issuers of the AccessAuthorizationCredential. The validation requires at least one mechanism,
and an issuer where the credential mechanism is permitted.

| Setting | Default | Meaning |
| --- | --- | --- |
| `PTF_PROFILE_DIR` | the bundled CEADS profile | directory of `profile.json` and `accession-agreement.json` |
| `PTF_EMAIL_CONFIRMATION_HOURS` | 168 | validity of the link that confirms an applicant's email address |
| `PTF_GOVERNING_AUTHORITY_DID` | `<ISSUER_DID>:governance` | DID that signs the trusted issuer list. The hub serves the document of the default DID at `/governance/did.json`; the document of any other DID has to be published separately |
| `PTF_GOVERNING_AUTHORITY_NAME` | "CEADS governing authority" with the bundled profile | name of the governing authority in credentials and lists |
| `PTF_GOVERNING_AUTHORITY_KEY_NAME` | `<key of the hub>-governance` | the authority's key in Vault's transit engine, created at start-up if it is missing |
| `PTF_CONFORMANCE_PARTICIPANT_CONTEXT` | none | tenant of the hosted connector that acts as the test participant, see "Conformance test" |
| `PTF_CONFORMANCE_USERNAME`, `PTF_CONFORMANCE_PASSWORD` | none | account that acts for the tenants in the test, see "Conformance test" |
| `PTF_RETRY_MINUTES` | 5 | interval of the recurring work, see "Recurring work". With 0 it does not run, and withdrawals do not take effect |
| `PTF_ALLOW_INSECURE_ENDPOINTS` | false | permits HTTP and private addresses for participants' DIDs and endpoints, for local development only |

### First issuer

Every participant is checked by an issuer, and every issuer is a participant. A new data space
therefore starts with one request of the steering function,
`POST /appointments/first-issuer`. The request states the organisation, the acceptance of the
accession agreement, the evidence of the existence, authorisation and agreement checks that the
steering function performed, and the scope and end of the appointment. The hub records them as an
approved application, creates the participant with the DID `ISSUER_DID`, appoints it, issues its
MembershipCredential from the governing authority (1.2) and sends the contact person an account:

```json
{
  "organisation": {
    "entityType": "legalEntity",
    "legalName": "Example Issuer",
    "legalIdentifier": { "type": "vat", "value": "PL0000000000" },
    "country": "PL",
    "contact": { "name": "Jan Kowalski", "email": "jan.kowalski@issuer.example" },
    "publicAdministration": false
  },
  "agreement": { "version": "0.2-draft", "signedAt": "2026-12-01T10:00:00Z", "signedBy": "Jan Kowalski" },
  "checks": [
    { "id": "existence", "evidence": "Entry in the business register.", "checkedAt": "2026-12-01T10:00:00Z" },
    { "id": "authorisation", "evidence": "Listed as a member of the board.", "checkedAt": "2026-12-01T10:00:00Z", "substantialEvidence": "registerAuthority" },
    { "id": "agreement", "evidence": "Signed copy on file.", "checkedAt": "2026-12-01T10:00:00Z" }
  ],
  "scope": { "credentialTypes": ["MembershipCredential"], "population": "All participants" },
  "validUntil": "2029-12-01T00:00:00Z",
  "baselineVerified": true,
  "roleRequirementsVerified": true
}
```

The response contains `participantId`. The operator of the issuer service receives the realm role
`issuer` and this value as the attribute `issuer_id`. If the issuer runs a connector, its endpoints
are stated in `connector`, and the issuer is listed in the directory once its conformance test has
passed. The request is refused once any issuer has been appointed.

From that moment API v1 no longer issues MembershipCredentials, neither at `/vc/issue` and
`/vc/request` nor when a virtual connector is registered, because every membership has to rest on an
admission decision (11.2). It answers 409 and refers to the application procedure. Until the first
issuer is appointed, API v1 works as before.

### Onboarding

The onboarding procedure of core 3.3 is implemented from the application to the active participant.

1. `POST /applications` records the application with four pending checks and sends a confirmation
   link to the contact person. If the email cannot be sent, the application is not kept.
2. `POST /applications/email-confirmations` confirms the address and creates the applicant's
   Keycloak account with the role `applicant`, the attribute `application_id` and a temporary
   password, which is sent by email. An address that already belongs to the account of another
   application is refused.
3. `POST /applications/{id}/agreement` records the applicant's acceptance of the accession
   agreement, with the signed copy as a PDF where one is needed. The copy is kept in the database and
   served to the applicant, the issuer and the governing authority. Once the address is confirmed and the agreement accepted, the application moves to
   verification and the decision deadline is set. The deadline is counted in working days, which
   skips Saturdays and Sundays but not public holidays, as the hub does not know them.
4. `PUT /applications/{id}/checks/{checkId}` records the issuer's checks of existence,
   authorisation and agreement, and `POST /registry-lookups` looks an identifier up in its
   register. For substantial assurance the issuer also states whether it verified the qualified
   signature or the signatory's authority in the register. The application moves to the decision
   stage once all three checks are recorded.
5. `POST /applications/{id}/decision`, which is reserved to the admission function, rejects an
   application with a stated reason or approves it once the three checks have passed. An approval
   creates the participant in the status `onboarding` and sets `participant_id` on the applicant's
   account.
6. `PUT /applications/{id}/setup` registers the applicant's own DID, connector and wallet, or engages
   an appointed hosting provider. An own DID is proven by signing the challenge of
   `POST /applications/{id}/did-challenge`, valid for ten minutes, with a key of the DID document
   and submitting the JWS to `POST /applications/{id}/did-proof`. For a hosted participant the hub
   creates a tenant of the hosted connector with its own DID, key pair, wallet and dashboard
   account, and sends the account's temporary password by email.
7. The MembershipCredential is issued as soon as control of the DID is recorded (10.4). If issuing
   fails, for example because Vault is unavailable, the application remains in the stage `issuance`
   and the hub repeats the attempt.
8. `POST /applications/{id}/conformance-tests` runs the conformance test. Once it passes, the
   participant becomes active and is listed in the directory.

Accounts, email and registers are reached through the interfaces in
`api/v2/services/providers.py`. The default implementations use Keycloak, the mail service and a
manual lookup. As no register is connected yet, the manual lookup only records that the issuer
consulted the register itself.

The hub contacts the addresses that applicants register, namely their DID documents, connectors and
wallets, only through `api/v2/outbound.py`. It requires HTTPS, refuses private and internal
addresses, does not follow redirects and limits the size and duration of an answer.

A member registered through a community (`POST /communities/{id}/registrations`) enters the same
procedure at step 4, with the agreement and the checks confirmed by the community. The registration
already states the set-up, so the hub continues with steps 6 and 7 as soon as the application is
approved. It accepts the community's confirmation that the member controls its DID, unless the
appointment names `didControl` among the checks the issuer repeats. The community's platform then
requests the challenge and submits the proof signed by the member. The community also runs the
conformance test.

### Participation

After its activation a participant manages its own record (3.5, 3.6). A change of the registered data
is decided by the issuer (`POST /change-requests/{id}/decision`), after which the hub issues a new
MembershipCredential and revokes the previous one. The request for a new DID carries a proof of
control, a challenge signed as during onboarding, and the DID has to resolve at the decision. It is then
named in every reissued credential, and the delegations and access authorizations that name the old
DID end. A withdrawal takes effect once its notice has passed. For a member registered through a
community, the community takes these steps with its own sign-in.

The contacts of the organisations concerned are informed by email of decisions, measures and access
requests (`api/v2/services/notices.py`). A notice follows the committed decision, so a failure is
logged and does not undo it. The notice of a measure is recorded in `notified_at` and repeated until it
is sent, because the hearing before an exclusion starts with it (3.7).

The consequences of a measure, a withdrawal, a departure or a revoked credential are defined in one
place, `api/v2/services/lifecycle.py`. A suspension suspends all credentials of the participant and
revokes its delegations and access authorizations, and lifting it reinstates only the credentials that
it suspended. The end of a participation revokes everything, ends the appointments and removes the
participant from the directory. A tenant of the hosted connector is not removed, because agreements
already concluded bind for their term (3.6), so the hosting provider has to remove it later. An
organisation that left may be admitted again with the same DID.

### Federated Catalog

The Federated Catalog crawls the connectors that the hub registers with it (`api/v2/services/catalogue.py`).
A participant is registered under its DID as soon as it is listed in the directory, that is after its
conformance test, and for as long as it holds a valid MembershipCredential. Its offers therefore leave the
catalogue with a suspension, a revocation or the end of the participation, and return when a suspension
is lifted. A new endpoint or a new DID replaces the entry.

The table `ptf_catalogue_entry` records what the catalogue was last told. After every request that can
change a participation, the hub compares it with the participants and reports the differences. If the
catalogue cannot be reached, the request still succeeds, and the recurring work repeats the attempt. An
entry that an administrator deletes on the Federated Catalog page is therefore not restored until the
participant changes. Where the catalogue finds the participants itself (`FEDERATED_CATALOG_PUSH_TARGETS`, or
`ONBOARDING_MODE` for iSHARE), the hub registers nobody.

### Delegation and access authorization

Both modules are active only while the profile enables them (P23, P28). While a module is disabled,
its lists are empty and its other endpoints answer 409.

A delegation is requested with a compact JWS signed with a key of the delegator's DID document. Its
payload has to state the delegator's DID in `iss` and the same delegate, scope and period as the
request. After the issuer's approval, the hub issues the DelegationCredential to the delegate.

The provider decides on an access request, or the platform of its community on its instruction. With
the mechanism `credential`, the hub issues the AccessAuthorizationCredential at once. With `policy`
and `registry`, the authorization waits until the provider's side reports `POST …/effect`, and the
consumer learns of the approval only then. The hub does not write policies or registry entries
itself. It also cannot check whether the requested offerings are available on request until it serves
the catalogue, so the provider's decision covers that.

### Recurring work

Every `PTF_RETRY_MINUTES` the hub completes the withdrawals whose notice has passed, continues the
set-up of members registered through a community, and repeats issuances, deliveries, notices of
measures and entries in the Federated Catalog that failed.
Expired delegations and access authorizations need no such step, as their status is computed when they
are read.

### Conformance test

The test covers the four checks of the contract and runs against the participant's real endpoints.
The hub resolves the DID document itself and sends the connector an unauthenticated catalogue
request, which has to be refused with 401. The two remaining checks involve a test participant, a
tenant of the hosted connector named in `PTF_CONFORMANCE_PARTICIPANT_CONTEXT`:

- The catalogue answers if the test participant receives the participant's catalogue.
- The wallet presents its credential if the test participant has concluded an agreement with the
  participant within the last 30 days, since its connector verifies the MembershipCredential before
  agreeing. The hub negotiates on behalf of a hosted participant. A participant with its own
  connector negotiates the test offering itself, and the result of the check names the DID and the
  address to use.

The connector separates the creation of tenants from acting for them. The account in
`VIRTUAL_CONNECTOR_KC_USERNAME` holds the role `provisioner` and may create tenants, but its requests
for catalogues and negotiations are refused with 403. The test therefore signs in with an account of
its own, `PTF_CONFORMANCE_USERNAME`. The operator creates this user in the realm of the connector and
sets its attribute `edc_role` to `admin`, for example by running
`deployment/scripts/keycloak/configure_management_claims.py` with `DASHBOARD_USER_NAME` set to the
user, `DASHBOARD_USER_ROLE=admin` and `IS_VIRTUAL_CONNECTOR=false`.

The test participant has to be prepared once for each environment. It needs a valid
MembershipCredential and one offering open to every participant that holds one, and its connector
has to trust the hub's `ISSUER_DID`. Until the three settings are made, the test answers 503 and no
participant can be activated.

### Database

API v2 keeps its data in its own tables, prefixed `ptf_` and defined in `api/v2/db.py` on a
separate declarative base, so that the tables of API v1 remain unchanged. The migration
`b8d3e5f7a9c1` creates them, `c9e4f6a8b0d2` adds what set-up and issuing need, `d0f5a7b9c1e3` adds
participation, measures, the two modules, signed copies, the entries in the Federated Catalog and the audit events, and all are applied with the others by
`alembic upgrade head`, which the container runs at start-up (`make db-upgrade`).

### Credentials

`api/v2/credentials` builds the credentials of core 10 in the VC Data Model 2.0 and secures them as
JWTs with the header `typ: vc+jwt`. Every credential is checked against the schema of its type in
`ptf/spec/schemas`, which the image carries at `/app/ptf/spec/schemas`, and carries one Bitstring
Status List entry for revocation and one for suspension. Since the schemas allow a single entry,
the validator also accepts a list of entries of the same form. Credentials are signed with an
Ed25519 key of Vault's transit engine, and the `kid` names the version of the key that signed them
(`<did>#key-<version>`). The module covers every credential type for which `ptf/spec/schemas`
contains a schema, including the AccessAuthorizationCredential of PTF 0.2. API v2 issues the
MembershipCredential, the DelegationCredential and the AccessAuthorizationCredential, and API v1
continues to issue its own credentials, except for the MembershipCredential once an issuer has been
appointed (see "First issuer").

**Issuer.** The hub issues as `ISSUER_DID`. The participant with this DID must hold an active
appointment as issuer whose scope includes the credential type, otherwise nothing is issued. An
appointment with `membersOnly` covers only the members of that organisation. The
membership of the issuer itself comes from the governing authority (1.2), and the admission function
renews, suspends and revokes it. The Vault token of the hub
must be allowed to create, read and sign with both transit keys.

**Delivery.** The wallet of a hosted participant receives the credential through the management API
of its Identity Hub. Any other wallet receives an offer according to the Decentralized Claims
Protocol, requests the credential at `/api/v2/dcp/credentials`, the `IssuerService` named in the
hub's DID document, and has it delivered. Deliveries that fail are repeated.

**Status.** `POST /credentials/{id}/revocation`, `/suspension` and `/reinstatement` change the bit in
the status list and sign the list again. Verifiers download it from `/api/v2/status-lists/{id}`,
where it is served in two forms. A client that accepts `application/vc+jwt` receives the form of VC
Data Model 2.0. Any other client receives the credential in the claim `vc`, because EDC 0.17 reads a
status list only from there. EDC keeps a downloaded list for 15 minutes by default, so a revocation
reaches the connectors with that delay.

**Renewal.** `POST /credentials/{id}/renewal` issues a new credential within the last 30 days, after
the register lookup and the conformance test have been repeated (10.4, 4.2). While no register is
connected, the issuer states in the request that it consulted the register (`registerConsulted`), and
the hub records the statement.

**Trusted issuer list.** The steering function publishes the list at
`POST /trusted-issuers/publication`. `GET /trusted-issuers/credential` returns it as a credential
signed by the governing authority, for connectors to load (9.3). It names the blocked DIDs without
the reasons.

### Tests

The tests of API v2 are in `tests/v2`. Those that need a database run only when
`DSH_TEST_DATABASE_URL` names a disposable Postgres database, which they wipe and migrate, and are
skipped otherwise:

```bash
docker run -d --name hub-test-db -p 127.0.0.1:55438:5432 \
  -e POSTGRES_USER=edc -e POSTGRES_PASSWORD=edc -e POSTGRES_DB=hub_test postgres:17
DSH_TEST_DATABASE_URL=postgresql+psycopg://edc:edc@127.0.0.1:55438/hub_test python -m pytest tests/v2
```

Like the other tests of the hub, they need a Vault with the transit engine when the modules are
imported. The CI job "Unit tests: [data-space-hub]" provides both services.
