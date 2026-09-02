# catalog-node-management-api

REST access to the crawler's `TargetNodeDirectory` — the list of connectors the Federated
Catalog visits. Served on its own web context (`web.http.targets.*`, default `/api/targets`
on port 8296).

A node's id is the participant DID, and it doubles as the DSP `counterPartyId`, so there is
exactly one entry per DID.

| Method | Path | Body | Result |
| --- | --- | --- | --- |
| `GET` | `/v1/targets` | — | `200` + `[{id, name, url, supportedProtocols}]` |
| `POST` | `/v1/targets` | `{participantId, url, supportedProtocols?, name?}` | `201` + the stored node |
| `POST` | `/v1/targets/delete` | `{participantId}` | `204`, or `404` if no such node |
| `DELETE` | `/v1/targets/{id}` | — | `204`, or `404` if no such node |

`POST` is an upsert — the SQL directory writes on conflict — so it doubles as the update route
and there is no `PUT`. Both `participantId` and `id` are accepted as the node id on input, so an
entry from `GET` can be posted straight back.

## Why removal takes the DID in a body

Every DID here is a `did:web` with a port, which writes the colon percent-encoded:
`did:web:provider-ih%3A7093:bob`. That exact string, `%3A` included, is the id stored in the
directory, and it does not survive a URL path:

- Sent literally, the servlet container percent-decodes the path param, so the controller
  receives `did:web:provider-ih:7093:bob`.
- Sent double-encoded (`%253A`), the id arrives intact, but `%25` in a path is an
  ambiguous-encoding violation under Jetty's default `UriCompliance` and can be rejected with
  a `400` before it reaches the controller.

`POST /v1/targets/delete` sidesteps both: the DID sits inside JSON, where nothing encodes it and
no proxy normalizes it. Every client in this repo uses this route.

`DELETE /v1/targets/{id}` remains for ids that do survive a path segment. It compares against the
directory with `%3A` and `:` treated as equivalent, so a percent-decoded DID still finds its node
rather than silently missing.

## Both routes return 404 on a miss

`TargetNodeDirectory.remove` reports nothing when the id is absent. Until this was fixed the
controller discarded that and always answered `204`, which made a failed delete
indistinguishable from a successful one and hid the encoding problem above.

## Local builds store nothing

`launchers/dcp/build.gradle.kts` only pulls in the SQL directory when the `persistence` Gradle
property is set; otherwise it binds `catalog-node-resolver`'s `LazyLoadNodeDirectory`, whose
`insert` is a no-op and whose `remove` always returns null — every `POST` answers `201` and keeps
nothing. Docker sets `ORG_GRADLE_PROJECT_persistence=true` in `docker/edc-base/Dockerfile`, so
images are fine; build by hand with `-Ppersistence=true`. The extension logs which
implementation it bound at startup.
