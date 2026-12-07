---
name: github-mirror
description: Maintain the public GitHub mirror AD4GD/psnc-edc-mvds - the GitLab push mirror and its SSH deploy key, checking whether a push reached GitHub, which refs are mirrored, fixing a failed update, cleaning up stale branches, and the history/push-protection policy. Use for "mirror na GitHub", "czy mirror przeszedł", "GitHub nie ma develop", "push mirror", "mirror się zepsuł", "AD4GD".
---

# GitHub mirror

Public copy: https://github.com/AD4GD/psnc-edc-mvds of
https://gitlab.pcss.pl/daisd-public/dpi-pipelines/psnc-edc-mvds/psnc-edc-mvds. GitLab is the source of
truth; never push to the mirror by hand.

## Configuration

GitLab → Settings → Repository → Mirroring repositories, one push mirror:

- URL `ssh://git@github.com/AD4GD/psnc-edc-mvds.git`, direction **Push**, authentication **SSH public
  key**, username `git`, host keys detected from github.com.
- All branches and tags, `Only mirror protected branches` off, `Keep divergent refs` off (GitLab
  overwrites the GitHub refs). The branch regex is Premium, so it is not an option here.
- The credential is the key pair GitLab generates: the private half stays in GitLab's database, the
  public half is a GitHub **deploy key with write access** (GitHub → Settings → Deploy keys). No
  personal token is used. Deleting and re-creating the mirror generates a new key, so the deploy key
  must be replaced as well.

To create it: add the mirror as above, save, copy its `SSH public key`, add that on GitHub as a deploy
key with write access, then **Update now**. The first sync carries ~586 MB and takes a few minutes.
From a shell the deploy key is:

```bash
gh api repos/AD4GD/psnc-edc-mvds/keys -f title='gitlab.pcss.pl push mirror' \
  -f key='ssh-ed25519 AAAA...' -F read_only=false
```

## Behaviour

- After a push to GitLab the mirror updates in about five minutes.
- A branch merged and deleted in GitLab is deleted in the mirror on the next update; a branch deleted
  without a merge is kept.
- Branches that were deleted before the mirror existed are never removed by it - clean them up once.

## Checks

```bash
git fetch github --prune
git ls-remote --heads github | wc -l          # same branch count as origin
git ls-remote --heads github refs/heads/develop
git rev-parse origin/develop                   # must be the same commit
git ls-remote --tags github | sed 's/\^{}//'   # same tag names as origin
```

The mirror row in GitLab shows `Last successful update` and the last error. The API equivalent needs
Maintainer: `GET /projects/1573/remote_mirrors` (see the `gitlab` skill).

## Failures

- Red `error` on the row: expand it. Most often the deploy key was removed or replaced, or GitHub
  rejected the push (file over 100 MB, push protection).
- A diverged ref is not the problem: with `Keep divergent refs` off, GitLab overwrites GitHub.
- GitHub **push protection** must stay off on the mirror; secret scanning without it can be on (it only
  raises alerts, nothing is blocked). The public history has two local-devstack Vault tokens
  (`hvs.…` for `*.vault.localhost`) from `deployment/scripts/config/init-identity-hub.example`,
  introduced by `1aa51b59` and present in `develop` and in tags from `v0.11.0`. They are dev-only and
  dead; the example configs now read the token from `*_VAULT_TOKEN` env vars. With push protection on,
  an update that carries a new secret is refused with `GH013`. If secret scanning is on, resolve the
  alerts for those two values as revoked. Check the current setting with
  `gh api repos/AD4GD/psnc-edc-mvds -q .security_and_analysis`.
- GitHub refuses a single file over 100 MB; the largest blob in the history is 71 MB.
- A deploy key can push `.github/workflows` files; a fine-grained PAT would need `Workflows: Read and
  write`.

## Stale branches

Branches that exist only on the mirror (deleted in GitLab before the mirror was set up):

```bash
comm -23 \
  <(git ls-remote --heads github | sed 's#.*refs/heads/##' | sort) \
  <(git ls-remote --heads origin  | sed 's#.*refs/heads/##' | sort)
gh api -X DELETE repos/AD4GD/psnc-edc-mvds/git/refs/heads/<name>
```

## History policy

The history is mirrored as-is: no rewriting, no squashing. Do not add a token to a tracked file again -
the example participant configs take the Vault token from the environment (`vault_token_env`), for the
local stack from `bin/secrets/*.env`.
