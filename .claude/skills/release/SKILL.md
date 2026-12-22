---
name: release
description: Prepare and follow a release of this repo - the "## Release" section of an MR (PATCH/MINOR/MAJOR, Components, upgrade notes), previewing it, following the Plan release / Release jobs after the merge, and bringing a fix to an older deployed version through a release/X.Y.x line (line branch, cherry-pick, backport MR). Use for "przygotuj release", "dodaj sekcję Release", "jaka wersja", "czy release przeszedł", "backport", "poprawka na 0.11", "release/0.11.x".
---

# Release

The full flow, tag table, GitLab settings and rollback rules are in `README.md`, section "Releases and
image tags". Read it before touching a release or an MR description. The short form:

A release is requested in the MR description and made by the pipeline after the merge: on `develop`,
or for an older version on its `release/X.Y.x` line. Nobody creates tags by hand; the pipeline
creates the annotated tag and the GitLab release with the MR description as notes, then publishes
`vX.Y.Z` (Harbor, DockerHub) and moves `latest` (DockerHub, `develop` releases only). The EGI
publish for SAGE (`vX.Y.Z-YYYYMMDD`) is a manual job of that pipeline: only the user starts it.

## Hard rules

- Never create, push, move or delete a tag, never move `latest`, never merge.
- Add or change the `## Release` section only when the user asks. Merging with it publishes a public,
  irreversible release. Show the full new MR description before writing it (skill `gitlab`).
- Never write a version number in the MR; the pipeline computes it from the newest `vX.Y.Z` tag (of
  the line, on `release/X.Y.x`).
- No pre-releases. Ask when the keyword is unclear; a version cannot be taken back.
- A release line takes `PATCH` only. A change that needs `MINOR` or `MAJOR` cannot go to a line.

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
     and `Upgrade notes:` say exactly what to change (usually `git pull` and `make upgrade` in the instruction directory, see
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

Follow the push pipeline of the target branch (`develop` or the line): `Plan release`, then `Release`
and its child pipeline.

- `Plan release` failed on a malformed section: fix the MR description, retry `Plan release`.
- The tag and the GitLab release are created first. A failed publish leaves the release without
  images; retry the job: it copies only what is missing and never replaces a published image.
- `.gitlab/ci/release.sh status vX.Y.Z` shows the tag, its pipeline and release;
  `release.sh check vX.Y.Z` validates a version. Both are read-only (set `GITLAB_TOKEN` with
  `read_api` for the pipeline checks).

Our bst2 deployments (CEADS, SAGE: staging and production) are the manual deploy jobs of the `develop`
or `release/X.Y.x` pipeline and deploy that commit's `commit-<sha>` images. Deployments that pull from
DockerHub take the version tag (`image_tag: vX.Y.Z` / `IMAGE_TAG=vX.Y.Z`), never `latest`.
Rollback = deploying the previous `vX.Y.Z`. A published release's notes are edited in GitLab under
Deployments > Releases, on request.

## Fixing an older version (release line)

For a fix that must reach a version older than `develop`, e.g. production on 0.11 while `develop` is
past a `MINOR`. README, "Fixing an older version", has the flow and a diagram: the fix goes to
`develop` as MR 1, and a copy of it to `release/0.11.x` as MR 2.

When the user asks for it ("backport DEM-830 to 0.11", "przenieś poprawkę na 0.11"), your part is
branches, the cherry-pick and the MR 2 description draft. The user opens and merges the MRs and runs
the pipeline: never run, retry or play a job of it, deploys included.

1. The fix must already be merged on `develop`. If it is not, stop and say so.
2. The line is `release/X.Y.x` for the version production runs. `git fetch origin` and check
   `origin/release/X.Y.x`. If it does not exist, ask the user to create it in GitLab: Repository >
   Branches > New branch, from the newest tag of that version
   (`git tag --list 'vX.Y.*' --sort=-v:refname | head -1`). Protection refuses creating it with
   `git push`. Ask the user once to confirm that `release/*` is protected (Settings > Repository >
   Protected branches, the wildcard `release/*`, the same roles as `develop`): without it the line's
   deploy jobs stop with "DEPLOYMENT BLOCKED".
3. Cut `DEM-<number>_<Short_Name>_X.Y` from `origin/release/X.Y.x`, as a worktree with no upstream
   (CLAUDE.md, "Branches").
4. A line that has never released still carries its tag's CI, which cannot release from a line. Check
   it: `git grep -q LINE_BRANCH origin/release/X.Y.x -- .gitlab/ci/plan-release.py`. If that fails,
   the first commit copies the CI: `git checkout origin/develop -- .gitlab-ci.yml .gitlab/`, committed
   as `DEM-<number> | Copy the release CI from develop to release/X.Y.x`. Read the copied jobs against
   the line's code: a job for code the line does not have must not stay in the copy.
5. Cherry-pick the fix's own commits from `develop`, oldest first, never a merge commit:
   `git log --reverse --no-merges --format='%h %s' origin/develop --grep '^DEM-<number> '`, then
   `git cherry-pick -x <sha>...`. `-x` adds one `(cherry picked from commit ...)` line under the title;
   keep it, it is the only body line our commits carry. On a conflict, adapt the fix to the line's
   code. A clean cherry-pick can still use a class, key or API the line lacks: build and run the tests
   of what it touches, and report what it needed that the line does not have.
6. Push the branch only when the user asks (CLAUDE.md, "Git"). Do not open the MR.
7. Draft MR 2's description in the scratchpad and show it: target `release/X.Y.x`, a `## Release`
   section with `v: PATCH`, `Components:` from `git diff --name-only origin/release/X.Y.x...HEAD`
   (the CI copy goes into the notes, not into Components), and MR 1's notes adapted to the line with
   "Also released on `develop` as vA.B.C."

After the user merges MR 2, the line's pipeline releases the next `vX.Y.*` patch; `latest` stays with
`develop`. The user deploys from that pipeline (staging first, then production) and afterwards
deploys `develop` to staging again. Never merge a line into `develop`.
