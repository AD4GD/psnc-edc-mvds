# Framework checks

Checks of a deployed data space against version 0.2 of the PCSS Trust Framework (`ptf/spec`). Every test
names the section of `ptf/spec/core.md` that it covers. The connector client is shared with the
[smoke tests](../smoke), which check the services rather than the rules.

| file | checks | needs |
|---|---|---|
| `test_trust_anchors.py` | the DIDs of the issuer and the governing authority, the signed trusted issuer list, the operators, the directory, the refusal of requests without credentials, TLS | nothing, it only reads public endpoints |
| `test_administrative_access.py` | decisions, checks, appointments, measures and revocations are refused to everybody but the responsible function | the five portal accounts |
| `test_credentials.py` | claims, issuer, validity and status entries of the MembershipCredential, and the conformance test | the portal accounts of the two participants |
| `test_policies.py` | the use of the published trusted issuer list by the connector, which offers a member sees, refused negotiations, constraints that cannot be evaluated, usage terms in the agreement, a contract with its transfer, the Federated Catalog | the connector logins of the two participants, the consumer's portal account |
| `test_access_authorization.py` | an access request, its approval, the contract and transfer it admits, and the refusal of another offering; with `--with-measures` also the refusal of transfers after the withdrawal | the connector logins and portal accounts of the two participants |
| `test_measures.py` | a suspended member is refused by another connector, its running transfer ends, and it is accepted again after the suspension is lifted | `--with-measures`, the accounts of both participants and of the admission function |

## Running

```bash
cd bin
./framework-checks                         # everything for which accounts are set
./framework-checks test_trust_anchors.py   # public endpoints only
./framework-checks --with-measures         # also the suspension and the withdrawal, up to two hours
```

The data space is described by [ceads-staging.json](ceads-staging.json), or by the file named in
`FRAMEWORK_CONFIG`. Names and passwords are read from `tests/framework/.env`, a copy of
[.env.example](.env.example) that git ignores. A test whose account is missing is skipped, and the report
names the missing variable.

A run publishes offers of the provider and removes them again. An asset with an agreement cannot be deleted, so
it remains without a contract definition and is not offered to anybody. The conformance test replaces
the last recorded result of both participants. The access authorization check sets the provider's mechanism to `credential`
and leaves the withdrawn authorizations in the records. With `--with-measures`, the consumer is suspended and the
suspension is lifted by the same run. The measure remains in the consumer's record, the contact person is
notified by email, and the consumer's delegations and access authorizations are revoked permanently, so a
participant created for testing has to be used. Connectors keep a status list for 15 minutes by default
and check a running transfer every 15 minutes on staging, which determines the duration.

An `XFAIL` is a known gap between the implementation and the framework, and its reason is part of the
report. When a gap is closed, the test is reported as a failure (`XPASS(strict)`) until its marker is removed.

## Preparing CEADS staging

The following steps are taken once, after the hub with API v2 has been deployed.

1. `deployment/scripts/keycloak/configure_dataspace.py` is run against the staging Keycloak, with the existing
   client secret of the hub in `HUB_CLIENT_SECRET`. It creates the realm roles and the token claims of API v2. The
   portal client permits sign-in through a browser only, so the checks need either `CLI_CLIENT_ID=data-space-cli`
   in this step or a token copied from the portal into `<NAME>_TOKEN`. The client permits password sign-in and is
   not intended for production.
2. The user `conformance` is created in the realm `Organizations` with
   `deployment/scripts/keycloak/configure_management_claims.py` (`DASHBOARD_USER_NAME=conformance`,
   `DASHBOARD_USER_ROLE=admin`, `IS_VIRTUAL_CONNECTOR=false`). Its password is stored as `PTF_CONFORMANCE_PASSWORD` in
   `dataspacehub_secret__10_overrides` of the inventory.
3. Two different users receive the realm roles `steering-function` and `admission-function`.
4. The steering function appoints the first issuer as described in the hub's
   [README](../../src/data-space-hub/README.md#first-issuer). A user receives the realm role `issuer` and the returned
   `participantId` as the attribute `issuer_id`. The same participant is then appointed as hosting provider in the
   portal, and the trusted issuer list is published there. The connectors and the catalogue trust the issuer from their
   configuration until then, and only the list afterwards.
5. An organisation named "Conformance Test" applies as the first applicant, is admitted and chooses hosting. It
   publishes one offering that is open to every member. Its tenant has to match `PTF_CONFORMANCE_PARTICIPANT_CONTEXT`
   in `deployment/vars/edc-connector-instances-bst2-ceads-staging-paas/data-space-hub-vars.yaml`, which ends in the
   number of the application. The first issuer takes number 1, and a failed attempt also uses one up.
6. Two further organisations are admitted as hosted participants and activated. They are the provider and the
   consumer of the checks.

## Checks to be made by hand

These involve emails, decisions or steps that cannot be undone.

| section | check | expected result |
|---|---|---|
| 3.2, 3.3 | an application is submitted, its address confirmed and the agreement accepted | the decision is possible only after the three checks of the issuer, and the participant is active only after the conformance test |
| 3.3 | an application is rejected | the applicant is informed of the reason |
| 3.3, 9.1 | an applicant with its own connector registers its DID | the MembershipCredential is issued only after the proof of control |
| 3.4 | an appointed community registers a member | the member passes the same admission, and its credential states `memberOf` |
| 3.5, 10.4 | a participant changes its registered data | a new credential is issued and the previous one is revoked |
| 3.6, 3.7 | a participant withdraws, another is excluded after its hearing | their credentials are revoked, and they leave the directory |
| 9.2, 9.3 | a further issuer is appointed and the trusted issuer list is published | the list names it with its credential types, and within an hour the connectors accept its credentials |
| 9.3 | the appointment of that issuer ends and the list is published again | within an hour the connectors refuse its credentials |
| 7.3 | the DID of a member of a recognised data space is put on the block list and the list is published | within an hour the connectors refuse its credentials |
| 12.7 | a consumer requests access and the provider approves | with the mechanisms `policy` and `registry`, the consumer sees the approval only after the provider has confirmed that it took effect |
