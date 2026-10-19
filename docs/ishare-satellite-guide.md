# iSHARE Satellite Participants Registry Guide

This repository now brings up a local iSHARE Satellite overlay together with the existing MVD stack.

## What Starts Automatically

`./bin/devstack up` now includes `compose/ishare-satellite.yaml`, so the following services start with the rest of the local stack:

- `ishare-participants-registry-postgres`
- `ishare-participants-registry-middleware`
- `ishare-participants-registry-ui`

The stack reuses the existing local Keycloak service `data-space-keycloak` from the current compose setup.

## Files Added For The Overlay

- `compose/ishare-satellite.yaml`
- `compose/ishare-satellite/app-mw-config.yaml`
- `compose/ishare-satellite/hlf-mw-config.yaml`
- `compose/ishare-satellite/ui-nginx.conf`
- `compose/ishare-satellite/ui-app.config.json`
- `compose/ishare-satellite/keycloak-participants-registry-realm.json`

## Post-Start Setup

1. Start the full local stack with `cd bin && ./devstack up`.
2. Open the existing Keycloak admin console at `http://localhost:48081`.
3. Create or import the `participants-registry` realm from `compose/ishare-satellite/keycloak-participants-registry-realm.json`.
4. Verify the `frontend` client settings.
5. Ensure the redirect URIs and web origins match the local UI and middleware URLs.
6. Create the initial `satelliteAdmin` user.
7. Add the required user attributes:
   - `partyId`
   - `partyName`
8. Assign the `satelliteAdmin` role to that user.
9. If you need email notifications or 2FA, configure them in Keycloak after the basic login flow is confirmed.

## Local URLs

- UI: `http://localhost:38082`
- Middleware: `http://localhost:38083`
- PostgreSQL: `localhost:5437`
- Keycloak admin: `http://localhost:48081`

## Operational Notes

- The current local overlay is HTTP-only to keep the local start path simple.
- If you move this toward a production-style deployment, follow the upstream iSHARE Satellite installation guide for TLS certificates, DNS records, and Hyperledger Fabric onboarding.
- The file `compose/ishare-satellite/keycloak-participants-registry-realm.json` is meant as the starting point for the extra realm. Adjust hostnames and redirect URIs if you change the local ports.

## Useful Commands

- Check status: `cd compose && docker compose -f base.yaml -f consumer.yaml -f provider.yaml -f ishare-satellite.yaml ps`
- View UI logs: `cd compose && docker compose -f base.yaml -f consumer.yaml -f provider.yaml -f ishare-satellite.yaml logs -f ishare-participants-registry-ui`
- View middleware logs: `cd compose && docker compose -f base.yaml -f consumer.yaml -f provider.yaml -f ishare-satellite.yaml logs -f ishare-participants-registry-middleware`