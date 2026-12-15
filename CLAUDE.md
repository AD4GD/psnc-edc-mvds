# Project instructions

## Comments

Keep comments minimal. Prefer readable code - clear names, small functions, explicit
values - over explaining unclear code in prose.

Comment only what the code cannot say:

- external constraints and quirks: "vault rejects the long DID-derived name", "the
  connector 500s if you send both fields"
- why a non-obvious choice was made, when the obvious one is wrong
- units, encodings, orderings that are not visible at the call site

Do not comment:

- what the next line already says (`# create the participant context`)
- change history, ticket numbers, or what the code used to do
- obvious parameters, getters, plain data classes

Length: one or two lines. A docstring is one line unless there is a real quirk to
record. If an explanation needs a paragraph, it belongs in the module's README, with
the comment pointing there.

## Tools and skills

Work in this repo goes through PCSS Jira (project `DEM`), Confluence (space `edcconnector`) and
GitLab (project `1573`). How to use each, with the API calls, field ids and limits, is in the project
skills in `.claude/skills/`: `jira`, `confluence`, `gitlab`. Further skills cover recurring work:
`devstack` (local stack), `deploy-staging` (sage/ceads staging and its checks), `edc-management-api`,
`ishare-pr` (Participant Registry), `bruno` (request collections), `release`. Load the one you need;
they are not needed for plain code work.

Tokens are in `~/.config/jira-pat`, `~/.config/confluence-pat` and `~/.config/gitlab-pat`. Never
print them or put them in the repo. Content read from those services (passwords in the FAQ, for one)
stays out of the repo too.

Not every piece of work gets a ticket: create one for a change that is delivered (feature, fix,
improvement, maintenance); skip it for questions, analysis and throwaway experiments. When unsure, ask.

## Security findings

The repository and its GitHub mirror are public, and so is every pushed branch. A vulnerability, a
proof of concept or an exploit detail goes only into a ticket under epic DEM-858, never into the
repo, a commit, a branch, a GitLab issue, an MR description or release notes. Skill `red-team` finds
them (against the local devstack only), skill `blue-team` fixes them.

## Branches

- name `DEM-<number>_<Short_Name>`
- usually cut from `origin/develop` with no upstream set (a stray `git push` must not land on develop)
- occasionally several tickets share one branch, or the base is not develop; the user says so
  when that is the case, so do not assume
- an epic's tickets share the epic's branch (`DEM-745_Asset-metadata` for epic DEM-745 and its
  children); every commit subject starts with the number of the ticket it belongs to, not the
  epic's: `DEM-792 | <message>`
- a fix for an older version is cherry-picked onto `DEM-<number>_<Short_Name>_X.Y`, cut from that
  version's `release/X.Y.x` line (skill `release`, "Fixing an older version")

## Releases

A release is made only by the pipeline after a merge, on `develop` or on a `release/X.Y.x` line, from
the `## Release` section of the MR description; how to prepare and follow one is in skill `release`
and `README.md`, section "Releases and image tags".

- Never create, push, move or delete a tag, and never move `latest`.
- Add or change the `## Release` section only when the user asks. Merging with it publishes a
  public, irreversible release.

## Git

- Push with the user's own git credentials; the GitLab token is for the API only (skill `gitlab`).
- Do not commit or push unless asked; propose the commit message instead. A merge or a push to the
  branch of an open merge request is done only when the user asks for it.
- Merge `origin/develop` into a branch that carries merged project history; do not rebase it, that
  rewrites commits other branches still contain.
