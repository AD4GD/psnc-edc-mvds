---
name: ishare-pr
description: Work with the iSHARE Participant Registry (pr-middleware.gdds.eu) used by SAGE - M2M tokens from a certificate, /parties and dataspace membership, capabilities, adding a certificate to a party, why a token returns 401. Use for anything touching iSHARE, the PR, the onboarding portal or the connector's dataspace guard.
---

# iSHARE Participant Registry

PR middleware: `https://pr-middleware.gdds.eu` (v3.0 API under `/v3.0`). UI
`participant-registry.gdds.eu`, onboarding portal `onboarding-portal.gdds.eu`, Keycloak
`keycloak-pr.gdds.eu` (realms at the root, console under `/admin`, no `/auth`). Ops and deployment
of the PR VM: Confluence pages "Participant Registry deployment / operations / troubleshooting"
(skill `confluence`).

## M2M token

Scripts and the full guide in `bin/ishare/` (`token-creation.md`, `get-pr-token.sh`,
`gen-assertion.sh`, `call-pr.sh`). Input is a combined PEM (key + full chain); it holds a private key,
keep it out of the repo.

```bash
PEM=combined.pem CLIENT_ID=EU.EORI.<id> bin/ishare/call-pr.sh /parties
```

Rules learned the hard way (all give a bare `401 unauthorized` or `invalid client id`):

- `aud` = the PR's own party id, from `capabilities_info.party_id` of public `GET {PR}/capabilities`.
  A stale `aud` is the first thing to check on 401.
- `client_id` (= `iss` = `sub`) is the EORI form, not a DID. Unknown client: `invalid client id`;
  known client with a wrong cert: `unauthorized`.
- The certificate subject must carry the party id in `serialNumber` (safest: `EU.EORI.<id>`) or
  `organizationIdentifier`. Test-CA certificates issued through the onboarding portal often lack it and
  cannot get M2M tokens at all, whatever is in the registry.
- `x5c` must hold the full chain; `exp - iat` 30 s, unique `jti`.

## Parties

- Query params are snake_case (`page_size`); camelCase is ignored silently.
- `registrarSatelliteID` is sparsely filled, filtering by it silently cuts the list. `creatorOrg` is
  the reliable "created by us".
- Role literals change between framework versions (`iShareSatellite` became `ParticipantRegistry`).
- Reads come from an off-chain DB that catches up with the ledger; verify a write after about a
  minute. A party missing from the UI but "already exists" on create means the Explorer stopped
  syncing.
- When parties seem missing, compare the count without server filters first.

Adding a certificate to an existing party: `GET /api/participantsList/edit?id=<EORI>` (a DID returns
200 with an empty template), add to `certificates[]`, `POST /api/editParticipant` with the whole
object, `spor.signed_request` sent back untouched.

## In our code

- The connector's dataspace guard (`IShareDataspaceGuardExtension`) admits a caller only if it is an
  active party of the agreement's dataspace (`dataSpaceID`, e.g. `EU.DS.GND.SAGE`); membership is a
  cache refreshed on a schedule, kept stale when the PR fails.
- The Federated Catalog takes its crawl targets from the PR (`IShareTargetNodeDirectoryExtension`:
  `role=ServiceProvider`, `tags=connector`, `dataSpaceID`, `active_only`).
- Capabilities (iSHARE v3.0) are served at `/capabilities` on each sage connector and the FC, as
  `{"capabilitiesToken": "<JWT>"}`.

Never write security findings about iSHARE components into public places (GitHub PRs, issues);
report them privately.
