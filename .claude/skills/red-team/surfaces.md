# Attack surfaces

The red team's map of the system, in rotation order: `/red-team next` takes two consecutive
surfaces per ISO week (see SKILL.md). Each section says what the surface is, where to reach it on
the devstack, where its code is and which questions a review must answer. The questions are a
starting point, not a checklist to tick: follow what the code actually does.

Devstack basics (`bin/README.md`, devstack skill): every service is behind Traefik at
`*.localhost`; passwords are `edc`, Keycloak consoles `admin`/`edc`; portal users `admin`,
`provider@example.com`, `consumer@example.com`, `psnc@example.com`; dashboards `psnc`; the virtual
connector `superuser` (provisioner) and `psnc` (tenant). Vault tokens are in `$STACK/bin/secrets/*.env`
(the stack's checkout, SKILL.md step 4).
Management API tokens and claims: edc-management-api skill. Routing: `compose/traefik/dynamic/`;
what production exposes: `deployment/` (routes and vars), read only.

## 1. management-api: connector management API and tenant isolation

- Reach: `http://{provider,consumer,virtual}.connector.localhost/api/management`, tokens from
  `{provider,consumer}.keycloak.localhost` and the virtual connector's realm.
- Code: `src/edc-connector/extensions/` (participant-context-config-seed, participant-settings,
  management-*, asset-write), `src/shared-extensions/auth-composite`.
- Questions: can a `participant` token of tenant A read or change tenant B's assets, policies,
  contract definitions, negotiations, transfers or EDRs on the virtual connector, through the path,
  the body, a filter (QuerySpec) or an id of B's object? Which claims are actually checked, against
  what, and what happens when a claim is missing, empty, a list, or a different type? Can a
  participant reach provisioner or admin operations? Is the signature, issuer, audience and expiry
  of the token verified, and with which keys? What does `/api/control` and the unauthenticated part
  of the connector expose?

## 2. dsp-dcp: protocol endpoints, DCP identity and policies

- Reach: `/api/dsp` of every connector and of the federated catalog; DID documents at
  `http://*.ih.localhost/`; the STS is on the Identity Hubs, `http://*.ih.localhost/api/sts`.
- Code: `src/shared-extensions/dcp-impl`, `src/shared-extensions/policy-functions`,
  `src/edc-connector/extensions/psnc-policy-engine`, `jti-validation-expiry`, the iSHARE modules in
  `src/shared-extensions/ishare`.
- Questions: what does a counterparty need to obtain a catalog, an agreement and a transfer, and
  can any step be skipped or replayed (token reuse, JTI, expiry, audience)? Which issuers are
  trusted and how is that configured per environment? Do access and contract policies evaluate what
  they appear to (assignee, list operands, unknown left operands, constraints the engine does not
  know)? Can one participant make the provider act for another participant (participant ids in
  messages vs. the authenticated DID)? Is anything in DSP error responses sensitive?

## 3. data-plane: transfers, EDRs and proxying

- Reach: `/api/public` of the connectors, EDRs through the management API
  (`/edrs/<transfer id>/dataaddress`), the data source at the provider.
- Code: `src/edc-connector/extensions/data-plane-public-api-v2`, `data-plane-oauth2-access-token`,
  `dcat-distributions`, `src/data-source`.
- Questions: how long does an EDR token stay valid and is it bound to the agreement, the
  consumer and the asset? Can a consumer change the path or query beyond what the asset allows
  (proxyPath, proxyQueryParams, path traversal, encoded separators)? Can an asset's data address
  point at internal services (vaults, databases, the hub, cloud metadata) and get their responses
  out through the data plane, especially by a tenant of the virtual connector? Do data address
  secrets leak through the management API, the catalog, logs or error messages?

## 4. identity-hub: identity, credential and STS APIs

- Reach: `http://{provider,consumer,virtual,fc}.ih.localhost/api/{identity,credentials,sts}`.
- Code: `src/identity-hub/extensions/superuser-seed`, launcher config in
  `src/identity-hub/launchers/dcp`, keys and contexts set up by `deployment/scripts/init-identity-hub`.
- Questions: what does the identity API accept without the superuser key, and how is that key
  created and stored? Can a participant context read or use another context's keys, credentials or
  STS secret? Which credentials does a presentation query return for which scopes and access
  tokens? How are signing keys generated, stored and rotated?

## 5. federated-catalog: catalog queries, access policies and crawling

- Reach: `http://fc.localhost/api/{catalog,targets,control}`, its DSP endpoint.
- Code: `src/federated-catalog/extensions/` (catalog-distribution-hardening, catalog-node-*,
  catalog-geo-spatial-filtering, catalog-response-context),
  `src/edc-connector/extensions/federated-catalog-criteria`, `federated-catalogs`.
- Questions: does a catalog query return offers whose access policy excludes the caller? Who may
  call the query and targets APIs, and can the targets API make the crawler request arbitrary URLs?
  Are query criteria, operators and geo filters safe against injection and resource exhaustion?
  Does the catalog carry data that should stay with the provider?

## 6. hub: data space hub and onboarding

- Reach: `http://dsh.localhost` (FastAPI, OpenAPI at `/docs` if enabled), through the portal.
- Code: `src/data-space-hub/api/` (routers, services, core).
- Questions: for every router, which dependency guards it (`require_admin_token`,
  `get_onboarding_participant`, `require_admin_or_self`, `require_dsh_api_key`, ...) and can a
  participant reach another participant's records, credentials, keys or tenant (ids in paths and
  bodies)? How are VCs issued and can a participant obtain a credential it should not have? What do
  virtual tenant provisioning and the iSHARE material upload accept, and what reaches the vault and
  the Identity Hub?

## 7. frontends: portal, data dashboard, PTF site

- Reach: `http://portal.localhost`, `http://{provider,consumer,virtual}.dashboard.localhost`.
- Code: `src/data-space-portal` (React), `src/data-dashboard` (Angular), `docker/ptf-site`,
  `docker/data-space-portal`, `docker/data-dashboard` (nginx configs).
- Questions: is catalog content from other participants (titles, descriptions, keywords, URLs,
  policies) rendered as HTML or followed as links without sanitising, so one participant can run
  script in another's dashboard? Where are tokens kept, and what can a script on the page reach?
  Login redirects, CSP and security headers, what the nginx configs proxy and to where.

## 8. backends: consumer backend, data source, mail service

- Reach: `http://consumer.backend.localhost`, `http://mail.localhost`, the data source behind the
  provider.
- Code: `src/consumer-backend-py` (routes.py, security.py, naming.py, s3.py, streaming.py),
  `src/data-source/app.py`, `src/mail-service`.
- Questions: how are the API keys set and compared, and what is reachable without them? Can file
  names, content types or object keys from a provider's response escape their place (path traversal,
  header injection, overwriting other downloads)? Can the mail service be used to send arbitrary
  mail or inject headers? What do the services log?

## 9. keycloak: realms, clients and tokens

- Reach: `http://{dsh,provider,consumer}.keycloak.localhost`, the virtual connector's realm.
- Code: `src/keycloak` (custom extension), `docker/identity-provider*`,
  `deployment/scripts/keycloak` and its `local/*.env`, `bin/configure-keycloak`.
- Questions: redirect URIs and web origins (wildcards), public vs confidential clients, direct
  grants, token lifetimes, which mappers put `role`, `participant_context_id` and `scope` into a
  token and whether a user can influence them (user attributes, self-registration, profile
  updates), audiences, brute force protection, what the custom extension changes.

## 10. deployment: secrets, exposure and hardening

- Reach: read only. Never connect to the environments described here.
- Code: `deployment/` (vars, routes, scripts, instruction), `docker/`, `compose/`,
  `.gitlab-ci.yml`, `.gitlab/ci/`, the whole git history (gitleaks report).
- Questions: which secrets, keys and tokens are in the repository or its history (gitleaks
  report)? Which services do the production routes expose to
  the internet (vaults, `/api/control`, Identity Hub identity APIs, databases), and do they need
  to? Containers running as root, writable file systems, outdated base images, images pulled by
  floating tags. CI: which variables reach which jobs, what an MR from a branch can run.
