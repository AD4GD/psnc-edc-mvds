---
name: bruno
description: Edit and verify the Bruno request collections in requests/ (EDC PSNC, iSHARE collections) - environments, variables, auth inheritance, scripts. Use when changing or running a Bruno collection.
---

# Bruno collections (`requests/`)

The team uses the Bruno app 4.2.1. Verify every change with the CLI of the same version, never with a
self-made simulation: the app resolves variables differently.

```bash
cd <scratchpad> && npm install @usebruno/cli@4.2.1
cd "requests/EDC PSNC" && <scratchpad>/node_modules/.bin/bru run "<folder>/<request>.yml" --env Local
# switch a target: --env-var 'CONNECTOR_URL={{CONSUMER_CONNECTOR_URL}}'
```

- `bru run <folder> -r` runs **every** request, Delete and Add included. Run only the named,
  non-destructive files.
- Do not remove env variables that requests use. Runtime variables override env and look undefined in
  the app, so moving a variable from env to a script silently breaks the app.
- In scripts use `bru.setVar`, not `bru.setEnvVar`: the latter writes the env file, and tokens end up
  in git.
- `bru.getEnvVar` returns the already interpolated value.
- Auth: a missing `auth` key means none, not inherit; write `auth: inherit` to take the folder's auth.
  `auth: none` as a string is not parsed by 4.2; omit the key instead.
- `bru.sendRequest` throws on every non-2xx (`validateStatus` is ignored). In Safe Mode the error has
  only `status`; the body (`e.response.data`) is there only with `--sandbox developer`.
