# Unit tests

`.gitlab-ci.yml` includes [unit-tests.yml](unit-tests.yml), the `unit-tests` stage that runs after
`build`:

| job | runs |
| --- | --- |
| Unit tests: [shared-extensions], [edc-connector], [federated-catalog], [identity-hub] | `gradlew test` in that Gradle build under `src/`; all but the first publish the shared extensions to the local Maven repository they read |
| Unit tests: [data-space-hub] | `pytest` in `src/data-space-hub`, against a dev Vault service |

They run in every branch and merge request pipeline, none of them when `SKIP_BUILD` is `true`, and
none is allowed to fail. The pipeline shows the five as one "Unit tests" group; click it for each
job's own status and log. `Plan release` and `Release` do not wait for them.

The smoke tests in [tests/smoke](../../tests/smoke/README.md) need a running data space and are not
part of this stage.
