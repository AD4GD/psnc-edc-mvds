# Unit tests

`.gitlab-ci.yml` includes [unit-tests.yml](unit-tests.yml), the `unit-tests` stage that runs after
`build`:

| job | runs |
| --- | --- |
| Unit tests: [shared-extensions], [edc-connector], [federated-catalog], [identity-hub] | `gradlew test` in that Gradle build under `src/`; all but the first publish the shared extensions to the local Maven repository they read |
| Unit tests: [data-space-hub] | `pytest` in `src/data-space-hub`, against a dev Vault service and a Postgres service for the API v2 tests |

They run in every branch and merge request pipeline, none of them when `SKIP_BUILD` is `true`, and
none is allowed to fail. The pipeline shows the five as one "Unit tests" group; click it for each
job's own status and log. `Plan release` and `Release` do not wait for them.

The smoke tests in [tests/smoke](../../tests/smoke/README.md) need a running data space and are not
part of this stage.

# Security scan

[security.yml](security.yml) adds the `security` stage: three jobs, shown as one "Security scan"
group, that report what a branch adds compared with the commit it forked from `develop`.

| job | scanner | reports |
| --- | --- | --- |
| Security scan: [secrets] | gitleaks | secrets in the branch's commits |
| Security scan: [code] | Semgrep CE, rule set `p/default` | findings in the files the branch changed that the fork point does not have |
| Security scan: [dependencies] | Trivy | HIGH and CRITICAL fixable vulnerabilities in dependency manifests and misconfigurations in Dockerfiles and Kubernetes files that the fork point does not have ([trivy-new-findings.sh](trivy-new-findings.sh)) |

They run in branch pipelines other than `develop` and the release lines, not when `SKIP_BUILD` is
`true`, and are allowed to fail: a failed job is a warning to read, not a blocker. The full reports
are the job artifacts. Job logs and artifacts are visible to project members only, while the
repository is public; keep the CI/CD visibility at "Only project members".

Trivy reads no Gradle dependencies (there are no lock files), so the Java libraries are covered by
the red team's image scan instead. The whole repository, its history and the devstack images are
scanned by the `/red-team` skill ([.claude/skills/red-team](../../.claude/skills/red-team/SKILL.md)),
which files confirmed findings under epic DEM-858.

The scanner versions are pinned in `security.yml`; the red team's full scan reads them from there.
