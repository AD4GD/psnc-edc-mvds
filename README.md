## Intro
This repository contains the source code of all components required by Minimum Viable Dataspace (MVD).

Current MVD solution utilizes **Decentralized Claims Protocol (DCP)** for establishing trust between the participants.

The project is based on PSNC skeletons, and has the following structure:
- `/src` (source code of each component, see below for the full list)
- `/src/notebooks` (Jupyter notebooks for manual testing and integration verification)
- `/docker` (dockerfiles and configuration files)
- `/compose` (local docker compose files)
- `/bin` (contains scripts for local development)
- `/deployment` (ansible playbooks responsible for the deployment)
- `/deployment/instructions` (step-by-step guides on how to deploy the solution on your own infrastructure on VM OR K8s cluster)

## Components
The full and up-to-date list of components can be found in the `/src` directory. Key components include:

- connector (based on EDC v0.17.0)
- data-dashboard (compatible with EDC v0.17.0)
- federated-catalog (based on EDC v0.17.0)
- identity-hub (based on EDC v0.17.0)
- data-space-hub
- data-space-portal
- consumer-backend
- mail-service

The connector is built once and can be deployed in either of two modes: **single-tenant**, where the participant it serves comes from the connector's configuration file, or **virtual (multi-tenant)**, where one deployment serves multiple participants through participant contexts registered at runtime via the Management API. See `/src/edc-connector/README.md` for details.

## Build & Run locally
Build images
1. `cd ./docker`
2. `make build` (rebuild single service `make build-<service-name>`)

Run the images locally
1. `cd ./bin`
2. `./devstack up` (restart single service e.g. after rebuild `./devstack up -d --force-recreate <service-name>`)
3. `./configure-dataspace` (Keycloak realms, identity hubs and onboarding of the demo participants, safe to re-run - see [bin/README.md](bin/README.md))
4. `./smoke-tests` (optional: publishes an asset, waits for the Federated Catalog and negotiates and transfers it - see [tests/smoke](tests/smoke))

First `./devstack up` run will require to enter `REPO_DIR` (path to the project) and `REGISTRY_DOMAIN` (docker container registry domain).

## Tests
The pipeline runs the unit tests of the connector extensions. Components can also be manually tested via Jupyter notebooks located in `/src/notebooks`.

End-to-end smoke tests against a configured data space live in [`/tests/smoke`](tests/smoke) (`bin/smoke-tests` runs them against the devstack).

## Releases and image tags

One image set serves every data space. The connector, dashboard, Identity Hub and consumer backend
are the same images; differences between the default, CEADS and SAGE deployments come from
configuration and the deployment profiles, not from separate builds. (The iSHARE-enabled Keycloak
image is a separate component that runs only on the SAGE shared node, on Harbor; connector nodes of
every data space use the plain `identity-provider`.) The published tags are therefore the same for
all of them.

| Tag | Where | Created | Use |
| --- | --- | --- | --- |
| `commit-<full-sha>` | Harbor | when a build is uploaded or deployed | internal deploys |
| `vX.Y.Z` | Harbor, DockerHub | release pipeline (`develop` or a `release/X.Y.x` line) | production, release notes |
| `vX.Y.Z-YYYYMMDD` | EGI | manual job in the release pipeline, UTC date of the publish | SAGE (IM) |
| `latest` | DockerHub, EGI | release pipeline, `develop` releases only (EGI: when published there) | convenience; never pin production to it |
| `sha-<short-sha>` | DockerHub | "Manual publish" job only | pin a one-off build |

EGI is the registry SAGE (IM) deploys from, `registry.egi.eu/sage.greendealdata.eu/psnc-<image>`.
Not every release goes there: the release pipeline has a manual job, "Publish release images to
EGI", next to the DockerHub publish and with the same checks, that can be started once the tag and
the GitLab release exist, also later. It adds the publish date (UTC) to the version:
`v0.14.0-20261203`, and moves `latest` for the newest `develop` release. IM should pin that tag and
move SAGE to a release by changing it. The copy goes registry to registry (skopeo) from Harbor's
`commit-<sha>`, so the digest on EGI is the one on DockerHub. A retry, also on a later day, reuses
the `vX.Y.Z-*` tag already on EGI and changes nothing; if that tag holds another digest, the job
stops.

A release is requested in the merge request and made by the pipeline that runs after the merge, on
`develop` or, for an older version, on its release line (see "Fixing an older version"). Nobody
creates release tags by hand.

### Release flow

1. Work on a `DEM-<number>_<Short_Name>` branch and open a merge request to `develop`.
2. Deploy the branch to staging (manual job in the branch pipeline) and test it. The images reach
   Harbor as `commit-<full-sha>` when a deploy or "Upload images" runs.
3. When it works, add a `## Release` section to the MR description (format below). Without the
   section the merge releases nothing.
4. Merge. `develop` uses fast-forward merges, so the merged commit is the commit you tested and
   its image is the one already in Harbor. If the branch is behind `develop`, merge `develop` into
   it, test again and merge. Approval is optional and does not block the merge, so ask a colleague
   to read the MR and its Release section before it is merged: whoever merges, releases.
5. The pipeline on `develop` runs `Plan release`, which finds the merged MR, validates the section
   and computes the next version from the newest `vX.Y.Z` tag. Then the `Release` job starts a child
   pipeline that
   - creates the annotated tag on the merged commit and the GitLab release (`Deployments > Releases`)
     with the MR's description as notes; the tag reserves the version, so no other pipeline can
     take it,
   - publishes `vX.Y.Z` and `latest` to DockerHub and `vX.Y.Z` to Harbor, without rebuilding, only
     for the commit the tag is on; `latest` moves only when no newer release exists,
   - next to that publish, offers the manual EGI publish (see above).
   A failed publish leaves the release without (some) images: retry the job. A retry copies only
   what is missing, and a version already published with another image stops it, because a
   version never changes its image. If `commit-<sha>` is gone from Harbor, upload it again from a
   pipeline of that commit (`Build images`, `Upload images`), then retry.
6. Deploy production with the version tag (`image_tag: v0.11.0` in Kubernetes, `IMAGE_TAG=v0.11.0`
   in Docker). Do not deploy `latest`. The internal CI deploy buttons pin `commit-<sha>`
   automatically; the version tag is for deployments that pull the public images from DockerHub.

Profiles default to `latest`, so a fresh `make init` follows the newest release. Change `IMAGE_TAG`
in `profile.env` or `image_tag` in `shared_vars.yaml` to pin a specific version or build.

### The Release section

```markdown
## Release
v: PATCH
Upgrade notes: (required for MINOR and MAJOR)
Description:
Components: `edc-connector`, `data-dashboard`

Release notes in Markdown, as many lines as needed.
```

- `v:` is `PATCH`, `MINOR` or `MAJOR`, in any case. Anything else fails the pipeline.
- `Upgrade notes:` says what the deployer must change. It is required for `MINOR` and `MAJOR`.
- `Description:` is required and becomes the release notes. Its first line, `Components:`, lists every
  component the MR changes, named after its directory in `src/` (`edc-connector`, `federated-catalog`,
  `data-dashboard`, `consumer-backend-py`, ...), so the notes say which images got new code.
- The section ends at the next level 1-2 heading. HTML comments are ignored, so the MR template
  (`.gitlab/merge_request_templates/Default.md`) can carry the format without releasing anything.

The version is computed when the pipeline runs, not when the MR is written, so two MRs that both ask
for `PATCH` do not collide.

If the section is malformed, `Plan release` fails after the merge. Fix the MR description and retry
that job; it reads the description again and the release job follows. The `Check release section`
job in the branch pipeline previews the section before the merge; retry it after editing the
description, because an edit does not start a new pipeline.

### Version numbers

The image tag is the PCSS version, independent of the EDC version. EDC is recorded in the release
notes and deployment docs; it is not part of the tag. Use `vMAJOR.MINOR.PATCH`, chosen by one
question: **does the deployer have to do anything besides pulling the new images and running `up`?**

| Keyword | Meaning | Deployer |
| --- | --- | --- |
| `PATCH` | Drop-in: fixes, backwards-compatible features, documentation, dependency bumps, an EDC patch update with no config change. A redeploy is needed to get it, but no deployment change. | pull and `up` |
| `MINOR` | Breaking, no backwards compatibility: changed or renamed configuration, a migration, a changed profile. | reads the upgrade notes, changes the deployment |
| `MAJOR` | Tied to the EDC version: moving to a new EDC line (for example 0.17 to 0.18 or 1.0). Usually breaking too, and may need coordination with other participants. | plans the upgrade |

While the major version is 0, `MINOR` is the one that breaks, as SemVer allows for 0.y.z.

### Fixing an older version (release lines)

When production runs an older version than `develop` (CEADS and SAGE on 0.11 while `develop` is
past a `MINOR`), a fix reaches it through a release line: a protected `release/X.Y.x` branch that
starts at the newest `vX.Y.Z` tag and takes `PATCH` releases only. The same fix lands twice, as two
merge requests:

```
develop          ... v0.13.0 ── A ──────── v0.13.1     MR 1: DEM-830_Fix_A      -> develop
release/0.11.x   v0.11.1 ────────── A' ─── v0.11.2     MR 2: DEM-830_Fix_A_0.11 -> release/0.11.x
                                    (A' = git cherry-pick -x A)
```

1. Fix it on `develop` first, the usual way, with `v: PATCH`. That releases the newest version.
2. If the line does not exist yet, create it from the newest tag of that version: Repository >
   Branches > New branch, `release/0.11.x` from `v0.11.1`. Protection blocks creating it with
   `git push`. `release/*` must be protected (see the settings below), otherwise its deploy jobs
   stop with "DEPLOYMENT BLOCKED".
3. Cut `DEM-<number>_<Short_Name>_0.11` from `release/0.11.x` and `git cherry-pick -x` the fix's
   commits from `develop`, never a merge commit. `-x` records the commit it copies. A clean
   cherry-pick can still miss a class or a setting that 0.11 does not have, so build and test it on
   the 0.11 code (devstack, or staging from the branch pipeline).
4. A new line still carries the CI of its tag, which cannot release from a line. The first merge
   request into a new line therefore starts with one commit that copies `.gitlab-ci.yml` and
   `.gitlab/` from `develop`; check that every job in it fits the line's code.
5. Open the MR into `release/0.11.x` with its own `## Release` section: `v: PATCH`, and notes that
   name the `develop` release with the same fix. `MINOR` and `MAJOR` fail on a line.
6. Merge. The line's pipeline releases `v0.11.2`, numbered from the newest `v0.11.*` tag: published
   to DockerHub and Harbor (EGI by hand), tagged, released. `latest` stays with `develop`. GitLab's Releases
   page sorts by date, so a line release appears on top.
7. Deploy from the same pipeline: staging, then production (the production job needs the staging
   deploy). Then deploy `develop` to staging again.

Never merge a line into `develop`: it holds copies of commits `develop` already has. Once no data
space runs a line, delete its branch; the tags stay.

### Manual publishing of a sha tag

"Manual publish to DockerHub (sha tag)" is a manual job on branches and asks for confirmation. It
publishes only `sha-<short-sha>`; it never makes a release or moves `latest`. It needs no deploy,
only the image in Harbor: run "Upload images" first (any deploy job uploads it too). If the image
is missing, the job fails rather than publishing a different build.

Retention keeps the 5 newest `sha-<hex>` tags per image and deletes older ones through the
DockerHub API. Release tags and `latest` are never pruned. Set `PUBLIC_IMAGE_KEEP` to change the
number (`0` disables pruning) and `PUBLIC_IMAGE_PROTECT` to a space-separated list of full tag
names that must never be deleted.

### Rollback

Rollback means deploying the previous `vX.Y.Z` tag; it does not mean moving `latest` back. If a
release is broken, merge a fix with a `## Release` section; the next version moves `latest`
forward. Releases come from merges to `develop` or to a release line; there are no pre-releases.

### Tools and GitLab settings

`.gitlab/ci` holds the scripts the pipeline runs, among them the release tooling:

- `plan-release.py` parses the Release section and plans the release (`plan`, `check`, `parse`);
  `test_plan_release.py` tests it (`python3 -m unittest` in that directory).
- `next-version.sh patch|minor|major` prints the next version from the newest `vX.Y.Z` tag. The
  historical `-dcp` suffix is ignored, so while `v0.10.0-dcp` is the newest tag, `minor` prints
  `v0.11.0`, the first release of the single-branch layout. `patch --line 0.11` counts from the
  newest `v0.11.*` tag instead, as a release line does.
- `release.sh check|status` is read-only: `check` validates a version against the tags and the
  pipeline (on `release/X.Y.x`, against that line), `status` shows the tag, its pipeline and its
  release. It never creates a tag. The
  pipeline and release checks read `GITLAB_TOKEN` (scope `read_api`) from the environment and are
  skipped with a warning without it.
- `release-pipeline.yml` and `skip-pipeline.yml` are the child pipelines `plan-release.py` picks.

### Upgrading deployments made with an older instruction

A release that changes the deployment (`MINOR`) has to say what the deployer does. For deployments
made from the `SAGE-related`, `CEADS-related` or an older `develop` instruction that is one command:
`deployment/scripts/upgrade-deployment`, run as `make upgrade OLD=<old directory> PROFILE=<name>` in
the [docker](deployment/instruction/docker/README.md) or
[kubernetes](deployment/instruction/kubernetes/README.md) instruction. It reads the old values,
builds the new files from the new templates and profile with those values, redeploys on the same
volumes and Secrets, and `DRY_RUN=true` checks all of it without changing anything. The rules for
renamed, forced and dropped values are in `deployment/scripts/upgrade-map.json`; the tests are
`deployment/scripts/test_upgrade_deployment.py` (`python3 -m unittest` there).

The pipeline relies on these settings:

- `Settings > Merge requests`: merge method `Fast-forward merge`.
- `Settings > Repository > Protected branches`: `develop` and the wildcard `release/*` accept no
  direct push; merging is limited to the roles allowed to release. Approvals are optional and not
  enforced. Protection also gives their pipelines the protected deploy variables.
- `Settings > Repository > Protected tags`: `v*`, allowed to create for the roles that merge to
  `develop` and `release/*`, because the release job creates the tag as the user who merged. Protection stops
  anyone moving or deleting a published tag.
- `Plan release` reads the MR with `CI_JOB_TOKEN`. If the instance refuses it, set the protected
  variable `RELEASE_API_TOKEN` to a project access token with `read_api`.
- The `Release` job uses the official `registry.gitlab.com/gitlab-org/release-cli` image. If the
  runner cannot pull from gitlab.com, mirror it in the internal registry and update `image` in
  `.gitlab/ci/release-pipeline.yml`.

## Deploy
Deployment is managed via Ansible playbooks located in `/deployment`. For instructions on how to deploy the solution on your own infrastructure, refer to the `/deployment/instructions` directory.

We have three operational deployments located on the `bst2` PSNC cluster:

- **Demonstrational deployment** - intended for showcase and demonstration purposes
- **Project deployment #1** - used for conducting tests and pilots within SAGE project scope
- **Project deployment #2** - used for conducting tests and pilots within CEADS project scope

### Backups

The PaaS Velero service backs up every object of the bst2 projects, Secrets included, at 03:00 UTC:
daily backups are kept 2 weeks, weekly 1 month, monthly 2 years ("Project backups" in the `PAAS`
space on docs.psnc.pl). It copies a volume only when the pod template names it in
`backup.velero.io/backup-volumes`. The deploy sets that on the Vault and RustFS StatefulSets
(`use_backup_velero_io_backup_volumes_annotation` and
`use_storage_backup_velero_io_backup_volumes_annotation` in `group_vars`) and patches it into the
`helm-postgres-*` StatefulSets the inventory repos install
(`deployment/deploy-stateful-tasks/templates/postgres-velero-backup.yaml`).

Before it copies a Postgres volume, Velero runs a hook that writes a `pg_dumpall` of the server to
`/bitnami/postgresql/velero-dumpall.sql.gz` on that volume, so the backup holds a consistent dump
next to the live data directory. A modification time just after 03:00 UTC shows the backup ran:
`oc exec <pod> -c postgresql -- ls -l /bitnami/postgresql`. Volumes that were not backed up, or
failed, are listed in the weekly PaaS email "Velero backups missing in the last 7 attempts".

Only PaaS administrators restore (a `PAAS` ticket on support.pcss.pl). If a restored database does
not start from its data directory, move `data` aside, let the pod initialise an empty one and load
the dump with `gunzip -c velero-dumpall.sql.gz | psql -h 127.0.0.1 -U postgres -d postgres`; its
two errors, `current user cannot be dropped` and `role "postgres" already exists`, are expected. A
restored Vault unseals with its restored `<application>-<vault_instance>` Secret (`KEY1`). Keep a
copy of those Secrets outside the cluster as well: the data space hub's VC signing key exists only
in that Vault's data and cannot be exported.