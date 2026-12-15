---
name: gitlab
description: Use the PCSS GitLab API (gitlab.pcss.pl, project 1573) with the project access token - merge requests and their descriptions, pipelines, jobs and job logs, retrying jobs, comments. Use whenever something about this repo's MRs or CI has to be read or changed beyond plain git.
---

# GitLab API (project `1573`)

`https://gitlab.pcss.pl/api/v4/projects/1573` = `daisd-public/dpi-pipelines/psnc-edc-mvds/psnc-edc-mvds`.
Project access token in `~/.config/gitlab-pat`, sent as `PRIVATE-TOKEN` (Developer role, scope
`api`). Never print it or put it in the repo.

Two identities:

- `git push`/`fetch` use the user's own git credentials. Never put the token into a remote URL.
- The API uses the token. The user's credentials do not work for it.

```bash
G=https://gitlab.pcss.pl/api/v4/projects/1573
gl() { curl -s -H "PRIVATE-TOKEN: $(cat ~/.config/gitlab-pat)" "$@"; }
gl "$G/merge_requests?source_branch=$(git branch --show-current)&state=opened"
gl "$G/merge_requests/<iid>"                               # .description holds the ## Release section
gl "$G/pipelines?ref=<branch>&per_page=5"
gl "$G/pipelines/<id>/jobs?per_page=100"
gl "$G/jobs/<id>/trace" | tail -100                        # job log
gl -X POST "$G/jobs/<id>/retry"
```

An MR has two pipelines: the branch push one and the MR one; jobs such as "check release section" may
exist in only one of them. Search both before concluding a job is missing.

## What the token can and cannot do

- Read freely.
- Write (opening an MR, its description, comments, retrying a job) only when the user asks; the
  `blue-team` skill is such a request. For an MR description show the full new text first: the
  `## Release` section in it decides a public release (see README, "Releases and image tags").
- It cannot read `/user`, `/users`, `/version`, its own token details or `ci/lint` (403
  `insufficient_granular_scope`).
- It cannot merge to `develop` or push to it, and cannot play manual deploy jobs on protected refs;
  ask the user to press the button in the UI.
- Never merge, close, or delete a branch, tag or release through the API, and never create or move a
  tag or `latest`.

```bash
gl -X POST "$G/merge_requests" --data-urlencode "source_branch=<branch>" --data-urlencode "target_branch=develop" \
  --data-urlencode "title=DEM-<n> | <Title>" --data-urlencode "description@desc.md"   # after the user's push
gl -X PUT "$G/merge_requests/<iid>" --data-urlencode "description@desc.md"
gl -X POST "$G/merge_requests/<iid>/notes" --data-urlencode "body=..."
```

Keep `desc.md` in the scratchpad. MR descriptions and comments carry no "Generated with Claude Code"
footer.
