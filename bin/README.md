# Running local docker deployment
This folder contains all necessary scripts to run local docker deployment of PCSS-based dataspace

## Possible commands
### Docker commands
All of below scripts can take arguments that are compatible with `docker compose` 

`./kv` - this script initializes vaults for all the services, Information about vaults is stored in [vaults.json](../compose/vaults.json). If needed it can be configured differently (different vaults). After initialization, all of keys and tokens are saved into [secrets](secrets/) directory to corresponding env files.

`./devstack` - Firstable unseals vaults and then runs all of the services that are specified in [base](../compose/base.yaml), [consumer](../compose/consumer.yaml), [provider](../compose/provider.yaml) yaml files

`./devtests` - used to run the test for a whole application

### Standalone scripts

`compose` used to run docker compose services

`render-secrets-config` - used to render vault secrets and saves to [.generated](../compose/.generated/docker) directory proper configurations of services.

`vault-init-unseal` - used to initialize and unseal vault containers. \
**Initialization** - generates `key shard` and `hvs token` which are later stored in proper env file, unseals vault, creates `secrets engine`

### Transfer timing (W0)

`transfer-timing` - measures a full end-to-end transfer through the APIs only (never the dashboard) and
writes one JSON line per run to [docs/baselines](../docs/baselines/). Use it before and after every
merge in the transfer series; `--compare` turns two result files into a per-bucket diff. Needs the repo
venv (`requests`, `boto3`) and the `w0.yaml` overlay:

```bash
bin/devstack -f w0.yaml up -d w0-source storage consumer-backend traefik
venv/bin/python bin/transfer-timing --sizes 1MiB,16MiB,64MiB,256MiB --repeats 3 \
    --lanes local,storage --verify-storage-digest --label baseline

venv/bin/python bin/transfer-timing --summarize docs/baselines/*.jsonl
venv/bin/python bin/transfer-timing --compare <before>.jsonl <after>.jsonl
venv/bin/python bin/transfer-timing --sizes 1MiB --cleanup      # drop the w0-* fixtures
```

Slow links: `--rates` shapes the provider side and reaches both lanes, `--throttle` paces the harness's
own reads and so covers the local lane only. Long runs want `caffeinate -i` - a machine that suspends
mid-run invalidates it, and the harness says so rather than publishing the numbers.

```bash
venv/bin/python bin/transfer-timing --sizes 1MiB,16MiB --rates 0.5Mbit,1Mbit,10Mbit
venv/bin/python bin/transfer-timing --sizes 16MiB --throttle 1Mbit --lanes local
```

Environment overrides (`W0_CONSUMER_MGMT`, `W0_API_KEY`, `W0_ENV`, ...) point it at another deployment
without editing the script. What each bucket means, how to read a result file and what the current
baseline says: [docs/transfer-timing-baseline.md](../docs/transfer-timing-baseline.md).

`w0-bytes-source.py` - provider-side source serving payloads of a requested size
(`/bytes/16MiB`, `/sha256/16MiB`), so the baseline can cover more than one file size. Brought up as
`w0-source` by the overlay above; standalone it needs nothing but the stdlib. S6 adds break modes for
forced-disconnection tests: `?cut=<N>` (clean EOF after N bytes, no exception), `?rst=<N>` (TCP RST
after N bytes) and `?failfirst=<M>` (break only the first M requests); see the file header.

### S6 resilience (DEM-704)

`verify-s6-resilience.py` - verifies consumer-backend's retry/backoff, silent-truncation detection,
multipart cleanup and attempt exhaustion by POSTing crafted callbacks straight at `/edr-endpoint`
(no connector in the loop) pointed at `w0-bytes-source` in its break modes:

```bash
bin/devstack -f w0.yaml up -d w0-source storage consumer-backend
venv/bin/python bin/verify-s6-resilience.py
```

Four scenarios: silent truncation retried to a sha256-matching object, hard RST retried to a
sha256-matching object, a persistent break exhausting `PUMP_RETRY_MAX_ATTEMPTS` into a visible
`FAILED` with no leftover object and no orphaned multipart, and a non-200 from the provider failing
fast without storing the error body. Design, the `.trash` space measurement
and the config knobs: [docs/s6-resilience.md](../docs/s6-resilience.md).
