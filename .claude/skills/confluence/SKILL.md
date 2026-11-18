---
name: confluence
description: Read and edit the EDC Connector docs on PCSS Confluence (docs.psnc.pl, space edcconnector) - service addresses per environment from the FAQ (sage staging, ceads staging, production), SAGE deployment, Participant Registry, Deployment/release page, DCP and architecture pages. Use to look anything up there or to write documentation.
---

# Confluence (space `edcconnector`)

`https://docs.psnc.pl/rest/api/content`. Token in `~/.config/confluence-pat`, sent as
`Authorization: Bearer`. Never print it or put it in the repo.

```bash
C=https://docs.psnc.pl/rest/api
conf() { curl -s -H "Authorization: Bearer $(cat ~/.config/confluence-pat)" -H "Content-Type: application/json" "$@"; }
conf "$C/content?spaceKey=edcconnector&limit=200"                                # page list
conf "$C/content/search?cql=space=edcconnector+and+text~%22staging%22&limit=20"  # full-text search
conf "$C/content/<id>?expand=body.storage,version,ancestors"                     # one page
```

Pages are long storage-format XHTML (the FAQ is ~50 kB). Do not dump them into the context: strip the
tags with a short Python filter and print only the section you need (search for its heading or a
keyword).

## Where things are

| page | id | what |
| --- | --- | --- |
| FAQ | `196281193` | links, service URLs and versions per environment (ceads/sage staging on bst2, production), quick answers |
| Deployment | `196281603` | CI/CD, tagging, releases; summary of README "Releases and image tags" |
| SAGE deployment | `360223128` | SAGE environments |
| Connector node deployment | `309921009` | deploying a participant's node |
| Participant Registry deployment / operations / troubleshooting | `360223132` / `360223133` / `360223135` | iSHARE PR |
| Onboarding Portal deployment / operations | `360223136` / `360223137` | |
| Access tokens (M2M) / Certificates | `360223130` / `360223131` | iSHARE tokens and certs |
| DCP-based Authentication & Trust Flow | `291766531` | DCP |
| Local (How to Develop?) | `196281601` | local setup |

Ids are stable, titles may change; if an id 404s, find the page by title in the list.

The FAQ and other pages hold credentials in plain text (DockerHub login, passwords). Never copy them into
the repo, a commit, a ticket, an MR or a reply unless the user asks for that exact value.

Live OpenShift routes on bst2 are the final source for URLs; the FAQ can lag behind. Values in
`deployment/` vars files beat both for what the repo deploys.

## Editing

- Only when asked.
- Fetch the page with `expand=body.storage,version` right before the update and `PUT` with
  `version.number + 1`; if the version moved since you read it, re-read instead of overwriting.
- Change only the sections that concern the change; leave the rest of the page byte-for-byte.
- English, Confluence storage format.
- The repo README ("Releases and image tags") is the source of truth for releases; the Deployment page
  summarizes it and links to it.

```bash
conf -X PUT "$C/content/<id>" -d @body.json
# body.json: {"id": "<id>", "type": "page", "title": "<same title>",
#             "version": {"number": <n+1>}, "body": {"storage": {"value": "...", "representation": "storage"}}}
```

Write `body.json` to the scratchpad, not the repo.
