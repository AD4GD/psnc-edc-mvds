# Identity Provider (Keycloak)

Merged Keycloak image shared by the **Data Space Hub** services and the
**iSHARE Onboarding Portal (ObP)**.

A single instance hosts one shared realm, **`Organizations`**, used by both
stacks. Sharing the realm gives users single sign-on across the Onboarding
Portal and the Data Space Hub: a user that logs in to the Onboarding Portal is
already authenticated for the Data Space Hub (and vice-versa) because the
browser SSO session is scoped to the realm, not to individual clients.

## Contents

- `providers/obp/` — sources for the Onboarding Portal Keycloak SPI provider
  (`proposal-email-provider`), which bundles three extensions:
  - `portal-link-authenticated-user` — `Authenticator` used in the first-broker
    login flow.
  - `eherkenning-claim-sync` — `EventListenerProvider` syncing eHerkenning
    claims to the user model.
  - `proposal-email-provider` — `RealmResourceProvider` (REST endpoint) used to
    send onboarding proposal emails.
- `themes/keycloakCustom/` — login + email theme for the Onboarding Portal.
- `realm/onboarding-realm.json` — realm template for the `dataspace`
  profile (shared `Organizations` realm: broker `eHerkenning`, ObP clients
  `frontend` and `onboarding-backend`, DSH clients `data-space-hub` and
  `data-space-users`, authentication flows, mappers, SMTP, themes).
- `realm/participant-realm.json` — realm template for the `participant`
  profile (per-connector `Organizations` realm: `data-space-users` SPA client
  and the confidential `federated-catalog` client with the `access-catalog`
  role/group).
- `entrypoint.sh` — startup wrapper that materializes the realm template
  selected by `KC_REALM_PROFILE` (expanding `${VAR}` tokens from the
  environment) into `data/import/`, runs `kc.sh start --import-realm` and then
  performs post-start bootstrap over the Admin API (`kcadm`): syncs the
  eHerkenning broker flow, the `eherkenning-claim-sync` event listener and the
  `frontend` client redirect URIs / token mappers.

## Realm profiles

The same image serves two Keycloak roles; `KC_REALM_PROFILE` selects the realm
template imported on first start (existing realms are never overwritten):

- `dataspace` (default) — the shared DSH + Onboarding Portal instance.
  Template tokens: `NEXT_PUBLIC_FRONTEND_DOMAIN`, `KEYCLOAK_IDP_NAME`,
  `KEYCLOAK_IDP_CLIENT`, `KEYCLOAK_IDP_SECRET`, `OBP_ADMIN_EMAIL`,
  `DATA_SPACE_PORTAL_DOMAIN`, `DSH_CLIENT_SECRET`, `KC_REALM_DISPLAY_NAME`.
- `participant` — a connector-side instance. Template tokens:
  `DASHBOARD_DOMAIN`, `FC_CLIENT_SECRET`, `KC_REALM_DISPLAY_NAME`.

Both templates create a realm named `Organizations`, so issuer URLs only
differ by hostname. `KC_IMPORT_FILE` can still point at an explicit template
path and then takes precedence over the profile.

## Runtime configuration

The Keycloak scripts in `deployment/scripts/keycloak` (devstack: `bin/configure-keycloak`)
can still run afterwards to add extra runtime clients/users — `ensure_realm` only updates
`sslRequired` when the realm already exists, so the import is not overwritten.

Relevant environment variables (see `compose/base.yaml` and the Onboarding
Portal `.env`):

- `KC_BOOTSTRAP_ADMIN_USERNAME` / `KC_BOOTSTRAP_ADMIN_PASSWORD`
- `KC_DB*` — PostgreSQL connection
- `KC_HOSTNAME`, `KC_PROXY_HEADERS`, `KC_HTTP_ENABLED`
- `KEYCLOAK_IDP_NAME` — eHerkenning broker alias
- `KEYCLOAK_SMTP_*` — SMTP for the realm
- `NEXT_PUBLIC_KEYCLOAK_REALM=Organizations`
- `NEXT_PUBLIC_KEYCLOAK_CLIENT_ID=frontend`
- `NEXT_PUBLIC_FRONTEND_DOMAIN` — used by the entrypoint to sync the frontend
  client redirect URIs.

## Note on the removed DAPS / DAT mapper

The legacy sovity `dat-extension` (IDS DAT protocol mapper) and the `DAPS`
realm are no longer shipped. If DAT minting is needed again, restore the
`de.sovity.keycloak.mapper.dat.DatMapper` source and re-add the `DAPS` realm.
