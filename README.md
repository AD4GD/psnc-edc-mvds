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
Currently there are implemented integration tests but no unit tests. Integration tests are run everytime during pipeline phase. They check operability of services and the connection between them. Components can also be manually tested via Jupyter notebooks located in `/src/notebooks`.

End-to-end smoke tests against a configured data space live in [`/tests/smoke`](tests/smoke) (`bin/smoke-tests` runs them against the devstack).

## Releases and image tags

One image set serves every data space. The connector, dashboard, Identity Hub and consumer backend
are the same images; differences between the default, CEADS and SAGE deployments come from
configuration and the deployment profiles, not from separate builds. (SAGE additionally selects the
iSHARE-enabled Keycloak image, which is a separate component.) The published tags are therefore the
same for all of them.

| Tag | Moves? | Created on | Use |
| --- | --- | --- | --- |
| `sha-<short-commit-sha>` | no | every publish | pin a build, roll back |
| `vX.Y.Z` | no | release pipeline | production, release notes |
| `latest` | yes | stable release pipeline | convenience; never pin production to it |

`latest` moves **only forward** when a stable `vX.Y.Z` tag is pushed. A branch build, a
pre-release (`vX.Y.Z-rc.1`) or a backport of an older version never moves it.

### Release flow

1. Work on a `DEM-<number>_<Short_Name>` branch and open a merge request to `develop`.
2. Merge to `develop`. The pipeline builds the images; they reach Harbor as `commit-<full-sha>`
   when "Upload images" or any deploy job runs. Nothing is published to DockerHub automatically.
3. Deploy the commit you intend to release to staging (manual job in the same pipeline) and test
   it. The deployment pins that commit in the inventory, so staging and the release use the same
   code.
4. Create and push the annotated tag with the release helper:

   ```bash
   scripts/release.sh tag v0.11.0 --staging-ok
   ```

   The helper checks that the working tree is clean, the branch is `develop`, the commit is on
   `origin/develop`, the version is newer than the newest tag and the current pipeline passed, then
   pushes the tag. If `develop` moved on after the tested commit, pass `--allow-older`. If the change
   was merged with a squash, tag the merge commit on `develop`, not the original feature-branch
   commit. A tag created outside the helper is still checked: the publish job repeats the ancestry
   check against `origin/develop` when that ref is available, so a tag created in the UI on an
   unmerged commit is refused.

5. The tag pipeline promotes the image from Harbor without rebuilding it. It publishes, for every
   image:

   - `v0.11.0` (the git tag),
   - `sha-<short-commit-sha>` (immutable),
   - `latest` (only for the newest stable release; not for pre-releases or backports),

   and then creates the GitLab release under `Deployments > Releases`.

6. Deploy production with the version tag (`image_tag: v0.11.0` in Kubernetes, `IMAGE_TAG=v0.11.0`
   in Docker), or with the `sha-<short-commit-sha>` tag. Do not deploy `latest`. The internal CI
   deploy buttons pin `commit-<sha>` automatically; the version tag is for deployments that pull
   the public images from DockerHub.

Profiles default to `latest`, so a fresh `make init` follows the newest stable release. Change
`IMAGE_TAG` in `profile.env` or `image_tag` in `shared_vars.yaml` to pin a specific version or
build. Until `v0.11.0` is released, `latest` still points at the last image published under the old
scheme.

### Version numbers

The image tag is the PCSS version, independent of the EDC version. EDC is recorded in the release
notes and deployment docs; it is not part of the tag.

Use SemVer `vMAJOR.MINOR.PATCH`:

- **MAJOR** - incompatible deployment/config change: renamed profile variables, incompatible config
  schema, an EDC upgrade that requires manual configuration changes.
- **MINOR** - backwards-compatible feature, new option or profile, an EDC upgrade that needs no
  config changes.
- **PATCH** - bug fixes, documentation, dependency bumps.

`v0.11.0` is reserved for the first release of the single-branch layout; it is not tagged yet.
Pre-releases use `vX.Y.Z-rc.N` and do not move `latest`.

### Manual publishing

The "Publish images to public DockerHub" job is manual on branches and asks for confirmation,
because there is no release tag. It publishes only `sha-<short-commit-sha>`; it never moves
`latest`. It needs no deploy, only the image in Harbor: run "Upload images" first (any deploy job
uploads it too). If the image is missing, the job fails rather than publishing a different build.
On a `vX.Y.Z` tag the job runs automatically and reuses the image built on `develop`. Other tags are
not published.

### Retention and rollback

Retention keeps the 5 newest `sha-<hex>` tags per image and deletes older ones through the
DockerHub API. Release tags and `latest` are never pruned. Set `PUBLIC_IMAGE_KEEP` to
change the number (`0` disables pruning) and `PUBLIC_IMAGE_PROTECT` to a space-separated list of
full tag names that must never be deleted.

Rollback means deploying the previous `vX.Y.Z` or `sha-<short-commit-sha>` tag; it does not mean
moving `latest` back. If a release is broken, publish a patch release (`vX.Y.Z+1`), which moves
`latest` forward. A stable tag older than the newest stable tag (a backport) is published with its
own version and `sha-` tags, but `latest` is left untouched.

### Automation

`scripts/next-version.sh` prints the next version from the latest `v*` tag:

```bash
scripts/next-version.sh patch   # v0.11.0 -> v0.11.1
scripts/next-version.sh minor   # v0.11.0 -> v0.12.0
scripts/next-version.sh major   # v0.11.0 -> v1.0.0
```

It reads the newest version tag; the historical `-dcp` suffix is ignored, so today
`scripts/next-version.sh minor` prints `v0.11.0` (from `v0.10.0-dcp`).

`scripts/release.sh` checks the preconditions, creates and pushes the tag, and can wait for the
tag pipeline:

```bash
scripts/release.sh check v0.11.0
scripts/release.sh tag v0.11.0 --staging-ok
scripts/release.sh status v0.11.0
```

It refuses a dirty working tree, a branch other than `develop`, an unpushed commit, a commit that is
not the tip of `develop` (unless `--allow-older` is passed), an existing tag, a version that is not
newer than the newest tag, a malformed version and (when `--staging-ok` is missing) tagging without
an explicit confirmation that staging passed.

The tag is pushed with your own git credentials, so no token is needed for that. The pipeline and
release checks use the GitLab API and read `GITLAB_TOKEN` (scope `read_api`) from the environment.
Without it they are skipped with a warning and `--wait` is unavailable, so check the pipeline of the
commit in GitLab before tagging.

The `Release` job uses the official `registry.gitlab.com/gitlab-org/release-cli` image. If the
runner cannot pull from gitlab.com, mirror that image in the internal registry and update the
`Release` job's `image` in `.gitlab-ci.yml`.

Release tags must be protected in GitLab (`Settings > Repository > Protected tags`, pattern `v*`,
Maintainers only). A tag pipeline needs the protected CI/CD variables with the Harbor and DockerHub
credentials, so an unprotected tag would fail to publish anyway.

## Deploy
Deployment is managed via Ansible playbooks located in `/deployment`. For instructions on how to deploy the solution on your own infrastructure, refer to the `/deployment/instructions` directory.

We have three operational deployments located on the `bst2` PSNC cluster:

- **Demonstrational deployment** - intended for showcase and demonstration purposes
- **Project deployment #1** - used for conducting tests and pilots within SAGE project scope
- **Project deployment #2** - used for conducting tests and pilots within CEADS project scope