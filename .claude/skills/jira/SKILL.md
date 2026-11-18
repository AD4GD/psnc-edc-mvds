---
name: jira
description: Create, read and move DEM tickets in PCSS Jira (support.pcss.pl) - "utwórz taska", "załóż kilka tasków", "przenieś do W toku", epics, CC, transitions. Use whenever a Jira issue for this repo is created, read or changed.
---

# Jira (project DEM)

REST API v2 at `https://support.pcss.pl/rest/api/2`, project `DEM` (demeter). Token in
`~/.config/jira-pat`, sent as `Authorization: Bearer`. Never print it or put it in the repo; read it
inline:

```bash
J=https://support.pcss.pl/rest/api/2
jira() { curl -s -H "Authorization: Bearer $(cat ~/.config/jira-pat)" -H "Content-Type: application/json" "$@"; }
jira "$J/issue/DEM-824?fields=summary,description,status,issuetype"
jira "$J/myself"   # .name = the token owner = the creator
```

Browse link: `https://support.pcss.pl/browse/DEM-<n>`.

## When to create a ticket

For a change that is delivered (feature, fix, improvement, maintenance). Not for questions, analysis or
throwaway experiments. When unsure, ask.

## Ids

Set issue type, component and priority by id (`{"id": "..."}`), as the Jira UI does; names are
ambiguous and the priority name is rejected. Ids checked 2026-11-18:

| issue type | id | for |
| --- | --- | --- |
| Zadanie | `10103` | general task, the default (about 85% of DEM) |
| Błąd w programie | `10200` | bug |
| Nowa funkcja | `10201` | new capability |
| Ulepszenie | `10303` | improving something that exists |
| Maintenance | `11501` | upkeep: dependency bumps, cleanup, infrastructure |
| Epika | `10000` | groups other issues |
| Access, Agreement, Test | `10712`, `10720`, `10721` | other purposes, not for code work |


Component `edc-connector` = `14023`. Priority `Wysoki` = `2` (others: `1` Najwyższy, `3` Średni,
`4` Niski).

If Jira rejects an id, or for a value not listed, read the current ones and update this table:

```bash
jira "$J/project/DEM" | python3 -c 'import json,sys;d=json.load(sys.stdin);print([(t["id"],t["name"]) for t in d["issueTypes"]]);print([(c["id"],c["name"]) for c in d["components"]])'
jira "$J/priority" | python3 -c 'import json,sys;print([(p["id"],p["name"]) for p in json.load(sys.stdin)])'
jira "$J/issue/DEM-824/editmeta"   # custom fields of an existing issue; issue/createmeta does not work here
```

## Creating

- issue type by the nature of the work, `Zadanie` unless another one clearly fits; say which type you
  picked and why when it is not `Zadanie`
- component always `edc-connector` (`14023`), whatever part of the repo the work touches
- priority `Średni` (`3`) unless told otherwise
- summary and description in English, description in Jira wiki markup (`h3.`, `*` lists, `{{code}}`,
  `{code}...{code}`, `[text|url]`)
- CC (`customfield_10838`, multi-user picker, `[{"name": "<user>"}]`; not the watcher list): every
  project owner except the creator. Owners: `mswiercz`, `dparkhanovich`. The creator is the token
  owner, `jira "$J/myself"` → `.name`; never put them into CC themselves.
- epic: `customfield_10100` (Epic Link) = the epic key as a plain string, e.g. `"DEM-745"`. Epic Name
  (`customfield_10102`) cannot be set through the API. To turn an issue into an epic:
  `PUT /issue/{key}` with `{"fields": {"issuetype": {"id": "10000"}}}`.

Show the summary, type and description to the user before creating, unless they already dictated them.

```bash
ME=$(jira "$J/myself" | python3 -c 'import json,sys;print(json.load(sys.stdin)["name"])')
CC=$(python3 -c 'import json,sys;print(json.dumps([{"name":u} for u in ["mswiercz","dparkhanovich"] if u!=sys.argv[1]]))' "$ME")
jira -X POST "$J/issue" -d @- <<EOF
{"fields": {
  "project": {"key": "DEM"},
  "issuetype": {"id": "10103"},
  "components": [{"id": "14023"}],
  "priority": {"id": "3"},
  "summary": "...",
  "description": "h3. Goal\n...",
  "customfield_10838": $CC
}}
EOF
```

Several tickets at once: `POST /issue/bulk` with `{"issueUpdates": [{"fields": {...}}, ...]}`; the
response lists created keys and per-item `errors`. Report every key back with its link.

## Changing status

`GET /issue/{key}/transitions?expand=transitions.fields` first. Transition ids differ per current
status, so pick by name, never by a remembered id. Then `POST /issue/{key}/transitions`:

| to | transition | body |
| --- | --- | --- |
| W toku | `Start Progress` (from Do zrobienia) | `{"transition": {"id": "<id>"}}` |
| In tests | `Pass to tests` | also `"fields": {"resolution": {"id": "10000"}}` |
| In Review | `Pass to review` | also the resolution |
| Zamknięte | `Close` (`Confirm review` from In Review) | also the resolution |
| Do zrobienia | `Stop Progress` | none |

The resolution is required by those three transitions and is set by id; the name is rejected
("Wybranego rozwiązania nie można zastosować"): `10000` Gotowe, `10001` Won't Do, `10002` Duplikat,
`10200` Nie można odtworzyć, `10406` Not A Bug. Use Gotowe for finished work and ask before any other.
Other statuses: `Suspended`, `Needs Explanation`.

When the user asks to start work on a ticket, move it to "W toku" and cut its branch (see CLAUDE.md,
"Branches").
