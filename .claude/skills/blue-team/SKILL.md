---
name: blue-team
description: Fix confirmed security findings from epic DEM-858 - one branch for the epic, a regression test from each ticket's proof of concept, a fix, a red-team verifier that re-runs the attack against the fixed build, then push and open the merge request for the developers to review, release and deploy. Use for "/blue-team", "napraw podatności", "fix the security findings", "fix DEM-<n>" when the ticket is under DEM-858.
argument-hint: "[DEM-<n>... | all]"
disable-model-invocation: true
---

# Blue team

Fixes findings that `/red-team` filed under epic **DEM-858** and hands them over as one merge
request. Run it only when the user asks for fixes: findings can stay open on purpose.

## Rules

- **The result is a merge request.** Invoking this skill is the request to commit, push the epic
  branch and open or update its MR (CLAUDE.md, "Git"). Review, merge, the `## Release` section,
  release and deployment are the developers' work: never merge, never add a `## Release` section,
  never deploy.
- **No exploit details outside Jira.** The repository, its GitHub mirror and every pushed branch are
  public. Commit messages, code comments, test names and the MR text say what the code now
  guarantees ("reject tokens whose tenant differs from the path"), not how to attack the old
  version. Regression tests assert the safe behaviour; they do not need the proof of concept's
  narrative. Proofs of concept stay in the tickets.
- Production work (rotating keys, changing secrets or routes in an environment) is the developers'
  as well. Write the steps into the ticket as a comment and name the ticket in the MR; change only
  the repository.

## Which tickets

`$ARGUMENTS`: ticket keys, or `all` for every DEM-858 issue in `Do zrobienia`
(`jira "$J/search?jql=%22Epic%20Link%22%3DDEM-858%20AND%20status%3D%22Do%20zrobienia%22&fields=summary,description"`).
Skip a ticket that already has an open MR other than the epic's, or whose fix needs a design
decision the ticket does not settle: list those for the user instead of guessing.

Show the user the list, with the planned fix in one line each, before changing code.

## Branch

The epic's branch, shared by its tickets (CLAUDE.md, "Branches"): `DEM-858_Security_Fixes` in the
worktree `~/EDC/edc-connector-dem858`, cut with no upstream from `origin/develop` as the start-task
skill does. If it exists and its MR is still open, continue on it; if `develop` has moved, rebase the
branch onto `origin/develop` (it carries no merged history). If its MR was merged, cut a new one
from `origin/develop`.

Working files (proofs of concept, the MR description) go to
`RUN=$HOME/.local/state/edc-security/blue/$(date -u +%Y%m%dT%H%M%SZ)`, outside the repository.

## Per ticket

1. Move it to `W toku` (jira skill).
2. **Reproduce first.** Run the ticket's proof of concept against the devstack built from the
   branch (step 5). It must exit 0. If it does not, stop on this ticket and report it.
3. **Regression test.** Turn the proof of concept into a test that fails now: a unit test in the
   component (`src/<component>/.../src/test`, `src/data-space-hub/tests`, ...) when the flaw is in
   one place, a smoke test under `tests/smoke` (smoke-tests in the devstack skill) when it needs
   the running data space. Name it after the guarantee, not the attack.
4. **Fix** with the smallest change that removes the root cause, everywhere it occurs (the same
   pattern in other components counts). Run the component's unit tests.
5. **Rebuild and redeploy** what changed: `cd docker && make build-<image>` here, then
   `cd "$STACK/bin" && ./devstack up -d <service>` from the checkout that owns the devstack (`$STACK`,
   red-team skill, step 4; this worktree's `bin/secrets` is empty). That retags `local-build` and
   recreates the service, so ask first when other sessions use the devstack, or when the fix changes
   compose or configuration files, which come from `$STACK`; the devstack skill describes testing
   beside it with a side container instead.
6. **Re-attack.** Give the proof of concept and the image list to a `red-team-verifier` (it carries
   the red team's network guard). The fix counts only with `does not reproduce` on images built
   from the fix, and with the variations it tries failing too. Otherwise go back to step 4.
7. **Commit**, one commit per ticket, subject only: `DEM-<n> | <Imperative sentence>`.

## Merge request

1. **Push** with the user's own git credentials: `git push origin DEM-858_Security_Fixes`, with
   `--force-with-lease` after a rebase.
2. **Open or update the MR** with the token (gitlab skill). Look for the open one first:
   `gl "$G/merge_requests?source_branch=DEM-858_Security_Fixes&state=opened"`. None: create it,

   ```bash
   gl -X POST "$G/merge_requests" --data-urlencode "source_branch=DEM-858_Security_Fixes" \
     --data-urlencode "target_branch=develop" \
     --data-urlencode "title=DEM-858 | <what is hardened, in a few words>" \
     --data-urlencode "description@$RUN/mr.md"
   ```

   otherwise replace its description: `gl -X PUT "$G/merge_requests/<iid>" --data-urlencode "description@$RUN/mr.md"`.
   If GitLab refuses, give the user the prefilled link:
   `https://gitlab.pcss.pl/daisd-public/dpi-pipelines/psnc-edc-mvds/psnc-edc-mvds/-/merge_requests/new?merge_request%5Bsource_branch%5D=DEM-858_Security_Fixes&merge_request%5Btarget_branch%5D=develop`.
3. **Description** (`$RUN/mr.md`, outside the repository), in the shape of
   `.gitlab/merge_request_templates/Default.md`:
   - `<!-- Ticket: DEM-858 ... -->` as in the template
   - `## What changes`: one bullet per ticket: its key, severity, the guarantee the code now
     enforces and the regression test that holds it
   - `### Needs more than the merge`: tickets that need production steps (named in their tickets)
     or a fix on `release/0.11.x`, which production runs
   - `## Before merging`: the template's checklist, unchanged
   - no `## Release` section
4. **Comment on each ticket**: the MR link, the commit, the regression test, the verifier's result
   and whether `release/0.11.x` needs the same fix. Leave the status at `W toku`; the developers move
   it when they review.

## Report

Per ticket: fixed and verified, or why not. Then the MR link, its commits, and the tickets that need
production steps or a backport.
