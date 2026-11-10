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

## Jira

Jira is at https://support.pcss.pl, REST API v2, project `DEM` (demeter). The token is in
`~/.config/jira-pat` (send as `Authorization: Bearer`). Never print it or put it in the repo.

Not every piece of work gets a ticket: it depends on what the work is. Create one for a change
that is delivered (feature, fix, improvement, maintenance); skip it for questions, analysis and
throwaway experiments. When unsure, ask.

Creating an issue:

- type by the nature of the work (`issuetype.name`); `Zadanie` is the default, about 85% of DEM:
  `Zadanie` (general task), `Błąd w programie` (bug), `Nowa funkcja` (new capability),
  `Ulepszenie` (improving something that exists), `Epika` (groups other issues), `Maintenance`
  (upkeep); `Access`, `Agreement` and `Test` are for other purposes
- component always `edc-connector`, whatever part of the repo the work touches
- priority `Wysoki` unless told otherwise; set it by id (`{"id": "2"}`), the name is rejected
- summary and description in English, description in Jira wiki markup
- CC (`customfield_10838`, multi-user picker, set as `[{"name": "<user>"}]`) is not the watcher
  list. Both project owners (`mswiercz`, `dparkhanovich`) must be on the issue: the creator is
  already on it, so put the other one into CC
- epic: `customfield_10100` (Epic Link) takes the epic key as a plain string, e.g. `"DEM-745"`.
  Epic Name (`customfield_10102`) cannot be set through the API. To turn an existing issue into an
  epic, `PUT /issue/{key}` with `{"fields": {"issuetype": {"name": "Epika"}}}`
- `issue/createmeta` does not work here; use `GET /issue/{key}/editmeta` to see the fields
- when the user asks to start work, move it to "W toku"

Changing status: `GET /issue/{key}/transitions?expand=transitions.fields` first. Transition ids
differ per current status, so pick by name, never by remembered id.
`POST /issue/{key}/transitions`:

| to | transition | body |
| --- | --- | --- |
| W toku | `Start Progress` (from Do zrobienia) | `{"transition": {"id": "<id>"}}` |
| In tests | `Pass to tests` | also `"fields": {"resolution": {"id": "10000"}}` |
| In Review | `Pass to review` | also the resolution |
| Zamknięte | `Close` (`Confirm review` from In Review) | also the resolution |
| Do zrobienia | `Stop Progress` | none |

The resolution is required by those three transitions. Set it by id; the name is rejected ("Wybranego
rozwiązania nie można zastosować"): `10000` Gotowe, `10001` Won't Do, `10002` Duplikat, `10200` Nie można
odtworzyć, `10406` Not A Bug. Use Gotowe for finished work and ask before any other. Other statuses: `Suspended`, `Needs Explanation`.

Branches:

- name `DEM-<number>_<Short_Name>`
- usually cut from `origin/develop` with no upstream set (a stray `git push` must not land on develop)
- occasionally several tickets share one branch, or the base is not develop; the user says so
  when that is the case, so do not assume
- an epic's tickets share the epic's branch (`DEM-745_Asset-metadata` for epic DEM-745 and its
  children); every commit subject starts with the number of the ticket it belongs to, not the
  epic's: `DEM-792 | <message>`

Releases:

- A release is made by the pipeline that runs on `develop` after a merge, from the `## Release`
  section of the MR description. The full flow, format and GitLab settings are in `README.md`,
  section "Releases and image tags". Read it before touching a release or an MR description.
- Never create, push, move or delete a tag, and never move `latest`. The pipeline is the only way
  to make a release. `bin/release/release.sh check|status` and `bin/release/next-version.sh` are
  read-only.
- Add or change the `## Release` section only when the user asks. Merging with it publishes a
  public, irreversible release.
- The section has `v: PATCH|MINOR|MAJOR`, `Upgrade notes:` (required for MINOR and MAJOR) and
  `Description:` (release notes, Markdown). Without the section the merge releases nothing.
- `Description:` always starts with `Components:`, the list of every component the MR changes, named after
  its directory in `src/` (`edc-connector`, `federated-catalog`, `data-dashboard`, `consumer-backend-py`,
  `notebooks`, ...). Derive it from `git diff --name-only origin/develop...HEAD`, not from memory.
- Pick the keyword by one question: must the deployer do anything besides pulling the new images
  and running `up`? No: `PATCH` (fixes, backwards-compatible features, docs, dependency bumps, an
  EDC patch update). Yes, because configuration, a profile or a migration changes and there is no
  backwards compatibility: `MINOR`, and write what to change in `Upgrade notes:`. A new EDC line
  (0.17 to 0.18, 1.0): `MAJOR`. Ask when unsure; a version cannot be taken back.
- The version is computed from the newest `vX.Y.Z` tag when the pipeline runs; never write a
  version number in the MR. There are no pre-releases and no backports.
- `develop` merges are fast-forward: test the branch on staging, with `develop` merged into it,
  before merging.
- `sha-<short-sha>` tags go to DockerHub only through the manual, confirmed publish job.

## Confluence

Docs are at https://docs.psnc.pl, space `edcconnector` (Confluence REST API,
`/rest/api/content`). The token is in `~/.config/confluence-pat` (send as `Authorization: Bearer`).
Never print it or put it in the repo.

- The CI/CD, tagging and release page is "Deployment" (page id `196281603`). The repo README
  ("Releases and image tags") is the source of truth; the page summarizes it and links to it.
- Edit only when asked. Fetch the page with `expand=body.storage,version` right before the update
  and send `version.number + 1`; if the version moved, re-read instead of overwriting.
- Change only the sections that concern the change; leave the rest of the page as is.
- Write in English, in Confluence storage format.

## Git and GitLab

- Push with the user's own git credentials; they do not work for the API.
- The API (`https://gitlab.pcss.pl/api/v4`, project id `1573`) is reached with a project access
  token in `~/.config/gitlab-pat` (send as `PRIVATE-TOKEN`; Developer role, scope `api`). Never
  print it or put it in the repo. It cannot merge to `develop` or push to it.
- Read through the API freely. Write (MR description, comments) only when asked, and for an MR
  description show the new text first: the `## Release` section in it decides a public release.
  Never merge, close, or delete a branch, tag or release through the API.
- Do not commit or push unless asked; propose the commit message instead. A merge or a push to the
  branch of an open merge request is done only when the user asks for it.
- Merge `origin/develop` into a branch that carries merged project history; do not rebase it, that
  rewrites commits other branches still contain.
- The release notes come from the MR description; a published release is edited in GitLab under
  Deployments > Releases, on request.
