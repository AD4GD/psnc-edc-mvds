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
- component, usually `edc-connector`; others: `edc-ui`, `dpi-enabler`, `dpi-enabler-ui`,
  `demeter-sso`, `pipelines`, `benchmarking`, `grlc`, `sta`, `semantic-annotation`,
  `pollination-ui`
- priority `Wysoki` unless told otherwise; set it by id (`{"id": "2"}`), the name is rejected
- summary and description in English, description in Jira wiki markup
- CC (`customfield_10838`, multi-user picker, set as `[{"name": "<user>"}]`) is not the watcher
  list. Mateusz (`mswiercz`) and Daniel (`dparkhanovich`) must both be on the issue: when Mateusz
  creates it Daniel goes into CC, when Daniel creates it Mateusz goes into CC
- when Mateusz asks to start work, move it to "W toku"

Changing status: `GET /issue/{key}/transitions?expand=transitions.fields` first. Transition ids
differ per current status, so pick by name, never by remembered id.
`POST /issue/{key}/transitions`:

| to | transition | body |
| --- | --- | --- |
| W toku | `Start Progress` (from Do zrobienia) | `{"transition": {"id": "<id>"}}` |
| In tests | `Pass to tests` | also `"fields": {"resolution": {"name": "Gotowe"}}` |
| In Review | `Pass to review` | also the resolution |
| Zamknięte | `Close` | also the resolution |
| Do zrobienia | `Stop Progress` | none |

The resolution is required by those three transitions. Allowed names: `Gotowe`, `Won't Do`,
`Duplikat`, `Nie można odtworzyć`, `Not A Bug`. Use `Gotowe` for finished work and ask before
any other. Other statuses: `Suspended`, `Needs Explanation`.

Branches:

- name `DEM-<number>_<Short_Name>`
- usually cut from `origin/develop` with no upstream set (a stray `git push` must not land on develop)
- occasionally several tickets share one branch, or the base is not develop; Mateusz says so
  when that is the case, so do not assume

Releases:

- The full flow (tag scheme, staging, publishing, rollback) is in `README.md`, section
  "Releases and image tags". Read it before touching tags.
- `scripts/next-version.sh` and `scripts/release.sh check|tag|status` are the only supported way to
  create a release tag. `check`, `next-version` and `status` are read-only.
- Creating or pushing a tag is a public, irreversible action: do it only when the user explicitly
  asks for that version. Never tag unmerged or unpushed commits, never force-push or delete tags,
  never move `latest` by hand.
- Tags must be annotated and match `vMAJOR.MINOR.PATCH`; pre-releases use `vX.Y.Z-rc.N`.
- A release tag must point to a commit that was built on `develop` and passed staging.
- `latest` moves only forward on a stable `vX.Y.Z` release. A pre-release or a backport is
  published under its own version and `sha-` tag but must not move `latest`.
- The pipeline publishes only `vX.Y.Z` tags and branch `sha-` builds; do not create other tags to
  publish images.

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

- Push with the user's own git credentials. There is no GitLab token: read the API through the
  logged-in browser session, or set `GITLAB_TOKEN` (`read_api`) in the environment if one is given.
- Do not commit or push unless asked; propose the commit message instead. A merge or a push to the
  branch of an open merge request is done only when the user asks for it.
- Merge `origin/develop` into a branch that carries merged project history; do not rebase it, that
  rewrites commits other branches still contain.
- The release description (changelog) is edited in GitLab under Deployments > Releases, on request.
