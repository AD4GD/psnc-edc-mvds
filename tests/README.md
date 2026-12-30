# Tests

Test suites that run against a deployed stack rather than inside a single component. Unit
tests stay next to their component under `src/`.

| suite | runs against | how |
|---|---|---|
| [smoke](smoke) | a configured data space (devstack or any stack described by a config file) | `bin/smoke-tests`, or `pytest tests/smoke` |
| [framework](framework) | a deployed data space with API v2 of the hub, CEADS staging by default | `bin/framework-checks` |
