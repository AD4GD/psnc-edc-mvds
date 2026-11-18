---
name: release
description: Prepare and follow a release of this repo - the "## Release" section of an MR (PATCH/MINOR/MAJOR, Components, upgrade notes), previewing it, and following the Plan release / Release jobs after the merge to develop. Use for "przygotuj release", "dodaj sekcję Release", "jaka wersja", "czy release przeszedł".
---

# Release

The full flow, tag table, GitLab settings and rollback rules are in `README.md`, section "Releases and
image tags". Read it before touching a release or an MR description. The short form:

A release is requested in the MR description and made by the pipeline on `develop` after the merge.
Nobody creates tags by hand; the pipeline publishes `vX.Y.Z` (Harbor, DockerHub) and moves `latest`
(DockerHub), then creates the annotated tag and the GitLab release with the MR description as notes.

## Hard rules

- Never create, push, move or delete a tag, never move `latest`, never merge.
- Add or change the `## Release` section only when the user asks. Merging with it publishes a public,
  irreversible release. Show the full new MR description before writing it (skill `gitlab`).
- Never write a version number in the MR; the pipeline computes it from the newest `vX.Y.Z` tag.
- No pre-releases. Ask when the keyword is unclear; a version cannot be taken back.

## Writing the section

```markdown
## Release
v: PATCH
Upgrade notes: (required for MINOR and MAJOR)
Description:
Components: `edc-connector`, `data-dashboard`

Release notes in Markdown.
```

1. Components: from `git fetch origin && git diff --name-only origin/develop...HEAD`, every changed
   directory under `src/` (`edc-connector`, `federated-catalog`, `data-dashboard`,
   `consumer-backend-py`, `notebooks`, ...), never from memory. Changes outside `src/` (deployment,
   CI, docs) go into the notes, not into Components.
2. Keyword, by one question: must the deployer do anything besides pulling the new images and running
   `up`?
   - No: `PATCH` (fixes, backwards-compatible features, docs, dependency bumps, an EDC patch update).
   - Yes, configuration, a profile or a migration changes without backwards compatibility: `MINOR`,
     and `Upgrade notes:` say exactly what to change (usually `make upgrade OLD=... PROFILE=...`, see
     README "Upgrading deployments made with an older instruction").
   - A new EDC line (0.17 to 0.18, 1.0): `MAJOR`.
3. Notes: what changed for a deployer or user, by component; no ticket history.
4. Preview locally: `python3 .gitlab/ci/plan-release.py parse < desc.md` (desc.md in the scratchpad).
   `.gitlab/ci/next-version.sh patch|minor|major` prints the version it would get now.
5. After the description is saved, retry the `Check release section` job of the branch push pipeline
   (an edit does not start a new pipeline; the job is not in the MR pipeline).

## Before the merge (the user merges)

`develop` is fast-forward: the branch must contain `develop` (merge it in, do not rebase a branch with
merged history) and be tested on staging in that state (skill `deploy-staging`). Ask a colleague to
read the MR and its Release section: whoever merges, releases.

## After the merge

Follow the `develop` push pipeline: `Plan release`, then `Release` and its child pipeline.

- `Plan release` failed on a malformed section: fix the MR description, retry `Plan release`.
- A failed publish leaves no tag (the tag is created last); retry the job.
- `.gitlab/ci/release.sh status vX.Y.Z` shows the tag, its pipeline and release;
  `release.sh check vX.Y.Z` validates a version. Both are read-only (set `GITLAB_TOKEN` with
  `read_api` for the pipeline checks).

Production deploys take the version tag (`image_tag: vX.Y.Z` / `IMAGE_TAG=vX.Y.Z`), never `latest`.
Rollback = deploying the previous `vX.Y.Z`. A published release's notes are edited in GitLab under
Deployments > Releases, on request.
