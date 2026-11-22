---
name: deploy-staging
description: Deploy a branch to sage or ceads staging on bst2 (GitLab "Deploy to ... (staging)" job) and verify it - pipeline, protected branch, iSHARE capabilities on sage, catalog and negotiation checks. Use for "wrzuć na staging", "zdeployuj na sage staging", "sprawdź staging po deployu".
---

# Deploy to staging

Only sage and ceads have staging. Both are on OpenShift bst2:
`https://<service>-<tenant>-staging-data-space.apps.bst2.paas.psnc.pl`
(e.g. `edwin-connector-sage-staging-data-space...`). Services and URLs per environment: Confluence FAQ
(skill `confluence`), or `deployment/group_vars/edc-connector-instances-bst2-<tenant>-staging-paas.yaml`
and `deployment/vars/edc-connector-instances-bst2-<tenant>-staging-paas/` for what the repo deploys.

## How the deploy works

- Jobs `Deploy to sage-bst2-dcp (staging)` / `Deploy to ceads-bst2-dcp (staging)` in `.gitlab-ci.yml`,
  stage `deploy-staging`, manual on every branch pipeline. They push to the tenant's inventory
  repository; the cluster rolls out from there.
- The branch must be protected (deploy secrets are protected variables), otherwise the job stops at
  "DEPLOYMENT BLOCKED". Ask a maintainer to protect it; an already created pipeline picks it up, no new
  pipeline needed.
- The images must exist: `Build images` of the same pipeline has to pass first.
- The GitLab token cannot play manual jobs. Ask the user to press the button, then follow the job with
  the API (skill `gitlab`): `GET /jobs/<id>` until `status` is `success`/`failed`, log via `/trace`.
- Deploying `develop` to staging: use the develop push pipeline, not the MR pipeline.
- Production jobs exist only on `develop` and `release/X.Y.x` pipelines and `need` the tenant's staging
  job. Never start them yourself.

Before merging to `develop`, staging runs the branch with `develop` merged into it (CLAUDE.md, Releases).

## Verify after the rollout

Wait until the pods are new (a request right after the job may still hit the old version).

All environments:

1. Management API of each connector accepts a Keycloak token (skill `edc-management-api`).
2. Federated Catalog lists datasets of every participant; a probe asset published on one connector
   appears after the next crawl (60 s).
3. A negotiation between two participants reaches `FINALIZED`, and a transfer `STARTED`/`COMPLETED`.

`tests/smoke` can run against staging with `SMOKE_CONFIG=<file shaped like tests/smoke/devstack.json>`;
it creates assets and policies, so clean them up afterwards (an asset referenced by an agreement cannot
be deleted, delete its contract definitions and policies).

Sage only (iSHARE), on top:

```bash
for h in sage-public-connector edwin-connector federated-catalog; do
  curl -s "https://$h-sage-staging-data-space.apps.bst2.paas.psnc.pl/capabilities" \
    | python3 -c 'import json,sys,base64; t=json.load(sys.stdin)["capabilitiesToken"]; p=t.split(".")[1]; print(json.dumps(json.loads(base64.urlsafe_b64decode(p+"=="*2)), indent=1)[:1500])'
done
```

The response is `{"capabilitiesToken": "<JWT>"}` (iSHARE v3.0); check the decoded claims: party id,
`publicServices` URLs pointing at this environment, not production. The dataspace guard admits only
parties of the dataspace in the Participant Registry: a negotiation from a non-member must be
`TERMINATED` (skill `ishare-pr`).

Report each check with its command and result; say which ones were not run.
