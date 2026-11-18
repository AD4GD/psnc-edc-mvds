---
name: devstack
description: Run and debug the local docker data space (bin/devstack, compose/, configure-dataspace, smoke tests) - starting, recreating from scratch, Vault tokens, Keycloak seeding, *.localhost routing through Traefik. Use when working with the local stack or when a local service misbehaves.
---

# Local devstack

Commands, URLs and logins: `bin/README.md`. Short version:

```bash
cd bin
./devstack down -v        # optional: wipe volumes
./devstack up -d          # unseals vaults first, then renders configs with their tokens
./configure-dataspace     # keycloak, identity hubs, onboarding, verify; idempotent, --only <phase>
./smoke-tests -k psnc     # tests/smoke, any pytest arguments
```

`./devstack` takes any `docker compose` arguments (`ps`, `logs -f <svc>`, `restart <svc>`).
Passwords are `edc`, Keycloak consoles `admin`/`edc`. Mail goes to http://mailpit.localhost.

## Traps

- Traffic between containers goes through Traefik by `<owner>.<component>.localhost` names (network
  aliases of the traefik container). **curl inside a container cannot test that**: libcurl resolves
  `*.localhost` to its own loopback without DNS, so it fails whether routing works or not. Test with
  `docker exec <svc> getent hosts <name>` (must give the traefik IP) or raw HTTP:
  `docker exec <svc> bash -c 'exec 3<>/dev/tcp/<name>/80; printf "GET / HTTP/1.1\r\nHost: <name>\r\nConnection: close\r\n\r\n" >&3; head -12 <&3'`.
  From the host, curl is fine. JVM, Python and nginx resolve the aliases normally.
- A 403 from Vault (`Failed to set secret with status 403`) means a stale token, not routing. Tokens are
  in `bin/secrets/*.env` and rendered into `compose/.generated/`; after a vault reset run
  `./devstack up -d` again and restart the services that hold the old token.
- Compose does not see a change of the content of a bind-mounted file; restart the service.
- After `restart` a vault comes back sealed; `./devstack restart` unseals it again, plain
  `docker restart` does not.
- An empty Federated Catalog on an old stack: its database is PostGIS since recently; recreate the data
  space (`down -v`, `up -d`, `configure-dataspace`).
- A Vault alias with `:` or `#` (DIDs) is URL-encoded twice by EDC (`did%3Aweb%3A...`); scripts writing
  secrets EDC reads use `vault_encode` from `deployment/scripts/lib/common.sh`.
- EDC config keys with a dash cannot be set through `EDC_*` env vars (the mapping is
  `lower().replace("_", ".")`, the unknown key is ignored silently); use `-D` in `JAVA_TOOL_OPTIONS`.
- Building Java extensions needs JDK 17: `JAVA_HOME=$(/usr/libexec/java_home -v 17)` on macOS.

The current `kubectl` context of a developer may be production; never run `kubectl` against a cluster
as part of local testing.
